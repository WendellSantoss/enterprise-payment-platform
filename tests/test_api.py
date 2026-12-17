import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from payment_platform.api import make_handler
from payment_platform.store import PaymentStore


class PaymentApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        store = PaymentStore(Path(self.temp_dir.name) / "test.sqlite3")
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), make_handler(store, admin_token="admin-secret")
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"
        _, merchant = self.request(
            "POST",
            "/v1/merchants",
            {"name": "Loja de teste"},
            token="admin-secret",
        )
        self.api_key = merchant["api_key"]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp_dir.cleanup()

    def request(self, method, path, payload=None, key=None, token=None, use_auth=True):
        data = None if payload is None else json.dumps(payload).encode()
        headers = {}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if key is not None:
            headers["Idempotency-Key"] = key
        if use_auth:
            headers["Authorization"] = f"Bearer {token or getattr(self, 'api_key', '')}"
        request = Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            response = urlopen(request)
        except HTTPError as exc:
            response = exc
        return response.code, json.loads(response.read())

    def test_create_and_approve_payment_posts_balanced_ledger(self):
        status, checkout = self.request(
            "POST",
            "/v1/checkouts",
            {
                "amount_minor": 1250,
                "currency": "BRL",
                "description": "Pedido de teste",
            },
            "checkout-1",
        )
        self.assertEqual(status, 201)
        self.assertEqual(checkout["status"], "created")

        status, payment = self.request(
            "POST",
            f"/v1/checkouts/{checkout['id']}/payments",
            {"outcome": "approved"},
            "payment-1",
        )
        self.assertEqual(status, 201)
        self.assertEqual(payment["outcome"], "approved")
        status, payment_replay = self.request(
            "POST",
            f"/v1/checkouts/{checkout['id']}/payments",
            {"outcome": "approved"},
            "payment-1",
        )
        self.assertEqual(status, 201)
        self.assertEqual(payment, payment_replay)

        status, entries_response = self.request(
            "GET", f"/v1/ledger/{payment['ledger_transaction_id']}"
        )
        entries = entries_response["entries"]
        self.assertEqual(status, 200)
        self.assertEqual([entry["side"] for entry in entries], ["debit", "credit"])
        self.assertEqual(sum(e["amount_minor"] for e in entries if e["side"] == "debit"), 1250)
        self.assertEqual(sum(e["amount_minor"] for e in entries if e["side"] == "credit"), 1250)

        status, dashboard = self.request("GET", "/v1/dashboard")
        self.assertEqual(status, 200)
        self.assertEqual(dashboard["by_status"]["paid"], 1)
        self.assertEqual(dashboard["approved_volume"], [{"currency": "BRL", "amount_minor": 1250}])

        status, checkout_list = self.request("GET", "/v1/checkouts?limit=10")
        self.assertEqual(status, 200)
        self.assertEqual(checkout_list["checkouts"][0]["payment_id"], payment["id"])

    def test_idempotent_replay_and_key_payload_conflict(self):
        payload = {
            "amount_minor": 2500,
            "currency": "BRL",
        }
        _, first = self.request("POST", "/v1/checkouts", payload, "same-key")
        _, replay = self.request("POST", "/v1/checkouts", payload, "same-key")
        self.assertEqual(first, replay)

        status, conflict = self.request(
            "POST",
            "/v1/checkouts",
            {**payload, "amount_minor": 2501},
            "same-key",
        )
        self.assertEqual(status, 409)
        self.assertIn("idempotência", conflict["error"])

    def test_declined_payment_does_not_post_ledger(self):
        _, checkout = self.request(
            "POST",
            "/v1/checkouts",
            {
                "amount_minor": 500,
                "currency": "BRL",
            },
            "checkout-declined",
        )
        _, payment = self.request(
            "POST",
            f"/v1/checkouts/{checkout['id']}/payments",
            {"outcome": "declined"},
            "payment-declined",
        )
        self.assertIsNone(payment["ledger_transaction_id"])
        status, entries_response = self.request(
            "GET", f"/v1/ledger/{payment['id']}"
        )
        self.assertEqual(status, 200)
        self.assertEqual(entries_response["entries"], [])

    def test_partial_refund_posts_balanced_ledger_and_enforces_remaining_balance(self):
        _, checkout = self.request(
            "POST",
            "/v1/checkouts",
            {"amount_minor": 1000, "currency": "BRL"},
            "refund-checkout",
        )
        _, payment = self.request(
            "POST",
            f"/v1/checkouts/{checkout['id']}/payments",
            {"outcome": "approved"},
            "refund-payment",
        )

        status, refund = self.request(
            "POST",
            f"/v1/payments/{payment['id']}/refunds",
            {"amount_minor": 400},
            "refund-1",
        )
        self.assertEqual(status, 201)
        self.assertEqual(refund["status"], "succeeded")
        status, ledger = self.request(
            "GET", f"/v1/ledger/{refund['ledger_transaction_id']}"
        )
        self.assertEqual(status, 200)
        self.assertEqual([entry["side"] for entry in ledger["entries"]], ["debit", "credit"])
        self.assertEqual([entry["amount_minor"] for entry in ledger["entries"]], [400, 400])

        status, replay = self.request(
            "POST",
            f"/v1/payments/{payment['id']}/refunds",
            {"amount_minor": 400},
            "refund-1",
        )
        self.assertEqual(status, 201)
        self.assertEqual(replay, refund)

        status, conflict = self.request(
            "POST",
            f"/v1/payments/{payment['id']}/refunds",
            {"amount_minor": 601},
            "refund-too-large",
        )
        self.assertEqual(status, 409)
        self.assertIn("saldo reembolsável", conflict["error"])

        status, dashboard = self.request("GET", "/v1/dashboard")
        self.assertEqual(status, 200)
        self.assertEqual(dashboard["refund_count"], 1)
        self.assertEqual(dashboard["refunded_volume"], [{"currency": "BRL", "amount_minor": 400}])

    def test_payout_debits_available_balance_and_records_ledger_transaction(self):
        _, checkout = self.request(
            "POST",
            "/v1/checkouts",
            {"amount_minor": 5000, "currency": "BRL"},
            "payout-checkout",
        )
        _, payment = self.request(
            "POST",
            f"/v1/checkouts/{checkout['id']}/payments",
            {"outcome": "approved"},
            "payout-payment",
        )
        self.request(
            "POST",
            f"/v1/payments/{payment['id']}/refunds",
            {"amount_minor": 500},
            "payout-refund",
        )

        status, balances = self.request("GET", "/v1/balances")
        self.assertEqual(status, 200)
        self.assertEqual(
            balances["balances"], [{"currency": "BRL", "available_minor": 4500}]
        )

        status, payout = self.request(
            "POST",
            "/v1/payouts",
            {"amount_minor": 2000, "currency": "BRL"},
            "payout-1",
        )
        self.assertEqual(status, 201)
        self.assertEqual(payout["status"], "simulated")

        status, replay = self.request(
            "POST",
            "/v1/payouts",
            {"amount_minor": 2000, "currency": "BRL"},
            "payout-1",
        )
        self.assertEqual(status, 201)
        self.assertEqual(replay, payout)

        status, ledger = self.request(
            "GET", f"/v1/ledger/{payout['ledger_transaction_id']}"
        )
        self.assertEqual(status, 200)
        self.assertEqual([entry["side"] for entry in ledger["entries"]], ["debit", "credit"])
        self.assertEqual([entry["amount_minor"] for entry in ledger["entries"]], [2000, 2000])

        _, balances_after = self.request("GET", "/v1/balances")
        self.assertEqual(
            balances_after["balances"], [{"currency": "BRL", "available_minor": 2500}]
        )
        _, payout_list = self.request("GET", "/v1/payouts?limit=10")
        self.assertEqual(payout_list["payouts"][0]["id"], payout["id"])
        _, dashboard = self.request("GET", "/v1/dashboard")
        self.assertEqual(dashboard["payout_count"], 1)

        status, conflict = self.request(
            "POST",
            "/v1/payouts",
            {"amount_minor": 2501, "currency": "BRL"},
            "payout-too-large",
        )
        self.assertEqual(status, 409)
        self.assertIn("Saldo disponível insuficiente", conflict["error"])

        _, second_merchant = self.request(
            "POST",
            "/v1/merchants",
            {"name": "Loja sem saldo"},
            token="admin-secret",
        )
        status, _ = self.request(
            "POST",
            "/v1/payouts",
            {"amount_minor": 1, "currency": "BRL"},
            "other-merchant-payout",
            token=second_merchant["api_key"],
        )
        self.assertEqual(status, 409)

    def test_webhook_outbox_is_persistent_and_acknowledgement_is_scoped(self):
        _, checkout = self.request(
            "POST",
            "/v1/checkouts",
            {"amount_minor": 700, "currency": "BRL"},
            "event-checkout",
        )
        _, payment = self.request(
            "POST",
            f"/v1/checkouts/{checkout['id']}/payments",
            {"outcome": "approved"},
            "event-payment",
        )

        status, response = self.request("GET", "/v1/webhooks/events")
        self.assertEqual(status, 200)
        event = response["events"][0]
        self.assertEqual(event["event_type"], "payment.approved")
        self.assertEqual(event["payload"]["data"]["payment_id"], payment["id"])

        _, second_merchant = self.request(
            "POST",
            "/v1/merchants",
            {"name": "Loja isolada"},
            token="admin-secret",
        )
        status, _ = self.request(
            "POST",
            f"/v1/webhooks/events/{event['id']}/ack",
            {},
            token=second_merchant["api_key"],
        )
        self.assertEqual(status, 404)

        status, ack = self.request(
            "POST", f"/v1/webhooks/events/{event['id']}/ack", {}
        )
        self.assertEqual(status, 200)
        self.assertEqual(ack["status"], "acknowledged")
        _, pending = self.request("GET", "/v1/webhooks/events")
        self.assertEqual(pending["events"], [])

    def test_reconciliation_matches_mismatches_and_duplicates_statement_lines(self):
        provider_references = []
        for index, amount in enumerate((300, 450), start=1):
            _, checkout = self.request(
                "POST",
                "/v1/checkouts",
                {"amount_minor": amount, "currency": "BRL"},
                f"recon-checkout-{index}",
            )
            _, payment = self.request(
                "POST",
                f"/v1/checkouts/{checkout['id']}/payments",
                {"outcome": "approved"},
                f"recon-payment-{index}",
            )
            provider_references.append(payment["provider_reference"])

        records = [
            {
                "reference": provider_references[0],
                "amount_minor": 300,
                "currency": "BRL",
            },
            {
                "reference": provider_references[1],
                "amount_minor": 451,
                "currency": "BRL",
            },
            {"reference": "unknown-reference", "amount_minor": 100, "currency": "BRL"},
            {"reference": "unknown-reference", "amount_minor": 100, "currency": "BRL"},
        ]
        status, imported = self.request(
            "POST",
            "/v1/reconciliation/import",
            {"records": records},
            "reconciliation-1",
        )
        self.assertEqual(status, 201)
        self.assertEqual(imported["matched"], 1)
        self.assertEqual(imported["mismatch"], 1)
        self.assertEqual(imported["unmatched"], 1)
        self.assertEqual(imported["duplicate"], 1)

        status, replay = self.request(
            "POST",
            "/v1/reconciliation/import",
            {"records": records},
            "reconciliation-1",
        )
        self.assertEqual(status, 201)
        self.assertEqual(replay, imported)

        status, details = self.request(
            "GET", f"/v1/reconciliation/imports/{imported['id']}"
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            [item["status"] for item in details["items"]],
            ["matched", "mismatch", "unmatched", "duplicate"],
        )

    def test_validation_requires_idempotency_key_and_minor_units(self):
        status, body = self.request(
            "POST",
            "/v1/checkouts",
            {
                "amount_minor": 1.5,
                "currency": "BRL",
            },
        )
        self.assertEqual(status, 400)
        self.assertIn("Idempotency-Key", body["error"])

        status, body = self.request(
            "POST",
            "/v1/checkouts",
            {
                "amount_minor": 1.5,
                "currency": "BRL",
            },
            "invalid-amount",
        )
        self.assertEqual(status, 400)
        self.assertIn("inteiro positivo", body["error"])

    def test_api_key_is_required_and_checkout_data_is_merchant_scoped(self):
        status, body = self.request(
            "POST",
            "/v1/checkouts",
            {"amount_minor": 100, "currency": "BRL"},
            "no-auth",
            use_auth=False,
        )
        self.assertEqual(status, 401)
        self.assertIn("Bearer", body["error"])

        _, checkout = self.request(
            "POST",
            "/v1/checkouts",
            {"amount_minor": 100, "currency": "BRL"},
            "merchant-one",
        )
        _, second_merchant = self.request(
            "POST",
            "/v1/merchants",
            {"name": "Outra loja"},
            token="admin-secret",
        )
        status, body = self.request(
            "GET",
            f"/v1/checkouts/{checkout['id']}",
            token=second_merchant["api_key"],
        )
        self.assertEqual(status, 404)
        self.assertIn("não encontrado", body["error"])

    def test_admin_credential_is_required_to_create_merchants(self):
        status, body = self.request(
            "POST",
            "/v1/merchants",
            {"name": "Sem autorização"},
            use_auth=False,
        )
        self.assertEqual(status, 401)
        self.assertIn("Bearer", body["error"])

    def test_dashboard_frontend_is_served_with_security_headers(self):
        response = urlopen(self.base_url + "/dashboard")
        self.assertEqual(response.status, 200)
        self.assertIn("text/html", response.headers["Content-Type"])
        self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])
        self.assertIn("Acesse seu painel", response.read().decode())

        script = urlopen(self.base_url + "/assets/app.js")
        self.assertEqual(script.status, 200)
        self.assertIn("javascript", script.headers["Content-Type"])


if __name__ == "__main__":
    unittest.main()
