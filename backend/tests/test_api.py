from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.core.config import settings
from app.db.session import engine as configured_engine
from app.models.entities import LedgerEntry, Payment

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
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

def test_checkout_requires_api_key():
    response = client.get("/api/v1/checkouts")
    assert response.status_code == 401

def test_create_and_list_checkout():
    response = client.post("/api/v1/checkouts", headers=HEADERS, json={"amount_minor": 2590, "currency": "BRL", "description": "Pedido teste"})
    assert response.status_code == 201
    checkout_id = response.json()["id"]
    listed = client.get("/api/v1/checkouts", headers=HEADERS)
    assert listed.status_code == 200
    assert any(item["id"] == checkout_id for item in listed.json())

def test_approved_payment_creates_balanced_ledger():
    checkout = client.post("/api/v1/checkouts", headers=HEADERS, json={"amount_minor": 1000, "currency": "BRL", "description": "Aprovado"}).json()
    payment = client.post(f"/api/v1/checkouts/{checkout['id']}/payments", headers=HEADERS, json={"outcome": "approved"})
    assert payment.status_code == 200
    assert payment.json()["status"] == "approved"
    with TestingSession() as db:
        entries = db.scalars(select(LedgerEntry)).all()
        assert len(entries) == 2
        assert sum(x.amount_minor for x in entries if x.entry_type == "debit") == sum(x.amount_minor for x in entries if x.entry_type == "credit") == 1000

def test_declined_payment_does_not_create_ledger():
    checkout = client.post("/api/v1/checkouts", headers=HEADERS, json={"amount_minor": 500, "currency": "BRL", "description": "Recusado"}).json()
    payment = client.post(f"/api/v1/checkouts/{checkout['id']}/payments", headers=HEADERS, json={"outcome": "declined"})
    assert payment.status_code == 200
    assert payment.json()["status"] == "declined"
    with TestingSession() as db:
        assert db.scalars(select(LedgerEntry)).all() == []

def test_checkout_cannot_be_paid_twice():
    checkout = client.post("/api/v1/checkouts", headers=HEADERS, json={"amount_minor": 700, "currency": "BRL", "description": "Uma tentativa"}).json()
    url = f"/api/v1/checkouts/{checkout['id']}/payments"
    assert client.post(url, headers=HEADERS, json={"outcome": "approved"}).status_code == 200
    assert client.post(url, headers=HEADERS, json={"outcome": "approved"}).status_code == 409


def test_configured_database_accepts_full_schema():
    Base.metadata.create_all(configured_engine)
    tables = set(inspect(configured_engine).get_table_names())
    assert {"merchants", "customers", "checkouts", "payments", "ledger_entries", "webhook_endpoints", "webhook_deliveries", "audit_logs"} <= tables
    Base.metadata.drop_all(configured_engine)
