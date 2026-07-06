"""A tiny self-contained "mini-ERP" for the bot to drive.

Shipping the target app is deliberate: it makes the whole RPA workflow
deterministic and runnable in CI with no external site, no login secrets, and
nothing that can rate-limit or change its markup underneath the tests. Built on
the standard library only — no web framework.

Login is ``admin`` / ``secret``. ``/records`` renders a searchable table whose
data is seeded with a couple of deliberate discrepancies against
``data/expected.csv`` so the reconciliation step has something real to find.
"""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

USERNAME, PASSWORD = "admin", "secret"

# Seeded records. Note: INV-1003 amount differs from expected.csv, and INV-1005
# is absent from expected.csv — both are caught by reconciliation.
RECORDS = [
    {"id": "INV-1001", "item": "Steel bar 12mm", "qty": "10", "amount": "485.00"},
    {"id": "INV-1002", "item": "Cloud credits", "qty": "2", "amount": "240.00"},
    {"id": "INV-1003", "item": "Freight pallet", "qty": "3", "amount": "999.00"},
    {"id": "INV-1004", "item": "A4 paper box", "qty": "5", "amount": "31.25"},
    {"id": "INV-1005", "item": "Welding kit", "qty": "1", "amount": "33.10"},
]

_LOGIN_HTML = """<!doctype html><html><body>
<h1>Mini-ERP login</h1>
<form method="post" action="/login">
  <input name="username" id="username" placeholder="username">
  <input name="password" id="password" type="password" placeholder="password">
  <button type="submit" id="login">Sign in</button>
</form>
{error}
</body></html>"""


def _records_html(query: str = "") -> str:
    rows = [r for r in RECORDS if query.lower() in r["item"].lower()] if query else RECORDS
    trs = "".join(
        f'<tr class="record" data-id="{r["id"]}">'
        f'<td class="id">{r["id"]}</td><td class="item">{r["item"]}</td>'
        f'<td class="qty">{r["qty"]}</td><td class="amount">{r["amount"]}</td></tr>'
        for r in rows
    )
    return (
        "<!doctype html><html><body><h1>Records</h1>"
        '<form method="get" action="/records">'
        '<input name="q" id="search" placeholder="filter items">'
        '<button id="go" type="submit">Search</button></form>'
        '<table id="records"><thead><tr><th>ID</th><th>Item</th><th>Qty</th>'
        f"<th>Amount</th></tr></thead><tbody>{trs}</tbody></table></body></html>"
    )


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # silence stdlib request logging
        pass

    def _send(self, body: str, status: int = 200, headers: dict | None = None):
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body.encode("utf-8"))

    def _authed(self) -> bool:
        return "session=ok" in self.headers.get("Cookie", "")

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/login"):
            self._send(_LOGIN_HTML.format(error=""))
        elif parsed.path == "/records":
            if not self._authed():
                self._send("<h1>Forbidden</h1>", status=403)
                return
            query = parse_qs(parsed.query).get("q", [""])[0]
            self._send(_records_html(query))
        else:
            self._send("<h1>Not found</h1>", status=404)

    def do_POST(self):
        if urlparse(self.path).path != "/login":
            self._send("<h1>Not found</h1>", status=404)
            return
        length = int(self.headers.get("Content-Length", 0))
        form = parse_qs(self.rfile.read(length).decode("utf-8"))
        user = form.get("username", [""])[0]
        pw = form.get("password", [""])[0]
        if user == USERNAME and pw == PASSWORD:
            self._send(
                _records_html(),
                headers={"Set-Cookie": "session=ok; Path=/"},
            )
        else:
            self._send(
                _LOGIN_HTML.format(error="<p id='error'>Invalid credentials</p>"), status=401
            )


class TargetApp:
    """Start/stop the mini-ERP on a background thread."""

    def __init__(self, host: str = "127.0.0.1", port: int = 0):
        self._server = ThreadingHTTPServer((host, port), _Handler)
        self.port = self._server.server_address[1]
        self.base_url = f"http://{host}:{self.port}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self) -> TargetApp:
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._server.shutdown()
        self._server.server_close()
