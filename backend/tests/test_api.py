from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.base import Base
from app.db.session import engine as configured_engine
from app.db.session import get_db
from app.main import app
from app.models.entities import LedgerEntry, Payment, WebhookDelivery, WebhookEndpoint

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(engine)


def override_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_db
client = TestClient(app)
HEADERS = {"X-API-Key": settings.payment_api_key}


def setup_function():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def create_checkout(amount=1000):
    response = client.post(
        "/api/v1/checkouts",
        headers=HEADERS,
        json={"amount_minor": amount, "currency": "BRL", "description": "Teste"},
    )
    assert response.status_code == 201
    return response.json()


def test_admin_can_create_isolated_merchant_and_revoke_its_key():
    admin_headers = {"X-Admin-API-Key": settings.admin_api_key}
    created = client.post(
        "/api/v1/admin/merchants",
        headers=admin_headers,
        json={"name": "Loja Teste", "email": "loja-teste@example.test"},
    )
    assert created.status_code == 201
    issued_key = created.json()["api_key"]
    merchant_headers = {"X-API-Key": issued_key}

    checkout = client.post(
        "/api/v1/checkouts",
        headers=merchant_headers,
        json={"amount_minor": 3500, "currency": "BRL", "description": "Pedido isolado"},
    )
    assert checkout.status_code == 201
    assert len(client.get("/api/v1/checkouts", headers=merchant_headers).json()) == 1
    assert client.get("/api/v1/checkouts", headers=HEADERS).json() == []

    disabled = client.post(
        f"/api/v1/admin/merchants/{created.json()['id']}/disable",
        headers=admin_headers,
    )
    assert disabled.status_code == 200
    assert client.get("/api/v1/checkouts", headers=merchant_headers).status_code == 401


def test_admin_endpoint_rejects_invalid_admin_key():
    response = client.post(
        "/api/v1/admin/merchants",
        headers={"X-Admin-API-Key": "wrong-admin-key"},
        json={"name": "Loja Inválida", "email": "loja-invalida@example.test"},
    )
    assert response.status_code == 401


def test_checkout_requires_api_key():
    response = client.get("/api/v1/checkouts")
    assert response.status_code == 401


def test_create_and_list_checkout():
    checkout = create_checkout(2590)
    listed = client.get("/api/v1/checkouts", headers=HEADERS)
    assert listed.status_code == 200
    assert any(item["id"] == checkout["id"] for item in listed.json())


def test_checkout_rejects_non_positive_amount():
    response = client.post(
        "/api/v1/checkouts",
        headers=HEADERS,
        json={"amount_minor": 0, "currency": "BRL"},
    )
    assert response.status_code == 422


def test_approved_payment_creates_balanced_ledger():
    checkout = create_checkout()
    payment = client.post(
        f"/api/v1/checkouts/{checkout['id']}/payments",
        headers=HEADERS,
        json={"outcome": "approved"},
    )
    assert payment.status_code == 200
    assert payment.json()["status"] == "approved"
    with TestingSession() as db:
        entries = db.scalars(select(LedgerEntry)).all()
        assert len(entries) == 2
        debits = sum(x.amount_minor for x in entries if x.entry_type == "debit")
        credits = sum(x.amount_minor for x in entries if x.entry_type == "credit")
        assert debits == credits == 1000


def test_declined_payment_does_not_create_ledger():
    checkout = create_checkout(500)
    payment = client.post(
        f"/api/v1/checkouts/{checkout['id']}/payments",
        headers=HEADERS,
        json={"outcome": "declined"},
    )
    assert payment.status_code == 200
    assert payment.json()["status"] == "declined"
    with TestingSession() as db:
        assert db.scalars(select(LedgerEntry)).all() == []


def test_checkout_cannot_be_paid_twice_without_idempotency_key():
    checkout = create_checkout(700)
    url = f"/api/v1/checkouts/{checkout['id']}/payments"
    assert client.post(url, headers=HEADERS, json={"outcome": "approved"}).status_code == 200
    assert client.post(url, headers=HEADERS, json={"outcome": "approved"}).status_code == 409


def test_payment_idempotency_replays_original_result():
    checkout = create_checkout(1200)
    url = f"/api/v1/checkouts/{checkout['id']}/payments"
    headers = {**HEADERS, "Idempotency-Key": "order-2026-0001"}
    first = client.post(url, headers=headers, json={"outcome": "approved"})
    second = client.post(url, headers=headers, json={"outcome": "approved"})
    assert first.status_code == second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    assert second.json()["idempotent_replay"] is True
    with TestingSession() as db:
        assert len(db.scalars(select(Payment)).all()) == 1
        assert len(db.scalars(select(LedgerEntry)).all()) == 2


def test_idempotency_key_cannot_be_reused_for_different_payload():
    checkout = create_checkout(1200)
    url = f"/api/v1/checkouts/{checkout['id']}/payments"
    headers = {**HEADERS, "Idempotency-Key": "order-2026-0002"}
    assert client.post(url, headers=headers, json={"outcome": "approved"}).status_code == 200
    conflict = client.post(url, headers=headers, json={"outcome": "declined"})
    assert conflict.status_code == 409


def test_configured_database_accepts_full_schema():
    Base.metadata.create_all(configured_engine)
    tables = set(inspect(configured_engine).get_table_names())
    assert {
        "merchants",
        "customers",
        "checkouts",
        "payments",
        "ledger_entries",
        "webhook_endpoints",
        "webhook_deliveries",
        "audit_logs",
    } <= tables
    Base.metadata.drop_all(configured_engine)


def test_webhook_outbox_records_checkout_and_payment_events():
    endpoint = client.post(
        "/api/v1/webhooks/endpoints",
        headers=HEADERS,
        json={"url": "https://example.test/events"},
    )
    assert endpoint.status_code == 201
    secret = endpoint.json()["secret"]

    with TestingSession() as db:
        stored = db.query(WebhookEndpoint).filter_by(id=endpoint.json()["id"]).one()
        assert stored.secret_hash != secret
        assert stored.secret_hash
        assert stored.enabled is True

    checkout = create_checkout(2400)
    deliveries = client.get("/api/v1/webhooks/deliveries", headers=HEADERS)
    assert deliveries.status_code == 200
    assert [item["event_type"] for item in deliveries.json()] == ["checkout.created"]

    payment = client.post(
        f"/api/v1/checkouts/{checkout['id']}/payments",
        headers=HEADERS,
        json={"outcome": "approved"},
    )
    assert payment.status_code == 200

    deliveries = client.get("/api/v1/webhooks/deliveries", headers=HEADERS)
    assert deliveries.status_code == 200
    assert {item["event_type"] for item in deliveries.json()} == {
        "checkout.created",
        "payment.simulated",
    }
    assert all(item["status"] == "pending" for item in deliveries.json())
