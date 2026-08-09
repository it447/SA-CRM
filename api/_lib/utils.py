import re
import secrets
from datetime import datetime, timezone

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def now_utc():
    return datetime.now(timezone.utc)


def gen_token(n_bytes=32):
    return secrets.token_urlsafe(n_bytes)


def is_valid_email(value):
    return bool(value) and bool(EMAIL_RE.match(value.strip()))


def normalize_email(value):
    return (value or "").strip().lower()


def extract_domain(email):
    email = normalize_email(email)
    if "@" not in email:
        return None
    return email.rsplit("@", 1)[1] or None
