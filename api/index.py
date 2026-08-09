"""Single Vercel Python entrypoint for the whole API.

Same reasoning as the Cold Email Sequencer's api/index.py: Vercel's Python
runtime only recognizes one entrypoint per project, so every route is
dispatched from here based on the real request path (reconstructed from the
`path` query param vercel.json's rewrite appends - see that file).
"""
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _lib.http import BaseHandler
from _views import (
    activities,
    admin,
    auth,
    companies,
    contacts,
    dashboard,
    deals,
    lists,
    pipelines,
    properties,
    reports,
    users,
)

ROUTES = {
    ("GET", "/api/admin/migrations"): admin.status,
    ("POST", "/api/admin/migrations/run"): admin.run,

    ("GET", "/api/auth/status"): auth.status,
    ("POST", "/api/auth/login"): auth.login,
    ("POST", "/api/auth/logout"): auth.logout,
    ("GET", "/api/auth/invite_info"): auth.invite_info,
    ("POST", "/api/auth/accept_invite"): auth.accept_invite,

    ("GET", "/api/users/list"): users.list_users,
    ("POST", "/api/users/invite"): users.invite_user,
    ("POST", "/api/users/set_active"): users.set_active,
    ("POST", "/api/users/set_role"): users.set_role,

    ("GET", "/api/companies/list"): companies.list_companies,
    ("GET", "/api/companies/get"): companies.get,
    ("POST", "/api/companies/create"): companies.create,
    ("POST", "/api/companies/update"): companies.update,
    ("POST", "/api/companies/archive"): companies.archive,

    ("GET", "/api/contacts/list"): contacts.list_contacts,
    ("GET", "/api/contacts/get"): contacts.get,
    ("POST", "/api/contacts/create"): contacts.create,
    ("POST", "/api/contacts/update"): contacts.update,
    ("POST", "/api/contacts/archive"): contacts.archive,
    ("POST", "/api/contacts/import"): contacts.import_csv,

    ("GET", "/api/deals/list"): deals.list_deals,
    ("GET", "/api/deals/get"): deals.get,
    ("POST", "/api/deals/create"): deals.create,
    ("POST", "/api/deals/update"): deals.update,
    ("POST", "/api/deals/move_stage"): deals.move_stage,
    ("POST", "/api/deals/archive"): deals.archive,

    ("GET", "/api/pipelines/list"): pipelines.list_pipelines,
    ("POST", "/api/pipelines/create"): pipelines.create_pipeline,
    ("POST", "/api/pipeline_stages/create"): pipelines.create_stage,
    ("POST", "/api/pipeline_stages/update"): pipelines.update_stage,
    ("POST", "/api/pipeline_stages/archive"): pipelines.archive_stage,

    ("GET", "/api/properties/list"): properties.list_properties,
    ("POST", "/api/properties/create"): properties.create,

    ("GET", "/api/activities/list"): activities.list_activities,
    ("POST", "/api/activities/create"): activities.create,
    ("POST", "/api/activities/complete"): activities.complete,

    ("GET", "/api/dashboard/stats"): dashboard.stats,

    ("GET", "/api/lists/list"): lists.list_lists,
    ("GET", "/api/lists/get"): lists.get,
    ("GET", "/api/lists/members"): lists.members,
    ("POST", "/api/lists/create"): lists.create,
    ("POST", "/api/lists/update"): lists.update,
    ("POST", "/api/lists/archive"): lists.archive,
    ("POST", "/api/lists/add_members"): lists.add_members,
    ("POST", "/api/lists/remove_member"): lists.remove_member,

    ("GET", "/api/reports/pipeline_by_stage"): reports.pipeline_by_stage,
    ("GET", "/api/reports/deals_over_time"): reports.deals_over_time,
    ("GET", "/api/reports/new_contacts_over_time"): reports.new_contacts_over_time,
}


class handler(BaseHandler):
    def _dispatch(self, method):
        parsed = urlparse(self.path)
        wildcard = parse_qs(parsed.query).get("path", [None])[0]
        if wildcard is not None:
            path = f"/api/{wildcard}".rstrip("/") or "/"
        else:
            path = parsed.path.rstrip("/") or "/"

        view = ROUTES.get((method, path))
        if view is None:
            self._send_json(404, {"error": "not found", "method": method, "path": path})
            return
        view(self)

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")
