from _lib.auth import require_auth
from _lib.models import (
    add_list_members,
    archive_list as archive_list_model,
    compute_dynamic_list_members,
    create_list as create_list_model,
    get_list,
    list_lists as list_lists_model,
    list_static_members,
    remove_list_member,
    update_list as update_list_model,
)

VALID_OBJECT_TYPES = ("contact", "company")
VALID_KINDS = ("static", "dynamic")


def list_lists(self):
    if not require_auth(self):
        return
    self._send_json(200, {"lists": list_lists_model()})


def get(self):
    if not require_auth(self):
        return
    list_id = self._query().get("id", [""])[0]
    lst = get_list(list_id)
    if not lst:
        self._send_json(404, {"error": "list not found"})
        return
    self._send_json(200, {"list": lst})


def members(self):
    if not require_auth(self):
        return
    list_id = self._query().get("id", [""])[0]
    lst = get_list(list_id)
    if not lst:
        self._send_json(404, {"error": "list not found"})
        return
    definition = lst["definition"] or {}
    if definition.get("kind") == "dynamic":
        rows = compute_dynamic_list_members(lst)
    else:
        rows = list_static_members(list_id, lst["object_type"])
    self._send_json(200, {"members": rows})


def create(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    name = (body.get("name") or "").strip()
    object_type = body.get("object_type")
    definition = body.get("definition") or {"kind": "static"}

    if not name:
        self._send_json(400, {"error": "name is required"})
        return
    if object_type not in VALID_OBJECT_TYPES:
        self._send_json(400, {"error": f"object_type must be one of {VALID_OBJECT_TYPES}"})
        return
    if definition.get("kind") not in VALID_KINDS:
        self._send_json(400, {"error": f"definition.kind must be one of {VALID_KINDS}"})
        return

    lst = create_list_model(name, object_type, definition, self.user["user_id"])
    self._send_json(201, {"list": lst})


def update(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    list_id = body.get("id")
    if not list_id:
        self._send_json(400, {"error": "id is required"})
        return
    definition = body.get("definition")
    if definition is not None and definition.get("kind") not in VALID_KINDS:
        self._send_json(400, {"error": f"definition.kind must be one of {VALID_KINDS}"})
        return
    lst = update_list_model(list_id, name=body.get("name"), definition=definition)
    if not lst:
        self._send_json(404, {"error": "list not found"})
        return
    self._send_json(200, {"list": lst})


def archive(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    lst = archive_list_model(body.get("id"))
    if not lst:
        self._send_json(404, {"error": "list not found"})
        return
    self._send_json(200, {"list": lst})


def add_members(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    list_id = body.get("id")
    object_ids = body.get("object_ids") or []
    lst = get_list(list_id)
    if not lst:
        self._send_json(404, {"error": "list not found"})
        return
    if (lst["definition"] or {}).get("kind") == "dynamic":
        self._send_json(400, {"error": "Members can't be added by hand to a dynamic list - edit its filters instead."})
        return
    add_list_members(list_id, object_ids)
    self._send_json(200, {"ok": True})


def remove_member(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    list_id = body.get("id")
    object_id = body.get("object_id")
    if not list_id or not object_id:
        self._send_json(400, {"error": "id and object_id are required"})
        return
    remove_list_member(list_id, object_id)
    self._send_json(200, {"ok": True})
