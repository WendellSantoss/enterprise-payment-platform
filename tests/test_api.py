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
