from _lib.auth import require_admin
from _lib.migrations import run_pending, status as migrations_status


def status(self):
    if not require_admin(self):
        return
    self._send_json(200, {"migrations": migrations_status()})


def run(self):
    if not require_admin(self):
        return
    self._send_json(200, {"results": run_pending()})
