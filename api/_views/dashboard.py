from _lib.auth import require_auth
from _lib.db import query


def stats(self):
    if not require_auth(self):
        return
    contacts_count = query("select count(*) as n from contacts where archived = false", fetch="one")["n"]
    companies_count = query("select count(*) as n from companies where archived = false", fetch="one")["n"]
    open_deals = query(
        """select count(*) as n, coalesce(sum(amount), 0) as total
           from deals d join pipeline_stages ps on ps.id = d.stage_id
           where d.archived = false and ps.is_won = false and ps.is_lost = false""",
        fetch="one",
    )
    won_deals = query(
        """select count(*) as n, coalesce(sum(amount), 0) as total
           from deals d join pipeline_stages ps on ps.id = d.stage_id
           where d.archived = false and ps.is_won = true""",
        fetch="one",
    )
    self._send_json(
        200,
        {
            "contacts": contacts_count,
            "companies": companies_count,
            "open_deals": open_deals["n"],
            "open_deals_value": float(open_deals["total"]),
            "won_deals": won_deals["n"],
            "won_deals_value": float(won_deals["total"]),
        },
    )
