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

                CREATE TABLE IF NOT EXISTS refunds (
                    id TEXT PRIMARY KEY,
                    merchant_id TEXT NOT NULL REFERENCES merchants(id),
                    payment_id TEXT NOT NULL REFERENCES payments(id),
                    amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS refunds_payment_idx
                    ON refunds(payment_id);

                CREATE TABLE IF NOT EXISTS webhook_events (
                    id TEXT PRIMARY KEY,
                    merchant_id TEXT NOT NULL REFERENCES merchants(id),
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending'
                        CHECK (status IN ('pending', 'acknowledged')),
                    created_at TEXT NOT NULL,
                    acknowledged_at TEXT
                );

                CREATE INDEX IF NOT EXISTS webhook_events_merchant_status_idx
                    ON webhook_events(merchant_id, status, created_at);

                CREATE TABLE IF NOT EXISTS reconciliation_imports (
                    id TEXT PRIMARY KEY,
                    merchant_id TEXT NOT NULL REFERENCES merchants(id),
                    record_count INTEGER NOT NULL,
                    matched_count INTEGER NOT NULL,
                    unmatched_count INTEGER NOT NULL,
                    mismatch_count INTEGER NOT NULL,
                    duplicate_count INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS reconciliation_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    import_id TEXT NOT NULL REFERENCES reconciliation_imports(id),
                    reference TEXT NOT NULL,
                    amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
                    currency TEXT NOT NULL CHECK (length(currency) = 3),
                    status TEXT NOT NULL
                        CHECK (status IN ('matched', 'unmatched', 'mismatch', 'duplicate')),
                    payment_id TEXT REFERENCES payments(id),
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS reconciliation_import_idx
                    ON reconciliation_items(import_id, id);

                CREATE TABLE IF NOT EXISTS payouts (
                    id TEXT PRIMARY KEY,
                    merchant_id TEXT NOT NULL REFERENCES merchants(id),
                    amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
                    currency TEXT NOT NULL CHECK (length(currency) = 3),
                    status TEXT NOT NULL CHECK (status IN ('simulated')),
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS payouts_merchant_created_idx
                    ON payouts(merchant_id, created_at);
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

    @staticmethod
    def _queue_webhook_event(connection, merchant_id, event_type, data, created_at):
        event_id = str(uuid.uuid4())
        payload = {
            "id": event_id,
            "type": event_type,
            "created_at": created_at,
            "data": data,
        }
        connection.execute(
            """
            INSERT INTO webhook_events
                (id, merchant_id, event_type, payload_json, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                event_id,
                merchant_id,
                event_type,
                json.dumps(payload, sort_keys=True, separators=(",", ":")),
                created_at,
            ),
        )
        return event_id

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

            self._queue_webhook_event(
                connection,
                merchant_id,
                f"payment.{outcome}",
                {
                    "payment_id": payment_id,
                    "checkout_id": checkout_id,
                    "amount_minor": checkout["amount_minor"],
                    "currency": checkout["currency"],
                    "provider_reference": provider_reference,
                },
                created_at,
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
                SELECT ledger.id AS id, ledger.transaction_id, ledger.account, ledger.side,
                       ledger.amount_minor, ledger.currency, ledger.created_at
                FROM ledger_entries AS ledger
                JOIN payments ON payments.id = ledger.transaction_id
                JOIN checkouts ON checkouts.id = payments.checkout_id
                WHERE ledger.transaction_id = ? AND checkouts.merchant_id = ?
                UNION ALL
                SELECT ledger.id AS id, ledger.transaction_id, ledger.account, ledger.side,
                       ledger.amount_minor, ledger.currency, ledger.created_at
                FROM ledger_entries AS ledger
                JOIN refunds ON refunds.id = ledger.transaction_id
                WHERE ledger.transaction_id = ? AND refunds.merchant_id = ?
                UNION ALL
                SELECT ledger.id AS id, ledger.transaction_id, ledger.account, ledger.side,
                       ledger.amount_minor, ledger.currency, ledger.created_at
                FROM ledger_entries AS ledger
                JOIN payouts ON payouts.id = ledger.transaction_id
                WHERE ledger.transaction_id = ? AND payouts.merchant_id = ?
                ORDER BY id
                """,
                (
                    transaction_id,
                    merchant_id,
                    transaction_id,
                    merchant_id,
                    transaction_id,
                    merchant_id,
                ),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_checkouts(self, merchant_id, limit):
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT checkouts.*, payments.id AS payment_id, payments.outcome,
                       payments.provider_reference,
                       COALESCE((
                           SELECT SUM(refunds.amount_minor)
                           FROM refunds WHERE refunds.payment_id = payments.id
                       ), 0) AS refunded_amount_minor,
                       CASE WHEN payments.outcome = 'approved'
                           THEN checkouts.amount_minor - COALESCE((
                               SELECT SUM(refunds.amount_minor)
                               FROM refunds WHERE refunds.payment_id = payments.id
                           ), 0)
                           ELSE 0
                       END AS refundable_amount_minor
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
            refund_volumes = connection.execute(
                """
                SELECT checkouts.currency, SUM(refunds.amount_minor) AS amount_minor
                FROM refunds
                JOIN payments ON payments.id = refunds.payment_id
                JOIN checkouts ON checkouts.id = payments.checkout_id
                WHERE refunds.merchant_id = ?
                GROUP BY checkouts.currency
                ORDER BY checkouts.currency
                """,
                (merchant_id,),
            ).fetchall()
            refund_count = connection.execute(
                "SELECT COUNT(*) FROM refunds WHERE merchant_id = ?", (merchant_id,)
            ).fetchone()[0]
            payout_volumes = connection.execute(
                """
                SELECT currency, SUM(amount_minor) AS amount_minor
                FROM payouts
                WHERE merchant_id = ?
                GROUP BY currency
                ORDER BY currency
                """,
                (merchant_id,),
            ).fetchall()
            payout_count = connection.execute(
                "SELECT COUNT(*) FROM payouts WHERE merchant_id = ?", (merchant_id,)
            ).fetchone()[0]
        result = {"created": 0, "paid": 0, "failed": 0}
        for row in counts:
            result[row["status"]] = row["count"]
        return {
            "checkouts": sum(result.values()),
            "by_status": result,
            "approved_volume": [dict(row) for row in volumes],
            "refund_count": refund_count,
            "refunded_volume": [dict(row) for row in refund_volumes],
            "payout_count": payout_count,
            "payout_volume": [dict(row) for row in payout_volumes],
            "available_balances": self.get_balances(merchant_id),
        }

    def get_balances(self, merchant_id):
        account_prefix = f"liability:merchant:{merchant_id}:"
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT currency,
                       SUM(CASE side WHEN 'credit' THEN amount_minor ELSE -amount_minor END)
                           AS available_minor
                FROM ledger_entries
                WHERE account LIKE ?
                GROUP BY currency
                HAVING SUM(
                    CASE side WHEN 'credit' THEN amount_minor ELSE -amount_minor END
                ) != 0
                ORDER BY currency
                """,
                (f"{account_prefix}%",),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_payouts(self, merchant_id, limit):
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, amount_minor, currency, status, created_at
                FROM payouts
                WHERE merchant_id = ?
                ORDER BY created_at DESC, id DESC
                LIMIT ?
                """,
                (merchant_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def create_payout(self, payload, idempotency_key, merchant_id):
        self._validate_idempotency_key(idempotency_key)
        if not isinstance(payload, dict) or payload.keys() != {
            "amount_minor",
            "currency",
        }:
            raise ValidationError("Informe somente amount_minor e currency.")
        amount_minor = payload["amount_minor"]
        currency = payload["currency"]
        if type(amount_minor) is not int or amount_minor <= 0:
            raise ValidationError("amount_minor deve ser um inteiro positivo.")
        if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
            raise ValidationError("currency deve ter três letras maiúsculas.")

        request_payload = {"amount_minor": amount_minor, "currency": currency}
        request_hash = _canonical_hash(request_payload)
        scope = f"payout:{merchant_id}"
        account = f"liability:merchant:{merchant_id}:{currency}"
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            replay = self._idempotent_response(
                connection, scope, idempotency_key, request_hash
            )
            if replay is not None:
                return replay

            available = connection.execute(
                """
                SELECT COALESCE(SUM(
                    CASE side WHEN 'credit' THEN amount_minor ELSE -amount_minor END
                ), 0)
                FROM ledger_entries
                WHERE account = ?
                """,
                (account,),
            ).fetchone()[0]
            if amount_minor > available:
                raise ConflictError("Saldo disponível insuficiente para o repasse.")

            payout_id = str(uuid.uuid4())
            created_at = _now()
            connection.execute(
                """
                INSERT INTO payouts (id, merchant_id, amount_minor, currency, status, created_at)
                VALUES (?, ?, ?, ?, 'simulated', ?)
                """,
                (payout_id, merchant_id, amount_minor, currency, created_at),
            )
            entries = (
                (account, "debit", amount_minor),
                (f"asset:processor-clearing:{currency}", "credit", amount_minor),
            )
            connection.executemany(
                """
                INSERT INTO ledger_entries
                    (transaction_id, account, side, amount_minor, currency, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (payout_id, ledger_account, side, value, currency, created_at)
                    for ledger_account, side, value in entries
                ],
            )
            self._queue_webhook_event(
                connection,
                merchant_id,
                "payout.simulated",
                {
                    "payout_id": payout_id,
                    "amount_minor": amount_minor,
                    "currency": currency,
                },
                created_at,
            )
            response = {
                "id": payout_id,
                "amount_minor": amount_minor,
                "currency": currency,
                "status": "simulated",
                "created_at": created_at,
                "ledger_transaction_id": payout_id,
            }
            self._save_idempotency(connection, scope, idempotency_key, request_hash, response)
            return response

    def create_refund(self, payment_id, payload, idempotency_key, merchant_id):
        self._validate_idempotency_key(idempotency_key)
        if not isinstance(payload, dict) or payload.keys() != {"amount_minor"}:
            raise ValidationError("Informe somente amount_minor para o estorno.")
        amount_minor = payload["amount_minor"]
        if type(amount_minor) is not int or amount_minor <= 0:
            raise ValidationError("amount_minor deve ser um inteiro positivo.")

        request_payload = {
            "payment_id": payment_id,
            "amount_minor": amount_minor,
        }
        request_hash = _canonical_hash(request_payload)
        scope = f"refund:{merchant_id}"
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            replay = self._idempotent_response(
                connection, scope, idempotency_key, request_hash
            )
            if replay is not None:
                return replay

            payment = connection.execute(
                """
                SELECT payments.id, payments.outcome, checkouts.merchant_id,
                       checkouts.amount_minor AS payment_amount, checkouts.currency
                FROM payments
                JOIN checkouts ON checkouts.id = payments.checkout_id
                WHERE payments.id = ? AND checkouts.merchant_id = ?
                """,
                (payment_id, merchant_id),
            ).fetchone()
            if payment is None:
                raise NotFoundError("Pagamento não encontrado.")
            if payment["outcome"] != "approved":
                raise ConflictError("Somente pagamentos aprovados podem ser estornados.")
            refunded = connection.execute(
                "SELECT COALESCE(SUM(amount_minor), 0) FROM refunds WHERE payment_id = ?",
                (payment_id,),
            ).fetchone()[0]
            remaining = payment["payment_amount"] - refunded
            if amount_minor > remaining:
                raise ConflictError("O valor do estorno excede o saldo reembolsável.")

            refund_id = str(uuid.uuid4())
            created_at = _now()
            connection.execute(
                """
                INSERT INTO refunds (id, merchant_id, payment_id, amount_minor, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (refund_id, merchant_id, payment_id, amount_minor, created_at),
            )
            currency = payment["currency"]
            entries = (
                (
                    f"liability:merchant:{merchant_id}:{currency}",
                    "debit",
                    amount_minor,
                ),
                (f"asset:processor-clearing:{currency}", "credit", amount_minor),
            )
            connection.executemany(
                """
                INSERT INTO ledger_entries
                    (transaction_id, account, side, amount_minor, currency, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (refund_id, account, side, value, currency, created_at)
                    for account, side, value in entries
                ],
            )
            self._queue_webhook_event(
                connection,
                merchant_id,
                "payment.refunded",
                {
                    "refund_id": refund_id,
                    "payment_id": payment_id,
                    "amount_minor": amount_minor,
                    "currency": currency,
                },
                created_at,
            )
            response = {
                "id": refund_id,
                "payment_id": payment_id,
                "amount_minor": amount_minor,
                "currency": currency,
                "status": "succeeded",
                "created_at": created_at,
                "ledger_transaction_id": refund_id,
            }
            self._save_idempotency(connection, scope, idempotency_key, request_hash, response)
            return response

    def list_webhook_events(self, merchant_id, limit):
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, event_type, payload_json, status, created_at, acknowledged_at
                FROM webhook_events
                WHERE merchant_id = ? AND status = 'pending'
                ORDER BY created_at, id
                LIMIT ?
                """,
                (merchant_id, limit),
            ).fetchall()
        events = []
        for row in rows:
            event = dict(row)
            event["payload"] = json.loads(event.pop("payload_json"))
            events.append(event)
        return events

    def acknowledge_webhook_event(self, event_id, merchant_id):
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT status, acknowledged_at FROM webhook_events WHERE id = ? AND merchant_id = ?",
                (event_id, merchant_id),
            ).fetchone()
            if row is None:
                raise NotFoundError("Evento de webhook não encontrado.")
            if row["status"] == "pending":
                acknowledged_at = _now()
                connection.execute(
                    """
                    UPDATE webhook_events SET status = 'acknowledged', acknowledged_at = ?
                    WHERE id = ? AND merchant_id = ?
                    """,
                    (acknowledged_at, event_id, merchant_id),
                )
            else:
                acknowledged_at = row["acknowledged_at"]
        return {
            "id": event_id,
            "status": "acknowledged",
            "acknowledged_at": acknowledged_at,
        }

    def import_reconciliation(self, payload, idempotency_key, merchant_id):
        self._validate_idempotency_key(idempotency_key)
        if not isinstance(payload, dict) or payload.keys() != {"records"}:
            raise ValidationError("Informe somente o campo records.")
        records = payload["records"]
        if not isinstance(records, list) or not records or len(records) > 1000:
            raise ValidationError("records deve conter de 1 a 1000 lançamentos.")

        normalized = []
        for record in records:
            if not isinstance(record, dict) or record.keys() != {
                "reference",
                "amount_minor",
                "currency",
            }:
                raise ValidationError(
                    "Cada lançamento deve conter reference, amount_minor e currency."
                )
            reference = record["reference"]
            amount_minor = record["amount_minor"]
            currency = record["currency"]
            if not isinstance(reference, str) or not reference.strip() or len(reference) > 128:
                raise ValidationError("reference deve ter entre 1 e 128 caracteres.")
            if type(amount_minor) is not int or amount_minor <= 0:
                raise ValidationError("amount_minor deve ser um inteiro positivo.")
            if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
                raise ValidationError("currency deve ser um código ISO 4217 em maiúsculas.")
            normalized.append(
                {
                    "reference": reference.strip(),
                    "amount_minor": amount_minor,
                    "currency": currency,
                }
            )

        request_hash = _canonical_hash({"records": normalized})
        scope = f"reconciliation:{merchant_id}"
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            replay = self._idempotent_response(
                connection, scope, idempotency_key, request_hash
            )
            if replay is not None:
                return replay

            import_id = str(uuid.uuid4())
            created_at = _now()
            seen = set()
            counts = {"matched": 0, "unmatched": 0, "mismatch": 0, "duplicate": 0}
            item_rows = []
            for record in normalized:
                reference = record["reference"]
                payment_id = None
                if reference in seen:
                    status = "duplicate"
                else:
                    seen.add(reference)
                    payment = connection.execute(
                        """
                        SELECT payments.id, checkouts.amount_minor, checkouts.currency
                        FROM payments
                        JOIN checkouts ON checkouts.id = payments.checkout_id
                        WHERE payments.provider_reference = ?
                          AND payments.outcome = 'approved'
                          AND checkouts.merchant_id = ?
                        """,
                        (reference, merchant_id),
                    ).fetchone()
                    if payment is None:
                        status = "unmatched"
                    else:
                        payment_id = payment["id"]
                        status = (
                            "matched"
                            if payment["amount_minor"] == record["amount_minor"]
                            and payment["currency"] == record["currency"]
                            else "mismatch"
                        )
                counts[status] += 1
                item_rows.append(
                    (
                        import_id,
                        reference,
                        record["amount_minor"],
                        record["currency"],
                        status,
                        payment_id,
                        created_at,
                    )
                )

            connection.execute(
                """
                INSERT INTO reconciliation_imports
                    (id, merchant_id, record_count, matched_count, unmatched_count,
                     mismatch_count, duplicate_count, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    import_id,
                    merchant_id,
                    len(normalized),
                    counts["matched"],
                    counts["unmatched"],
                    counts["mismatch"],
                    counts["duplicate"],
                    created_at,
                ),
            )
            connection.executemany(
                """
                INSERT INTO reconciliation_items
                    (import_id, reference, amount_minor, currency, status, payment_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                item_rows,
            )
            response = {
                "id": import_id,
                "record_count": len(normalized),
                **counts,
                "created_at": created_at,
            }
            self._save_idempotency(connection, scope, idempotency_key, request_hash, response)
            return response

    def get_reconciliation_import(self, import_id, merchant_id):
        with self._connect() as connection:
            batch = connection.execute(
                """
                SELECT id, record_count, matched_count, unmatched_count, mismatch_count,
                       duplicate_count, created_at
                FROM reconciliation_imports
                WHERE id = ? AND merchant_id = ?
                """,
                (import_id, merchant_id),
            ).fetchone()
            if batch is None:
                raise NotFoundError("Importação de conciliação não encontrada.")
            items = connection.execute(
                """
                SELECT reference, amount_minor, currency, status, payment_id, created_at
                FROM reconciliation_items
                WHERE import_id = ?
                ORDER BY id
                """,
                (import_id,),
            ).fetchall()
        return {**dict(batch), "items": [dict(item) for item in items]}
