from _lib.auth import require_auth
from _lib.models import (
    archive_company,
    create_company,
    get_company,
    list_companies as list_companies_model,
    update_company,
)


def list_companies(self):
    if not require_auth(self):
        return
    self._send_json(200, {"companies": list_companies_model()})


def get(self):
    if not require_auth(self):
        return
    company_id = self._query().get("id", [""])[0]
    company = get_company(company_id)
    if not company:
        self._send_json(404, {"error": "company not found"})
        return
    self._send_json(200, {"company": company})


def create(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    name = (body.get("name") or "").strip()
    if not name:
        self._send_json(400, {"error": "name is required"})
        return
    company = create_company(name, (body.get("domain") or "").strip().lower() or None,
                               body.get("custom_properties"), self.user["user_id"])
    self._send_json(201, {"company": company})


def update(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    company_id = body.get("id")
    if not company_id:
        self._send_json(400, {"error": "id is required"})
        return
    company = update_company(
        company_id,
        name=body.get("name"),
        domain=(body.get("domain") or "").strip().lower() if "domain" in body else None,
        custom_properties=body.get("custom_properties"),
        user_id=self.user["user_id"],
    )
    if not company:
        self._send_json(404, {"error": "company not found"})
        return
    self._send_json(200, {"company": company})


def archive(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    company_id = body.get("id")
    company = archive_company(company_id, self.user["user_id"])
    if not company:
        self._send_json(404, {"error": "company not found"})
        return
    self._send_json(200, {"company": company})
