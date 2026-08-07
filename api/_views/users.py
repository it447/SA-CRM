import os
from datetime import timedelta

from _lib.auth import get_user_by_email, require_admin, require_auth
from _lib.email_sender import send_invite_email
from _lib.models import (
    create_invited_user,
    list_users as list_users_model,
    set_user_active,
    set_user_role,
)
from _lib.utils import gen_token, is_valid_email, normalize_email, now_utc

VALID_ROLES = ("admin", "member")
INVITE_TTL_DAYS = 7


def list_users(self):
    # Any authenticated user, not just admins: the deal-owner picker on the
    # Deals page needs the team roster too. The mutating actions below
    # (invite/set_active/set_role) stay admin-only.
    if not require_auth(self):
        return
    self._send_json(200, {"users": list_users_model()})


def invite_user(self):
    if not require_admin(self):
        return
    body = self._read_json_body()
    email = normalize_email(body.get("email"))
    name = (body.get("name") or "").strip()
    role = body.get("role") or "member"

    if not is_valid_email(email) or not name:
        self._send_json(400, {"error": "A valid email and name are required."})
        return
    if role not in VALID_ROLES:
        self._send_json(400, {"error": f"role must be one of {VALID_ROLES}"})
        return
    if get_user_by_email(email):
        self._send_json(409, {"error": "A user with that email already exists."})
        return

    token = gen_token()
    expires_at = now_utc() + timedelta(days=INVITE_TTL_DAYS)
    user = create_invited_user(email, name, role, self.user["user_id"], token, expires_at)

    base_url = os.environ.get("APP_BASE_URL", "").rstrip("/")
    invite_link = f"{base_url}/accept-invite.html?token={token}"
    emailed = send_invite_email(name, email, invite_link)

    self._send_json(201, {"user": user, "invite_link": invite_link, "emailed": emailed})


def set_active(self):
    if not require_admin(self):
        return
    body = self._read_json_body()
    user_id = body.get("user_id")
    is_active = bool(body.get("is_active"))
    if not user_id:
        self._send_json(400, {"error": "user_id is required"})
        return
    if user_id == self.user["user_id"] and not is_active:
        self._send_json(400, {"error": "You can't deactivate your own account."})
        return
    updated = set_user_active(user_id, is_active)
    if not updated:
        self._send_json(404, {"error": "user not found"})
        return
    self._send_json(200, {"user": updated})


def set_role(self):
    if not require_admin(self):
        return
    body = self._read_json_body()
    user_id = body.get("user_id")
    role = body.get("role")
    if role not in VALID_ROLES:
        self._send_json(400, {"error": f"role must be one of {VALID_ROLES}"})
        return
    if user_id == self.user["user_id"] and role != "admin":
        self._send_json(400, {"error": "You can't remove your own admin access."})
        return
    updated = set_user_role(user_id, role)
    if not updated:
        self._send_json(404, {"error": "user not found"})
        return
    self._send_json(200, {"user": updated})
