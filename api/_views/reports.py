from datetime import date, timedelta

from _lib.auth import require_auth
from _lib.models import (
    report_deals_over_time,
    report_new_contacts_over_time,
    report_pipeline_by_stage,
)

DEFAULT_RANGE_DAYS = 180


def _date_range(query):
    """start/end query params (YYYY-MM-DD), defaulting to the last 6 months
    so the Reports page has something to show on first load."""
    today = date.today()
    start = query.get("start", [None])[0] or str(today - timedelta(days=DEFAULT_RANGE_DAYS))
    end = query.get("end", [None])[0] or str(today)
    return start, end


def pipeline_by_stage(self):
    if not require_auth(self):
        return
    pipeline_id = self._query().get("pipeline_id", [None])[0] or None
    self._send_json(200, {"stages": report_pipeline_by_stage(pipeline_id)})


def deals_over_time(self):
    if not require_auth(self):
        return
    q = self._query()
    start, end = _date_range(q)
    pipeline_id = q.get("pipeline_id", [None])[0] or None
    self._send_json(200, {"start": start, "end": end, "rows": report_deals_over_time(start, end, pipeline_id)})


def new_contacts_over_time(self):
    if not require_auth(self):
        return
    start, end = _date_range(self._query())
    self._send_json(200, {"start": start, "end": end, "rows": report_new_contacts_over_time(start, end)})
