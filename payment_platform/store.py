import hashlib
import json
import re
import secrets
import sqlite3
import uuid
from datetime import datetime, timezone


class PaymentError(Exception):
    status_code = 400


class ValidationError(PaymentError):
    status_code = 400


class NotFoundError(PaymentError):
    status_code = 404


class ConflictError(PaymentError):
    status_code = 409


class UnauthorizedError(PaymentError):
    status_code = 401


def _now():
    return datetime.now(timezone.utc).isoformat()


def _canonical_hash(payload):
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


class PaymentStore:
    def __init__(self, database_path):
        self.database_path = str(database_path)
        self._initialize()

    def _connect(self):
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    def _initialize(self):
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS merchants (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    api_key_hash TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS checkouts (
                    id TEXT PRIMARY KEY,
                    merchant_id TEXT NOT NULL REFERENCES merchants(id),
                    amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
                    currency TEXT NOT NULL CHECK (length(currency) = 3),
                    description TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('created', 'paid', 'failed')),
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS payments (
                    id TEXT PRIMARY KEY,
                    checkout_id TEXT NOT NULL UNIQUE REFERENCES checkouts(id),
                    outcome TEXT NOT NULL CHECK (outcome IN ('approved', 'declined')),
                    provider_reference TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ledger_entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    transaction_id TEXT NOT NULL,
                    account TEXT NOT NULL,
                    side TEXT NOT NULL CHECK (side IN ('debit', 'credit')),
                    amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
                    currency TEXT NOT NULL CHECK (length(currency) = 3),
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS ledger_transaction_idx
                    ON ledger_entries(transaction_id);

                CREATE TABLE IF NOT EXISTS idempotency_keys (
                    scope TEXT NOT NULL,
                    key TEXT NOT NULL,
                    request_hash TEXT NOT NULL,
                    response_json TEXT NOT NULL,
                    PRIMARY KEY (scope, key)
                );

                """
            )

    def create_merchant(self, name):
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120:
            raise ValidationError("name deve ter entre 1 e 120 caracteres.")
        merchant_id = str(uuid.uuid4())
        api_key = f"ep_test_{secrets.token_urlsafe(32)}"
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO merchants (id, name, api_key_hash, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (merchant_id, name.strip(), hashlib.sha256(api_key.encode()).hexdigest(), _now()),
            )
        return {"id": merchant_id, "name": name.strip(), "api_key": api_key}

    def authenticate_merchant(self, api_key):
        if not isinstance(api_key, str) or not api_key.startswith("ep_test_"):
            raise UnauthorizedError("Credencial de lojista inválida.")
        key_hash = hashlib.sha256(api_key.encode()).hexdigest()
        with self._connect() as connection:
            merchant = connection.execute(
                "SELECT id, name, created_at FROM merchants WHERE api_key_hash = ?",
                (key_hash,),
            ).fetchone()
        if merchant is None:
            raise UnauthorizedError("Credencial de lojista inválida.")
        return dict(merchant)

    @staticmethod
    def _validate_idempotency_key(key):
        if not isinstance(key, str) or not key or len(key) > 128:
            raise ValidationError("O header Idempotency-Key é obrigatório (1 a 128 caracteres).")

    @staticmethod
    def _idempotent_response(connection, scope, key, request_hash):
        row = connection.execute(
            "SELECT request_hash, response_json FROM idempotency_keys WHERE scope = ? AND key = ?",
            (scope, key),
        ).fetchone()
        if row is None:
            return None
        if row["request_hash"] != request_hash:
            raise ConflictError("A chave de idempotência já foi usada com outra requisição.")
        return json.loads(row["response_json"])

    @staticmethod
    def _save_idempotency(connection, scope, key, request_hash, response):
        connection.execute(
            """
            INSERT INTO idempotency_keys (scope, key, request_hash, response_json)
            VALUES (?, ?, ?, ?)
            """,
            (
                scope,
                key,
                request_hash,
                json.dumps(response, sort_keys=True, separators=(",", ":")),
            ),
        )

    def create_checkout(self, payload, idempotency_key, merchant_id):
        self._validate_idempotency_key(idempotency_key)
        if not isinstance(payload, dict):
            raise ValidationError("O corpo da requisição deve ser um objeto JSON.")
        allowed = {"amount_minor", "currency", "description"}
        if payload.keys() - allowed:
            raise ValidationError("A requisição contém campos não suportados.")

        amount_minor = payload.get("amount_minor")
        currency = payload.get("currency")
        description = payload.get("description", "")
        if type(amount_minor) is not int or amount_minor <= 0:
            raise ValidationError("amount_minor deve ser um inteiro positivo em unidades mínimas.")
        if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
            raise ValidationError("currency deve ser um código ISO 4217 em letras maiúsculas.")
        if not isinstance(description, str) or len(description) > 500:
            raise ValidationError("description deve ser uma string de até 500 caracteres.")

        clean_payload = {
            "merchant_id": merchant_id,
            "amount_minor": amount_minor,
            "currency": currency,
            "description": description,
        }
        request_hash = _canonical_hash(clean_payload)
        scope = f"checkout:{merchant_id}"
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            replay = self._idempotent_response(connection, scope, idempotency_key, request_hash)
            if replay is not None:
                return replay

            checkout = {
                "id": str(uuid.uuid4()),
                **clean_payload,
                "status": "created",
                "created_at": _now(),
            }
            connection.execute(
                """
                INSERT INTO checkouts
                    (id, merchant_id, amount_minor, currency, description, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    checkout["id"],
                    checkout["merchant_id"],
                    checkout["amount_minor"],
                    checkout["currency"],
                    checkout["description"],
                    checkout["status"],
                    checkout["created_at"],
                ),
            )
            self._save_idempotency(connection, scope, idempotency_key, request_hash, checkout)
            return checkout

    def get_checkout(self, checkout_id, merchant_id):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM checkouts WHERE id = ? AND merchant_id = ?",
                (checkout_id, merchant_id),
            ).fetchone()
        if row is None:
            raise NotFoundError("Checkout não encontrado.")
        return dict(row)

    def process_payment(self, checkout_id, payload, idempotency_key, merchant_id):
        self._validate_idempotency_key(idempotency_key)
        if not isinstance(payload, dict) or payload.keys() != {"outcome"}:
            raise ValidationError("Informe somente outcome: 'approved' ou 'declined'.")
        outcome = payload["outcome"]
        if outcome not in ("approved", "declined"):
            raise ValidationError("outcome deve ser 'approved' ou 'declined'.")

        request_payload = {"checkout_id": checkout_id, "outcome": outcome}
        request_hash = _canonical_hash(request_payload)
        scope = f"payment:{merchant_id}"
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            replay = self._idempotent_response(connection, scope, idempotency_key, request_hash)
            if replay is not None:
                return replay

            checkout = connection.execute(
                "SELECT * FROM checkouts WHERE id = ? AND merchant_id = ?",
                (checkout_id, merchant_id),
            ).fetchone()
            if checkout is None:
                raise NotFoundError("Checkout não encontrado.")
            if checkout["status"] != "created":
                raise ConflictError("Este checkout já recebeu uma tentativa de pagamento.")

            payment_id = str(uuid.uuid4())
            created_at = _now()
            provider_reference = f"sim_{uuid.uuid4().hex}"
            status = "paid" if outcome == "approved" else "failed"
            connection.execute(
                """
                INSERT INTO payments (id, checkout_id, outcome, provider_reference, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (payment_id, checkout_id, outcome, provider_reference, created_at),
            )
            connection.execute(
                "UPDATE checkouts SET status = ? WHERE id = ?", (status, checkout_id)
            )

            if outcome == "approved":
                amount = checkout["amount_minor"]
                currency = checkout["currency"]
                entries = (
                    (f"asset:processor-clearing:{currency}", "debit", amount),
                    (f"liability:merchant:{checkout['merchant_id']}:{currency}", "credit", amount),
                )
                if sum(value for _, side, value in entries if side == "debit") != sum(
                    value for _, side, value in entries if side == "credit"
                ):
                    raise RuntimeError("Transação do ledger desbalanceada.")
                connection.executemany(
                    """
                    INSERT INTO ledger_entries
                        (transaction_id, account, side, amount_minor, currency, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (payment_id, account, side, value, currency, created_at)
                        for account, side, value in entries
                    ],
                )

            response = {
                "id": payment_id,
                "checkout_id": checkout_id,
                "outcome": outcome,
                "provider_reference": provider_reference,
                "created_at": created_at,
                "ledger_transaction_id": payment_id if outcome == "approved" else None,
            }
            self._save_idempotency(connection, scope, idempotency_key, request_hash, response)
            return response

    def get_ledger_entries(self, transaction_id, merchant_id):
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT ledger_entries.transaction_id, account, side,
                       ledger_entries.amount_minor, ledger_entries.currency,
                       ledger_entries.created_at
                FROM ledger_entries
                JOIN payments ON payments.id = ledger_entries.transaction_id
                JOIN checkouts ON checkouts.id = payments.checkout_id
                WHERE transaction_id = ? AND checkouts.merchant_id = ?
                ORDER BY ledger_entries.id
                """,
                (transaction_id, merchant_id),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_checkouts(self, merchant_id, limit):
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT checkouts.*, payments.id AS payment_id, payments.outcome,
                       payments.provider_reference
                FROM checkouts
                LEFT JOIN payments ON payments.checkout_id = checkouts.id
                WHERE checkouts.merchant_id = ?
                ORDER BY checkouts.created_at DESC
                LIMIT ?
                """,
                (merchant_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_dashboard_summary(self, merchant_id):
        with self._connect() as connection:
            counts = connection.execute(
                """
                SELECT status, COUNT(*) AS count
                FROM checkouts
                WHERE merchant_id = ?
                GROUP BY status
                """,
                (merchant_id,),
            ).fetchall()
            volumes = connection.execute(
                """
                SELECT checkouts.currency, SUM(checkouts.amount_minor) AS amount_minor
                FROM checkouts
                JOIN payments ON payments.checkout_id = checkouts.id
                WHERE checkouts.merchant_id = ? AND payments.outcome = 'approved'
                GROUP BY checkouts.currency
                ORDER BY checkouts.currency
                """,
                (merchant_id,),
            ).fetchall()
        result = {"created": 0, "paid": 0, "failed": 0}
        for row in counts:
            result[row["status"]] = row["count"]
        return {
            "checkouts": sum(result.values()),
            "by_status": result,
            "approved_volume": [dict(row) for row in volumes],
        }
