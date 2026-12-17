import hashlib
import hmac
import json
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.entities import AuditLog, Checkout, LedgerEntry, Merchant, Payment
from app.schemas.checkout import CheckoutCreate, PaymentCreate

router = APIRouter(prefix="/api/v1", tags=["sandbox-payments"])


def current_merchant(x_api_key: str = Header(default="")):
    expected = settings.payment_api_key
    if not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid API key")
    return hashlib.sha256(expected.encode()).hexdigest()


def merchant_record(db: Session, credential_hash: str) -> Merchant:
    merchant = (
        db.query(Merchant)
        .filter(
            Merchant.credential_hash == credential_hash,
            Merchant.status == "active",
        )
        .first()
    )
    if merchant is None:
        merchant = Merchant(
            name="Local Demo Merchant",
            email="demo@example.test",
            credential_hash=credential_hash,
        )
        db.add(merchant)
        db.flush()
    return merchant


def payment_response(payment: Payment, replayed: bool = False) -> dict:
    return {
        "id": payment.public_id,
        "status": payment.status,
        "amount_minor": payment.amount_minor,
        "currency": payment.currency,
        "idempotent_replay": replayed,
    }


@router.post("/checkouts", status_code=201)
def create_checkout(
    payload: CheckoutCreate,
    db: Session = Depends(get_db),
    credential: str = Depends(current_merchant),
):
    merchant = merchant_record(db, credential)
    item = Checkout(
        public_id=str(uuid.uuid4()),
        merchant_id=merchant.id,
        amount_minor=payload.amount_minor,
        currency=payload.currency,
        description=payload.description,
    )
    db.add(item)
    db.add(
        AuditLog(
            merchant_id=merchant.id,
            actor="api-key",
            action="checkout.created",
            resource_type="checkout",
            resource_id=item.public_id,
            metadata_json="{}",
        )
    )
    db.commit()
    db.refresh(item)
    return {
        "id": item.public_id,
        "amount_minor": item.amount_minor,
        "currency": item.currency,
        "description": item.description,
        "status": item.status,
    }


@router.get("/checkouts")
def list_checkouts(
    db: Session = Depends(get_db),
    credential: str = Depends(current_merchant),
):
    merchant = merchant_record(db, credential)
    return [
        {
            "id": item.public_id,
            "amount_minor": item.amount_minor,
            "currency": item.currency,
            "description": item.description,
            "status": item.status,
            "created_at": item.created_at,
        }
        for item in (
            db.query(Checkout)
            .filter(Checkout.merchant_id == merchant.id)
            .order_by(Checkout.created_at.desc())
            .limit(100)
            .all()
        )
    ]


@router.post("/checkouts/{checkout_id}/payments")
def simulate_payment(
    checkout_id: str,
    payload: PaymentCreate,
    db: Session = Depends(get_db),
    credential: str = Depends(current_merchant),
    idempotency_key: str | None = Header(
        default=None,
        alias="Idempotency-Key",
        min_length=8,
        max_length=128,
    ),
):
    merchant = merchant_record(db, credential)

    if idempotency_key:
        previous = (
            db.query(Payment)
            .filter(
                Payment.merchant_id == merchant.id,
                Payment.idempotency_key == idempotency_key,
            )
            .first()
        )
        if previous:
            if (
                previous.checkout.public_id != checkout_id
                or previous.status != payload.outcome
            ):
                raise HTTPException(
                    status_code=409,
                    detail="Idempotency-Key was already used for a different request",
                )
            return payment_response(previous, replayed=True)

    item = (
        db.query(Checkout)
        .filter(
            Checkout.public_id == checkout_id,
            Checkout.merchant_id == merchant.id,
        )
        .with_for_update()
        .first()
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Checkout not found")

    # Recheck after acquiring the checkout lock to make retries deterministic.
    if idempotency_key:
        previous = (
            db.query(Payment)
            .filter(
                Payment.merchant_id == merchant.id,
                Payment.idempotency_key == idempotency_key,
            )
            .first()
        )
        if previous:
            if (
                previous.checkout_id != item.id
                or previous.status != payload.outcome
            ):
                raise HTTPException(
                    status_code=409,
                    detail="Idempotency-Key was already used for a different request",
                )
            return payment_response(previous, replayed=True)

    if item.status != "open":
        raise HTTPException(status_code=409, detail="Checkout is not open")

    payment = Payment(
        public_id=str(uuid.uuid4()),
        merchant_id=merchant.id,
        checkout_id=item.id,
        idempotency_key=idempotency_key,
        amount_minor=item.amount_minor,
        currency=item.currency,
        status=payload.outcome,
    )
    db.add(payment)
    db.flush()

    if payload.outcome == "approved":
        db.add_all(
            [
                LedgerEntry(
                    payment_id=payment.id,
                    account_code="asset:processor-clearing",
                    entry_type="debit",
                    amount_minor=item.amount_minor,
                    currency=item.currency,
                ),
                LedgerEntry(
                    payment_id=payment.id,
                    account_code="liability:merchant-payable",
                    entry_type="credit",
                    amount_minor=item.amount_minor,
                    currency=item.currency,
                ),
            ]
        )
        item.status = "paid"
    else:
        item.status = "declined"

    db.add(
        AuditLog(
            merchant_id=merchant.id,
            actor="api-key",
            action="payment.simulated",
            resource_type="payment",
            resource_id=payment.public_id,
            metadata_json=json.dumps(
                {"outcome": payload.outcome, "idempotency_key_used": bool(idempotency_key)}
            ),
        )
    )
    db.commit()
    db.refresh(payment)
    return payment_response(payment)
