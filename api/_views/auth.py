import os

from _lib.auth import (
    build_session_cookie,
    clear_session_cookie,
    create_session,
    current_user,
    destroy_session,
    get_user_by_email,
    hash_password,
    require_auth,
    touch_last_login,
    verify_password,
)
from _lib.migrations import run_pending
from _lib.models import (
    accept_invite as accept_invite_model,
    count_users,
    create_bootstrap_admin,
    get_user_by_invite_token,
)


def _count_users_self_healing():
    """count_users() against a brand-new database (no migrations run at all
    yet - not even the `users` table exists) throws, not just returns 0.
    Rather than requiring a first manual SQL step before anyone can even
    reach the "Run pending migrations" button in Settings > Admin (which
    itself needs a logged-in admin to exist), the very first login attempt
    self-heals: on failure, run whatever migrations are pending once and
    retry. Every migrations/*.sql file is idempotent, so this is safe to
    attempt on every login - it's a no-op once the schema already exists."""
    try:
        return count_users()
    except Exception:
        run_pending()
        return count_users()


def _maybe_bootstrap_admin(email, password):
    """First-run only: if nobody exists yet, and the submitted credentials
    match BOOTSTRAP_ADMIN_EMAIL/BOOTSTRAP_ADMIN_PASSWORD, create that admin
    so there's a way to log in at all. Requires the typed password to match
    too, so this isn't a standing backdoor once real accounts exist - the
    `count_users() == 0` guard means it can only ever fire once."""
    if _count_users_self_healing() > 0:
        return
    boot_email = os.environ.get("BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
    boot_password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", "")
    if boot_email and boot_password and email.strip().lower() == boot_email and password == boot_password:
        create_bootstrap_admin(boot_email, hash_password(password))


def login(self):
    body = self._read_json_body()
    email = (body.get("email") or "").strip()
    password = body.get("password") or ""
    if not email or not password:
        self._send_json(400, {"error": "email and password are required"})
        return

    _maybe_bootstrap_admin(email, password)
    user = get_user_by_email(email)
    if not user or not user["is_active"] or not verify_password(password, user["password_hash"]):
        self._send_json(401, {"error": "Incorrect email or password."})
        return

    token = create_session(user)
    touch_last_login(user["id"])
    self._send_json(
        200,
        {"user": {"id": user["id"], "email": user["email"], "name": user["name"], "role": user["role"]}},
        set_cookies=[build_session_cookie(token)],
    )


def logout(self):
    session = current_user(self)
    if session:
        destroy_session(getattr(self, "_session_token", None))
    self._send_json(200, {"ok": True}, set_cookies=[clear_session_cookie()])


def status(self):
    if not require_auth(self):
        return
    self._send_json(200, {"user": self.user})


def invite_info(self):
    """Looks up a pending invite by token, for the accept-invite page to
    show who's signing up before they set a password. No auth required -
    the token itself is the credential, same as any email-based invite link."""
    token = self._query().get("token", [""])[0]
    user = get_user_by_invite_token(token)
    if not user:
        self._send_json(404, {"error": "This invite link is invalid or has expired."})
        return
    self._send_json(200, {"email": user["email"], "name": user["name"]})


def accept_invite(self):
    body = self._read_json_body()
    token = body.get("token") or ""
    password = body.get("password") or ""
    if not token or len(password) < 8:
        self._send_json(400, {"error": "A password of at least 8 characters is required."})
        return

    user = accept_invite_model(token, hash_password(password))
    if not user:
        self._send_json(400, {"error": "This invite link is invalid or has expired."})
        return

    session_token = create_session(user)
    touch_last_login(user["id"])
    self._send_json(
        200,
        {"user": {"id": user["id"], "email": user["email"], "name": user["name"], "role": user["role"]}},
        set_cookies=[build_session_cookie(session_token)],
    )
