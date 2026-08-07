from _lib.auth import require_auth
from _lib.models import create_property_definition, get_property_definition, list_property_definitions

VALID_OBJECT_TYPES = ("contact", "company", "deal")
VALID_FIELD_TYPES = ("text", "number", "date", "dropdown", "boolean")


def list_properties(self):
    if not require_auth(self):
        return
    object_type = self._query().get("object_type", [None])[0]
    self._send_json(200, {"properties": list_property_definitions(object_type)})


def create(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    object_type = body.get("object_type")
    field_key = (body.get("field_key") or "").strip()
    field_label = (body.get("field_label") or "").strip()
    field_type = body.get("field_type")

    if object_type not in VALID_OBJECT_TYPES:
        self._send_json(400, {"error": f"object_type must be one of {VALID_OBJECT_TYPES}"})
        return
    if field_type not in VALID_FIELD_TYPES:
        self._send_json(400, {"error": f"field_type must be one of {VALID_FIELD_TYPES}"})
        return
    if not field_key or not field_label:
        self._send_json(400, {"error": "field_key and field_label are required"})
        return
    if field_type == "dropdown" and not body.get("dropdown_options"):
        self._send_json(400, {"error": "dropdown_options is required for field_type=dropdown"})
        return
    if get_property_definition(object_type, field_key):
        self._send_json(409, {"error": "A property with that name already exists for this object type."})
        return

    prop = create_property_definition(
        object_type, field_key, field_label, field_type, body.get("dropdown_options")
    )
    self._send_json(201, {"property": prop})
