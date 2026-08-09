"""Real multi-user auth: bcrypt password hashes in Postgres, server-side
sessions in Redis, session id delivered as an HttpOnly cookie.

This is deliberately different from the other two internal tools' shared
APP_PASSWORD-header pattern - this CRM tracks per-user identity (created_by /
updated_by on every record), so it needs to know *who* is calling, not just
*whether* the caller knows a shared secret.
"""
import json
import os

import bcrypt

from .db import query
from .redis_client import get_redis
from .utils import gen_token, now_utc

SESSION_COOKIE_NAME = "sa_crm_session"


def _session_ttl():
    return int(os.environ.get("SESSION_TTL_SECONDS", "43200"))


def hash_password(password):
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password, password_hash):
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def _session_key(token):
    return f"session:{token}"


def create_session(user):
    token = gen_token()
    payload = {
        "user_id": user["id"],
        "email": user["email"],
        "name": user["name"],
        "role": user["role"],
    }
    get_redis().set(_session_key(token), json.dumps(payload), ex=_session_ttl())
    return token


def destroy_session(token):
    if token:
        get_redis().delete(_session_key(token))


def _load_session(token):
    if not token:
        return None
    raw = get_redis().get(_session_key(token))
    if not raw:
        return None
    return json.loads(raw)


def build_session_cookie(token, max_age=None):
    max_age = _session_ttl() if max_age is None else max_age
    return (
        f"{SESSION_COOKIE_NAME}={token}; HttpOnly; Secure; SameSite=Lax; "
        f"Path=/; Max-Age={max_age}"
    )


def clear_session_cookie():
    return f"{SESSION_COOKIE_NAME}=; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=0"


def current_user(handler):
    """Returns the session dict for the request's cookie, or None. Does NOT
    write a response - callers that need to enforce auth should use
    require_auth/require_admin instead."""
    token = handler._get_cookie(SESSION_COOKIE_NAME)
    session = _load_session(token)
    if session:
        handler._session_token = token
    return session


def require_auth(handler):
    """Returns True if authenticated (and sets handler.user + refreshes the
    session's idle TTL). If not, writes a 401 JSON response and returns False
    - callers should `return` immediately after a False result."""
    session = current_user(handler)
    if not session:
        handler._send_json(401, {"error": "unauthorized"})
        return False
    get_redis().expire(_session_key(handler._session_token), _session_ttl())
    handler.user = session
    return True


def require_admin(handler):
    """Like require_auth, but also requires role='admin'. Writes 403 (not
    401) if authenticated but not an admin, so the frontend can tell "log in
    again" apart from "you don't have access"."""
    if not require_auth(handler):
        return False
    if handler.user["role"] != "admin":
        handler._send_json(403, {"error": "forbidden"})
        return False
    return True


def get_user_by_email(email):
    return query("select * from users where lower(email) = lower(%s)", (email,), fetch="one")


def touch_last_login(user_id):
    query("update users set last_login_at = %s where id = %s", (now_utc(), user_id), fetch="none")
