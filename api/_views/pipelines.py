from _lib.auth import require_auth
from _lib.models import list_pipelines_with_stages


def list_pipelines(self):
    if not require_auth(self):
        return
    self._send_json(200, {"pipelines": list_pipelines_with_stages()})
