import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from .store import PaymentError, PaymentStore, ValidationError


MAX_BODY_BYTES = 16_384


def make_handler(store):
    class PaymentHandler(BaseHTTPRequestHandler):
        server_version = "PaymentPlatformMVP/0.1"

        def _send_json(self, status, payload):
            body = json.dumps(payload, separators=(",", ":")).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self):
            content_type = self.headers.get("Content-Type", "")
            if content_type.split(";", 1)[0].strip().lower() != "application/json":
                raise ValidationError("Content-Type deve ser application/json.")
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError as exc:
                raise ValidationError("Content-Length inválido.") from exc
            if length < 0 or length > MAX_BODY_BYTES:
                raise ValidationError("Corpo da requisição inválido ou muito grande.")
            try:
                value = json.loads(self.rfile.read(length))
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                raise ValidationError("Corpo JSON inválido.") from exc
            if not isinstance(value, dict):
                raise ValidationError("O corpo da requisição deve ser um objeto JSON.")
            return value

        def do_GET(self):
            path = urlparse(self.path).path.rstrip("/") or "/"
            try:
                if path == "/health":
                    return self._send_json(200, {"status": "ok"})
                parts = path.split("/")
                if len(parts) == 4 and parts[1:3] == ["v1", "checkouts"]:
                    return self._send_json(200, store.get_checkout(parts[3]))
                if len(parts) == 4 and parts[1:3] == ["v1", "ledger"]:
                    return self._send_json(
                        200, {"entries": store.get_ledger_entries(parts[3])}
                    )
                return self._send_json(404, {"error": "Rota não encontrada."})
            except PaymentError as exc:
                return self._send_json(exc.status_code, {"error": str(exc)})

        def do_POST(self):
            path = urlparse(self.path).path.rstrip("/")
            try:
                payload = self._read_json()
                idempotency_key = self.headers.get("Idempotency-Key")
                if path == "/v1/checkouts":
                    result = store.create_checkout(payload, idempotency_key)
                    return self._send_json(201, result)

                parts = path.split("/")
                if (
                    len(parts) == 5
                    and parts[1:3] == ["v1", "checkouts"]
                    and parts[4] == "payments"
                ):
                    result = store.process_payment(parts[3], payload, idempotency_key)
                    return self._send_json(201, result)
                return self._send_json(404, {"error": "Rota não encontrada."})
            except PaymentError as exc:
                return self._send_json(exc.status_code, {"error": str(exc)})

        def log_message(self, format_string, *args):
            pass

    return PaymentHandler


def serve(host=None, port=None, database_path=None):
    host = host or os.getenv("PAYMENT_API_HOST", "127.0.0.1")
    port = int(port if port is not None else os.getenv("PAYMENT_API_PORT", "8080"))
    database_path = database_path or os.getenv("PAYMENT_DATABASE", "payments.sqlite3")
    server = ThreadingHTTPServer((host, port), make_handler(PaymentStore(database_path)))
    print(f"Payment API disponível em http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    serve()
