"""Small helpers shared by the single Vercel Python entrypoint.

Vercel's Python runtime expects the entrypoint file to export a class named
`handler` that extends BaseHTTPRequestHandler. These helpers cut down the
boilerplate around JSON responses, request bodies, and cookies (sessions live
in an HttpOnly cookie - see _lib/auth.py - rather than the older shared-token
header pattern the other two internal tools use).
"""
import json
import uuid
from datetime import date, datetime
from decimal import Decimal
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse


def _json_default(obj):
    """Rows straight from psycopg2 carry datetime/date, Decimal, and UUID
    values that json.dumps doesn't know how to encode on its own."""
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, uuid.UUID):
        return str(obj)
    raise TypeError(f"Object of type {obj.__class__.__name__} is not JSON serializable")


class BaseHandler(BaseHTTPRequestHandler):
    def _read_json_body(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        if not raw:
            return {}
        try:
            return json.loads(raw.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}

    def _query(self):
        return parse_qs(urlparse(self.path).query)

    def _get_cookie(self, name):
        raw = self.headers.get("Cookie")
        if not raw:
            return None
        jar = SimpleCookie()
        try:
            jar.load(raw)
        except Exception:
            return None
        morsel = jar.get(name)
        return morsel.value if morsel else None

    def _write_headers(self, status, content_type, body_len, extra_headers, set_cookies):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(body_len))
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        for cookie_str in (set_cookies or []):
            self.send_header("Set-Cookie", cookie_str)
        self.end_headers()

    def _send_json(self, status, payload, extra_headers=None, set_cookies=None):
        body = json.dumps(payload, default=_json_default).encode("utf-8")
        self._write_headers(status, "application/json", len(body), extra_headers, set_cookies)
        self.wfile.write(body)

    def _send_html(self, status, html, extra_headers=None, set_cookies=None):
        body = html.encode("utf-8")
        self._write_headers(status, "text/html; charset=utf-8", len(body), extra_headers, set_cookies)
        self.wfile.write(body)

    def _redirect(self, location, extra_headers=None, set_cookies=None):
        self.send_response(302)
        self.send_header("Location", location)
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        for cookie_str in (set_cookies or []):
            self.send_header("Set-Cookie", cookie_str)
        self.end_headers()
