from _lib.auth import require_auth
from _lib.models import complete_task, create_activity, list_activities as list_activities_model

VALID_OBJECT_TYPES = ("contact", "company", "deal")
VALID_ACTIVITY_TYPES = ("note", "task", "call", "email")


def list_activities(self):
    if not require_auth(self):
        return
    q = self._query()
    object_type = q.get("object_type", [""])[0]
    object_id = q.get("object_id", [""])[0]
    if object_type not in VALID_OBJECT_TYPES or not object_id:
        self._send_json(400, {"error": "object_type and object_id are required"})
        return
    self._send_json(200, {"activities": list_activities_model(object_type, object_id)})


def create(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    object_type = body.get("object_type")
    object_id = body.get("object_id")
    activity_type = body.get("activity_type")
    body_text = (body.get("body") or "").strip()

    if object_type not in VALID_OBJECT_TYPES or not object_id:
        self._send_json(400, {"error": "object_type and object_id are required"})
        return
    if activity_type not in VALID_ACTIVITY_TYPES:
        self._send_json(400, {"error": f"activity_type must be one of {VALID_ACTIVITY_TYPES}"})
        return
    if activity_type == "email":
        # Manual logging of an email-type activity isn't supported yet - real
        # email activities are created automatically from email_log starting
        # Phase 3 (sequences / one-off sends). Calls are the only "log this
        # manually" placeholder for Phase 1, per the build spec.
        self._send_json(400, {"error": "Email activities are created automatically, not logged manually."})
        return
    if not body_text and activity_type != "task":
        self._send_json(400, {"error": "body is required"})
        return

    activity = create_activity(object_type, object_id, activity_type, body_text or None,
                                 body.get("due_at"), self.user["user_id"])
    self._send_json(201, {"activity": activity})


def complete(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    activity = complete_task(body.get("id"), self.user["user_id"])
    if not activity:
        self._send_json(404, {"error": "task not found"})
        return
    self._send_json(200, {"activity": activity})
