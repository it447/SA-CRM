from _lib.auth import require_auth
from _lib.models import (
    archive_contact,
    create_contact,
    find_contact_by_email,
    get_contact,
    import_contacts as import_contacts_model,
    list_contacts as list_contacts_model,
    update_contact,
)
from _lib.utils import is_valid_email, normalize_email

MAX_IMPORT_ROWS = 1000


def list_contacts(self):
    if not require_auth(self):
        return
    self._send_json(200, {"contacts": list_contacts_model()})


def get(self):
    if not require_auth(self):
        return
    contact_id = self._query().get("id", [""])[0]
    contact = get_contact(contact_id)
    if not contact:
        self._send_json(404, {"error": "contact not found"})
        return
    self._send_json(200, {"contact": contact})


def create(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    email = normalize_email(body.get("email"))
    if not is_valid_email(email):
        self._send_json(400, {"error": "A valid email is required."})
        return
    if find_contact_by_email(email):
        self._send_json(409, {"error": "A contact with that email already exists."})
        return
    contact = create_contact(
        email=email,
        firstname=(body.get("firstname") or "").strip() or None,
        lastname=(body.get("lastname") or "").strip() or None,
        phone=(body.get("phone") or "").strip() or None,
        company_id=body.get("company_id"),
        source=body.get("source"),
        custom_properties=body.get("custom_properties"),
        user_id=self.user["user_id"],
    )
    self._send_json(201, {"contact": contact})


def update(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    contact_id = body.get("id")
    if not contact_id:
        self._send_json(400, {"error": "id is required"})
        return
    contact = update_contact(
        contact_id,
        firstname=body.get("firstname"),
        lastname=body.get("lastname"),
        phone=body.get("phone"),
        company_id=body.get("company_id"),
        custom_properties=body.get("custom_properties"),
        user_id=self.user["user_id"],
    )
    if not contact:
        self._send_json(404, {"error": "contact not found"})
        return
    self._send_json(200, {"contact": contact})


def archive(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    contact = archive_contact(body.get("id"), self.user["user_id"])
    if not contact:
        self._send_json(404, {"error": "contact not found"})
        return
    self._send_json(200, {"contact": contact})


def import_csv(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    rows = body.get("rows")
    if not isinstance(rows, list) or not rows:
        self._send_json(400, {"error": "rows must be a non-empty array"})
        return
    if len(rows) > MAX_IMPORT_ROWS:
        self._send_json(400, {"error": f"Import is limited to {MAX_IMPORT_ROWS} rows at a time - split your file and try again."})
        return
    result = import_contacts_model(rows, self.user["user_id"])
    self._send_json(200, result)
