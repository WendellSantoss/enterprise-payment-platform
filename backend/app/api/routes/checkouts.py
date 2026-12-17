import json
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies import lojista_autenticado
from app.db.session import get_db
from app.models.entities import AuditLog, Checkout, LedgerEntry, Merchant, Payment, WebhookDelivery, WebhookEndpoint
from app.schemas.checkout import CheckoutCreate, PaymentCreate

router = APIRouter(prefix="/api/v1", tags=["Checkouts e pagamentos"])


def registrar_evento_webhook(db: Session, lojista_id: int, tipo: str, dados: dict) -> None:
    destinos = (
        db.query(WebhookEndpoint)
        .filter(
            WebhookEndpoint.merchant_id == lojista_id,
            WebhookEndpoint.enabled.is_(True),
        )
        .all()
    )
    for destino in destinos:
        db.add(
            WebhookDelivery(
                endpoint_id=destino.id,
                event_type=tipo,
                payload=json.dumps(dados, ensure_ascii=False),
                status="pending",
                attempts=0,
            )
        )


def resposta_pagamento(pagamento: Payment, repeticao: bool = False) -> dict:
    return {
        "id": pagamento.public_id,
        "status": pagamento.status,
        "amount_minor": pagamento.amount_minor,
        "currency": pagamento.currency,
        "idempotent_replay": repeticao,
    }


@router.post("/checkouts", status_code=201)
def criar_checkout(
    payload: CheckoutCreate,
    db: Session = Depends(get_db),
    lojista: Merchant = Depends(lojista_autenticado),
):
    checkout = Checkout(
        public_id=str(uuid.uuid4()),
        merchant_id=lojista.id,
        amount_minor=payload.amount_minor,
        currency=payload.currency,
        description=payload.description,
    )
    db.add(checkout)
    db.add(
        AuditLog(
            merchant_id=lojista.id,
            actor="chave-api",
            action="checkout.criado",
            resource_type="checkout",
            resource_id=checkout.public_id,
            metadata_json="{}",
        )
    )
    registrar_evento_webhook(
        db,
        lojista.id,
        "checkout.created",
        {
            "checkout_id": checkout.public_id,
            "amount_minor": checkout.amount_minor,
            "currency": checkout.currency,
            "status": checkout.status,
        },
    )
    db.commit()
    db.refresh(checkout)
    return {
        "id": checkout.public_id,
        "amount_minor": checkout.amount_minor,
        "currency": checkout.currency,
        "description": checkout.description,
        "status": checkout.status,
    }


@router.get("/checkouts")
def listar_checkouts(
    db: Session = Depends(get_db),
    lojista: Merchant = Depends(lojista_autenticado),
):
    return [
        {
            "id": checkout.public_id,
            "amount_minor": checkout.amount_minor,
            "currency": checkout.currency,
            "description": checkout.description,
            "status": checkout.status,
            "created_at": checkout.created_at,
        }
        for checkout in (
            db.query(Checkout)
            .filter(Checkout.merchant_id == lojista.id)
            .order_by(Checkout.created_at.desc())
            .limit(100)
            .all()
        )
    ]


@router.post("/checkouts/{checkout_id}/payments")
def simular_pagamento(
    checkout_id: str,
    payload: PaymentCreate,
    db: Session = Depends(get_db),
    lojista: Merchant = Depends(lojista_autenticado),
    chave_idempotencia: str | None = Header(
        default=None,
        alias="Idempotency-Key",
        min_length=8,
        max_length=128,
    ),
):
    if chave_idempotencia:
        anterior = (
            db.query(Payment)
            .filter(
                Payment.merchant_id == lojista.id,
                Payment.idempotency_key == chave_idempotencia,
            )
            .first()
        )
        if anterior:
            if (
                anterior.checkout.public_id != checkout_id
                or anterior.status != payload.outcome
            ):
                raise HTTPException(
                    status_code=409,
                    detail="A chave de idempotência já foi usada em outra solicitação",
                )
            return resposta_pagamento(anterior, repeticao=True)

    checkout = (
        db.query(Checkout)
        .filter(
            Checkout.public_id == checkout_id,
            Checkout.merchant_id == lojista.id,
        )
        .with_for_update()
        .first()
    )
    if checkout is None:
        raise HTTPException(status_code=404, detail="Checkout não encontrado")

    if chave_idempotencia:
        anterior = (
            db.query(Payment)
            .filter(
                Payment.merchant_id == lojista.id,
                Payment.idempotency_key == chave_idempotencia,
            )
            .first()
        )
        if anterior:
            if anterior.checkout_id != checkout.id or anterior.status != payload.outcome:
                raise HTTPException(
                    status_code=409,
                    detail="A chave de idempotência já foi usada em outra solicitação",
                )
            return resposta_pagamento(anterior, repeticao=True)

    if checkout.status != "open":
        raise HTTPException(status_code=409, detail="O checkout não está aberto")

    pagamento = Payment(
        public_id=str(uuid.uuid4()),
        merchant_id=lojista.id,
        checkout_id=checkout.id,
        idempotency_key=chave_idempotencia,
        amount_minor=checkout.amount_minor,
        currency=checkout.currency,
        status=payload.outcome,
    )
    db.add(pagamento)
    db.flush()

    if payload.outcome == "approved":
        db.add_all(
            [
                LedgerEntry(
                    payment_id=pagamento.id,
                    account_code="asset:processor-clearing",
                    entry_type="debit",
                    amount_minor=checkout.amount_minor,
                    currency=checkout.currency,
                ),
                LedgerEntry(
                    payment_id=pagamento.id,
                    account_code="liability:merchant-payable",
                    entry_type="credit",
                    amount_minor=checkout.amount_minor,
                    currency=checkout.currency,
                ),
            ]
        )
        checkout.status = "paid"
    else:
        checkout.status = "declined"

    db.add(
        AuditLog(
            merchant_id=lojista.id,
            actor="chave-api",
            action="pagamento.simulado",
            resource_type="pagamento",
            resource_id=pagamento.public_id,
            metadata_json=json.dumps(
                {"resultado": payload.outcome, "chave_idempotencia_utilizada": bool(chave_idempotencia)}
            ),
        )
    )
    registrar_evento_webhook(
        db,
        lojista.id,
        "payment.simulated",
        {
            "payment_id": pagamento.public_id,
            "checkout_id": checkout.public_id,
            "amount_minor": pagamento.amount_minor,
            "currency": pagamento.currency,
            "status": pagamento.status,
        },
    )
    db.commit()
    db.refresh(pagamento)
    return resposta_pagamento(pagamento)
