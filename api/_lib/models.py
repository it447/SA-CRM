"""Postgres-backed data access for every Phase 1 object type.

Soft-delete only: nothing here ever issues a DELETE against a record with
real business history (contacts, companies, deals) - "archived" flips to
true instead, same pattern as the Sequencer's `archived: true` on sequences.
"""
import json

from .db import query
from .utils import extract_domain, is_valid_email, normalize_email, now_utc

# ---------------------------------------------------------------- internal

def _update_row(table, row_id, fields):
    """fields: dict of already-validated {column: value}. Always stamps
    updated_at when the table has one (every Phase 1 table below does)."""
    fields = dict(fields)
    fields["updated_at"] = now_utc()
    set_clauses = ", ".join(f"{k} = %s" for k in fields)
    values = list(fields.values()) + [row_id]
    return query(f"update {table} set {set_clauses} where id = %s returning *", values, fetch="one")


# -------------------------------------------------------------------- users

def count_users():
    return query("select count(*) as n from users", fetch="one")["n"]


def create_bootstrap_admin(email, password_hash):
    """Runs once, only when the users table is empty: creates a single admin
    account from BOOTSTRAP_ADMIN_EMAIL/BOOTSTRAP_ADMIN_PASSWORD so there's a
    way to log in and start inviting the rest of the team. See auth.login."""
    return query(
        "insert into users (email, name, password_hash, role) values (%s, %s, %s, 'admin') returning *",
        (normalize_email(email), "Admin", password_hash), fetch="one",
    )


def list_users():
    return query("select id, email, name, role, is_active, created_at, last_login_at, invite_token is not null as invite_pending from users order by created_at")


def get_user(user_id):
    return query("select * from users where id = %s", (user_id,), fetch="one")


def get_user_by_invite_token(token):
    return query(
        "select * from users where invite_token = %s and invite_token_expires_at > now()",
        (token,), fetch="one",
    )


def create_invited_user(email, name, role, invited_by, invite_token, expires_at):
    return query(
        """insert into users (email, name, role, invited_by, invite_token, invite_token_expires_at)
           values (%s, %s, %s, %s, %s, %s) returning id, email, name, role, is_active, created_at""",
        (normalize_email(email), name, role, invited_by, invite_token, expires_at),
        fetch="one",
    )


def accept_invite(token, password_hash):
    return query(
        """update users set password_hash = %s, invite_token = null, invite_token_expires_at = null
           where invite_token = %s and invite_token_expires_at > now()
           returning id, email, name, role""",
        (password_hash, token), fetch="one",
    )


def set_user_active(user_id, is_active):
    return query(
        "update users set is_active = %s where id = %s returning id, email, name, role, is_active",
        (is_active, user_id), fetch="one",
    )


def set_user_role(user_id, role):
    return query(
        "update users set role = %s where id = %s returning id, email, name, role, is_active",
        (role, user_id), fetch="one",
    )


# ----------------------------------------------------------------- companies

def list_companies(include_archived=False):
    where = "" if include_archived else "where archived = false"
    return query(f"select * from companies {where} order by name")


def get_company(company_id):
    return query("select * from companies where id = %s", (company_id,), fetch="one")


def find_company_by_domain(domain):
    if not domain:
        return None
    return query(
        "select * from companies where domain = %s and archived = false order by created_at limit 1",
        (domain,), fetch="one",
    )


def create_company(name, domain, custom_properties, user_id):
    return query(
        """insert into companies (name, domain, custom_properties, created_by, updated_by)
           values (%s, %s, %s, %s, %s) returning *""",
        (name, domain, json.dumps(custom_properties or {}), user_id, user_id),
        fetch="one",
    )


def update_company(company_id, name=None, domain=None, custom_properties=None, user_id=None):
    fields = {"updated_by": user_id}
    if name is not None:
        fields["name"] = name
    if domain is not None:
        fields["domain"] = domain
    if custom_properties is not None:
        fields["custom_properties"] = json.dumps(custom_properties)
    return _update_row("companies", company_id, fields)


def archive_company(company_id, user_id):
    return _update_row("companies", company_id, {"archived": True, "updated_by": user_id})


# ------------------------------------------------------------------ contacts

def list_contacts(include_archived=False):
    where = "" if include_archived else "where c.archived = false"
    return query(
        f"""select c.*, co.name as company_name
            from contacts c left join companies co on co.id = c.company_id
            {where} order by c.created_at desc"""
    )


def get_contact(contact_id):
    return query(
        """select c.*, co.name as company_name
           from contacts c left join companies co on co.id = c.company_id
           where c.id = %s""",
        (contact_id,), fetch="one",
    )


def find_contact_by_email(email):
    return query("select * from contacts where lower(email) = lower(%s)", (email,), fetch="one")


def resolve_or_create_company_for_domain(domain, user_id):
    """Find a company with this domain, or create one named after the domain
    (HubSpot-style) if nothing matches - including consumer providers
    (gmail.com etc.) per explicit product decision, no exclusion list."""
    if not domain:
        return None
    company = find_company_by_domain(domain)
    if company:
        return company["id"]
    return create_company(domain, domain, {}, user_id)["id"]


def resolve_or_create_company_for_email(email, explicit_company_id, user_id):
    if explicit_company_id:
        return explicit_company_id
    return resolve_or_create_company_for_domain(extract_domain(email), user_id)


def create_contact(email, firstname, lastname, phone, company_id, source, custom_properties, user_id):
    email = normalize_email(email)
    resolved_company_id = resolve_or_create_company_for_email(email, company_id, user_id)
    return query(
        """insert into contacts (email, firstname, lastname, phone, company_id, source, custom_properties, created_by, updated_by)
           values (%s, %s, %s, %s, %s, %s, %s, %s, %s) returning *""",
        (email, firstname, lastname, phone, resolved_company_id, source, json.dumps(custom_properties or {}), user_id, user_id),
        fetch="one",
    )


def update_contact(contact_id, firstname=None, lastname=None, phone=None, company_id=None,
                    custom_properties=None, user_id=None):
    fields = {"updated_by": user_id}
    if firstname is not None:
        fields["firstname"] = firstname
    if lastname is not None:
        fields["lastname"] = lastname
    if phone is not None:
        fields["phone"] = phone
    if company_id is not None:
        fields["company_id"] = company_id
    if custom_properties is not None:
        fields["custom_properties"] = json.dumps(custom_properties)
    return _update_row("contacts", contact_id, fields)


def archive_contact(contact_id, user_id):
    return _update_row("contacts", contact_id, {"archived": True, "updated_by": user_id})


def import_contacts(rows, user_id):
    """Bulk upsert for CSV import: creates a new contact per row, or updates
    an existing one (matched by email) rather than erroring on a duplicate -
    unlike the single-contact create endpoint, which is a deliberate 409.
    A migration from HubSpot is expected to re-run this against overlapping
    exports, so upsert is the useful default here.

    Each row: {email, firstname, lastname, phone, company_domain, source,
    custom_properties}. company_domain (if present) is used to resolve/create
    the company; otherwise the domain is taken from the contact's own email,
    same as manual creation."""
    created = updated = skipped = 0
    errors = []
    for i, row in enumerate(rows):
        email = normalize_email(row.get("email"))
        if not is_valid_email(email):
            skipped += 1
            errors.append({"row": i + 1, "error": "missing or invalid email"})
            continue
        try:
            company_domain = (row.get("company_domain") or "").strip().lower() or None
            existing = find_contact_by_email(email)
            if existing:
                company_id = None
                if company_domain and not existing.get("company_id"):
                    company_id = resolve_or_create_company_for_domain(company_domain, user_id)
                update_contact(
                    existing["id"],
                    firstname=row.get("firstname") or None,
                    lastname=row.get("lastname") or None,
                    phone=row.get("phone") or None,
                    company_id=company_id,
                    custom_properties=row.get("custom_properties") or None,
                    user_id=user_id,
                )
                updated += 1
            else:
                explicit_company_id = (
                    resolve_or_create_company_for_domain(company_domain, user_id) if company_domain else None
                )
                create_contact(
                    email=email,
                    firstname=row.get("firstname") or None,
                    lastname=row.get("lastname") or None,
                    phone=row.get("phone") or None,
                    company_id=explicit_company_id,
                    source=row.get("source") or "csv_import",
                    custom_properties=row.get("custom_properties") or {},
                    user_id=user_id,
                )
                created += 1
        except Exception as e:
            skipped += 1
            errors.append({"row": i + 1, "error": str(e)})
    return {"created": created, "updated": updated, "skipped": skipped, "errors": errors}


# --------------------------------------------------------------- pipelines

def list_pipelines_with_stages():
    pipelines = query("select * from pipelines where archived = false order by is_default desc, name")
    stages = query("select * from pipeline_stages where archived = false order by pipeline_id, display_order")
    by_pipeline = {}
    for s in stages:
        by_pipeline.setdefault(s["pipeline_id"], []).append(s)
    for p in pipelines:
        p["stages"] = by_pipeline.get(p["id"], [])
    return pipelines


def get_default_pipeline():
    return query("select * from pipelines where is_default = true and archived = false limit 1", fetch="one")


def get_stage(stage_id):
    return query("select * from pipeline_stages where id = %s", (stage_id,), fetch="one")


DEFAULT_STAGE_TEMPLATE = [
    ("New", 0, False, False),
    ("Qualified", 1, False, False),
    ("Proposal", 2, False, False),
    ("Negotiation", 3, False, False),
    ("Won", 4, True, False),
    ("Lost", 5, False, True),
]


def create_pipeline(name, user_id):
    """New pipelines are seeded with the same default stage set as the
    initial one (migrations/002_seed.sql) so they're immediately usable -
    rename/add/archive stages afterward from the Settings > Pipelines tab."""
    pipeline = query(
        "insert into pipelines (name, is_default) values (%s, false) returning *",
        (name,), fetch="one",
    )
    for stage_name, display_order, is_won, is_lost in DEFAULT_STAGE_TEMPLATE:
        query(
            """insert into pipeline_stages (pipeline_id, name, display_order, is_won, is_lost)
               values (%s, %s, %s, %s, %s)""",
            (pipeline["id"], stage_name, display_order, is_won, is_lost), fetch="none",
        )
    return pipeline


def create_pipeline_stage(pipeline_id, name):
    next_order = query(
        "select coalesce(max(display_order), -1) + 1 as n from pipeline_stages where pipeline_id = %s",
        (pipeline_id,), fetch="one",
    )["n"]
    return query(
        """insert into pipeline_stages (pipeline_id, name, display_order, is_won, is_lost)
           values (%s, %s, %s, false, false) returning *""",
        (pipeline_id, name, next_order), fetch="one",
    )


def update_pipeline_stage(stage_id, name=None, is_won=None, is_lost=None):
    fields = {}
    if name is not None:
        fields["name"] = name
    if is_won is not None:
        fields["is_won"] = is_won
    if is_lost is not None:
        fields["is_lost"] = is_lost
    if not fields:
        return get_stage(stage_id)
    set_clauses = ", ".join(f"{k} = %s" for k in fields)
    values = list(fields.values()) + [stage_id]
    return query(f"update pipeline_stages set {set_clauses} where id = %s returning *", values, fetch="one")


def count_active_deals_in_stage(stage_id):
    return query(
        "select count(*) as n from deals where stage_id = %s and archived = false",
        (stage_id,), fetch="one",
    )["n"]


def archive_pipeline_stage(stage_id):
    """Refuses to archive a stage that still has active deals sitting in it -
    archiving would make those deals silently disappear from the kanban board
    (which only ever queries non-archived stages) while still existing in the
    database, which would look like data loss to whoever's using the board."""
    if count_active_deals_in_stage(stage_id) > 0:
        return None
    return query(
        "update pipeline_stages set archived = true where id = %s returning *",
        (stage_id,), fetch="one",
    )


# ------------------------------------------------------------------- deals

DEAL_SELECT = """select d.*, co.name as company_name, c.firstname as contact_firstname,
                  c.lastname as contact_lastname, ps.name as stage_name, p.name as pipeline_name,
                  u.name as owner_name
           from deals d
           left join companies co on co.id = d.company_id
           left join contacts c on c.id = d.primary_contact_id
           left join pipeline_stages ps on ps.id = d.stage_id
           left join pipelines p on p.id = d.pipeline_id
           left join users u on u.id = d.owner_id"""


def list_deals(include_archived=False):
    where = "" if include_archived else "where d.archived = false"
    return query(f"{DEAL_SELECT} {where} order by d.created_at desc")


def get_deal(deal_id):
    return query(f"{DEAL_SELECT} where d.id = %s", (deal_id,), fetch="one")


def create_deal(name, company_id, primary_contact_id, pipeline_id, stage_id, amount, close_date,
                 custom_properties, user_id, owner_id=None):
    return query(
        """insert into deals (name, company_id, primary_contact_id, pipeline_id, stage_id, amount,
                               close_date, custom_properties, created_by, updated_by, owner_id)
           values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning *""",
        (name, company_id, primary_contact_id, pipeline_id, stage_id, amount, close_date,
         json.dumps(custom_properties or {}), user_id, user_id, owner_id or user_id),
        fetch="one",
    )


def update_deal(deal_id, name=None, company_id=None, primary_contact_id=None, amount=None,
                 close_date=None, custom_properties=None, owner_id=None, user_id=None):
    fields = {"updated_by": user_id}
    if name is not None:
        fields["name"] = name
    if company_id is not None:
        fields["company_id"] = company_id
    if primary_contact_id is not None:
        fields["primary_contact_id"] = primary_contact_id
    if amount is not None:
        fields["amount"] = amount
    if close_date is not None:
        fields["close_date"] = close_date
    if custom_properties is not None:
        fields["custom_properties"] = json.dumps(custom_properties)
    if owner_id is not None:
        fields["owner_id"] = owner_id
    return _update_row("deals", deal_id, fields)


def move_deal_stage(deal_id, stage_id, user_id):
    return _update_row("deals", deal_id, {"stage_id": stage_id, "updated_by": user_id})


def archive_deal(deal_id, user_id):
    return _update_row("deals", deal_id, {"archived": True, "updated_by": user_id})


# ---------------------------------------------------------- property defs

def list_property_definitions(object_type=None):
    if object_type:
        return query("select * from property_definitions where object_type = %s order by created_at", (object_type,))
    return query("select * from property_definitions order by object_type, created_at")


def get_property_definition(object_type, field_key):
    return query(
        "select * from property_definitions where object_type = %s and field_key = %s",
        (object_type, field_key), fetch="one",
    )


def create_property_definition(object_type, field_key, field_label, field_type, dropdown_options=None):
    return query(
        """insert into property_definitions (object_type, field_key, field_label, field_type, dropdown_options)
           values (%s, %s, %s, %s, %s) returning *""",
        (object_type, field_key, field_label, field_type,
         json.dumps(dropdown_options) if dropdown_options is not None else None),
        fetch="one",
    )


# ------------------------------------------------------------------ activities

def list_activities(object_type, object_id):
    return query(
        """select a.*, u.name as created_by_name
           from activities a left join users u on u.id = a.created_by
           where a.object_type = %s and a.object_id = %s
           order by a.created_at desc""",
        (object_type, object_id),
    )


def create_activity(object_type, object_id, activity_type, body, due_at, user_id):
    return query(
        """insert into activities (object_type, object_id, activity_type, body, due_at, created_by)
           values (%s, %s, %s, %s, %s, %s) returning *""",
        (object_type, object_id, activity_type, body, due_at, user_id),
        fetch="one",
    )


def complete_task(activity_id, user_id):
    return query(
        "update activities set completed_at = %s where id = %s and activity_type = 'task' returning *",
        (now_utc(), activity_id), fetch="one",
    )


# ------------------------------------------------------------------ lists

# Standard (non-custom-property) fields a dynamic list can filter on, per
# object_type. Values are hardcoded column expressions (never user input),
# so it's safe to interpolate them straight into SQL - only the dict *keys*
# are matched against user-submitted field names.
CONTACT_FILTER_FIELDS = {
    "email": ("c.email", "text"),
    "firstname": ("c.firstname", "text"),
    "lastname": ("c.lastname", "text"),
    "phone": ("c.phone", "text"),
    "source": ("c.source", "text"),
    "created_at": ("c.created_at", "date"),
}
COMPANY_FILTER_FIELDS = {
    "name": ("co.name", "text"),
    "domain": ("co.domain", "text"),
    "created_at": ("co.created_at", "date"),
}


def _filter_field_expr(object_type, table_alias, field_key):
    """Resolves a filter rule's field name to a (expr_sql, expr_params,
    field_type) triple, or None if the field name isn't recognized.
    expr_sql may itself contain a %s placeholder (for a custom property's
    jsonb key) - expr_params holds the param for that placeholder so the
    caller can splice it in before its own value param(s)."""
    standard = CONTACT_FILTER_FIELDS if object_type == "contact" else COMPANY_FILTER_FIELDS
    if field_key in standard:
        expr, field_type = standard[field_key]
        return expr, [], field_type
    prop_def = get_property_definition(object_type, field_key)
    if not prop_def:
        return None
    return f"{table_alias}.custom_properties ->> %s", [field_key], prop_def["field_type"]


def _filter_operator_sql(expr, field_type, operator, value):
    """Returns (sql, params) for one resolved filter rule, or raises
    ValueError for an operator/field_type combination that doesn't make
    sense (the caller skips those rather than erroring the whole list)."""
    cast = {"number": "::numeric", "date": "::date", "boolean": "::boolean"}.get(field_type, "")
    casted = f"({expr}){cast}"
    if operator == "is_set":
        return f"({expr} is not null and {expr} != '')", []
    if operator == "is_not_set":
        return f"({expr} is null or {expr} = '')", []
    if operator == "equals":
        return f"{casted} = %s{cast}", [value]
    if operator == "not_equals":
        return f"({casted} is distinct from %s{cast})", [value]
    if operator == "contains" and field_type == "text":
        return f"{expr} ilike %s", [f"%{value}%"]
    if operator in ("gt", "gte", "lt", "lte") and field_type in ("number", "date"):
        op_sql = {"gt": ">", "gte": ">=", "lt": "<", "lte": "<="}[operator]
        return f"{casted} {op_sql} %s{cast}", [value]
    raise ValueError(f"unsupported operator '{operator}' for field type '{field_type}'")


def build_filter_where(object_type, table_alias, rules):
    """Translates a dynamic list's stored filter rules into a parameterized
    SQL WHERE fragment. Unrecognized fields/operators are silently dropped
    (rather than erroring) so a property deleted out from under a saved list
    doesn't break it - it just stops filtering on that rule."""
    clauses, params = [], []
    for rule in rules or []:
        resolved = _filter_field_expr(object_type, table_alias, (rule.get("field") or "").strip())
        if not resolved:
            continue
        expr, expr_params, field_type = resolved
        try:
            clause_sql, clause_params = _filter_operator_sql(expr, field_type, rule.get("operator"), rule.get("value"))
        except ValueError:
            continue
        clauses.append(clause_sql)
        params.extend(expr_params)
        params.extend(clause_params)
    if not clauses:
        return "true", []
    return " and ".join(clauses), params


def list_lists(include_archived=False):
    where = "" if include_archived else "where l.archived = false"
    return query(
        f"""select l.*, u.name as created_by_name,
                   (select count(*) from list_members lm where lm.list_id = l.id) as static_member_count
            from lists l left join users u on u.id = l.created_by
            {where} order by l.created_at desc"""
    )


def get_list(list_id):
    return query("select * from lists where id = %s", (list_id,), fetch="one")


def create_list(name, object_type, definition, user_id):
    return query(
        """insert into lists (name, object_type, definition, created_by)
           values (%s, %s, %s, %s) returning *""",
        (name, object_type, json.dumps(definition), user_id), fetch="one",
    )


def update_list(list_id, name=None, definition=None):
    fields = {}
    if name is not None:
        fields["name"] = name
    if definition is not None:
        fields["definition"] = json.dumps(definition)
    if not fields:
        return get_list(list_id)
    set_clauses = ", ".join(f"{k} = %s" for k in fields)
    values = list(fields.values()) + [list_id]
    return query(f"update lists set {set_clauses} where id = %s returning *", values, fetch="one")


def archive_list(list_id):
    return query("update lists set archived = true where id = %s returning *", (list_id,), fetch="one")


def list_static_members(list_id, object_type):
    if object_type == "contact":
        return query(
            """select c.*, co.name as company_name
               from list_members lm
               join contacts c on c.id = lm.object_id
               left join companies co on co.id = c.company_id
               where lm.list_id = %s and c.archived = false
               order by lm.added_at desc""",
            (list_id,),
        )
    return query(
        """select co.* from list_members lm
           join companies co on co.id = lm.object_id
           where lm.list_id = %s and co.archived = false
           order by lm.added_at desc""",
        (list_id,),
    )


def compute_dynamic_list_members(list_row):
    rules = (list_row["definition"] or {}).get("filters") or []
    if list_row["object_type"] == "contact":
        where_sql, params = build_filter_where("contact", "c", rules)
        sql = f"""select c.*, co.name as company_name
                  from contacts c left join companies co on co.id = c.company_id
                  where c.archived = false and {where_sql}
                  order by c.created_at desc"""
    else:
        where_sql, params = build_filter_where("company", "co", rules)
        sql = f"select co.* from companies co where co.archived = false and {where_sql} order by co.name"
    return query(sql, params)


def add_list_members(list_id, object_ids):
    for object_id in object_ids:
        query(
            "insert into list_members (list_id, object_id) values (%s, %s) on conflict do nothing",
            (list_id, object_id), fetch="none",
        )


def remove_list_member(list_id, object_id):
    query("delete from list_members where list_id = %s and object_id = %s", (list_id, object_id), fetch="none")


# ----------------------------------------------------------------- reports

def report_pipeline_by_stage(pipeline_id=None):
    """Deal count + value per stage (across won/lost/open) for the funnel
    chart on the Reports page. Left-joined from stages so an empty stage
    still shows up as a zero-value column instead of disappearing."""
    params = []
    stage_filter = ""
    if pipeline_id:
        stage_filter = "and ps.pipeline_id = %s"
        params.append(pipeline_id)
    return query(
        f"""select ps.id as stage_id, ps.name as stage_name, ps.display_order, ps.is_won, ps.is_lost,
                   count(d.id) as deal_count, coalesce(sum(d.amount), 0) as total_value
            from pipeline_stages ps
            left join deals d on d.stage_id = ps.id and d.archived = false
            where ps.archived = false {stage_filter}
            group by ps.id, ps.name, ps.display_order, ps.is_won, ps.is_lost
            order by ps.display_order""",
        params,
    )


def report_deals_over_time(start_date, end_date, pipeline_id=None):
    """Won/lost deal count + value per month, for the closed-deals trend
    chart. Buckets by close_date, falling back to updated_at for deals
    closed without one set."""
    params = [start_date, end_date]
    pipeline_filter = ""
    if pipeline_id:
        pipeline_filter = "and d.pipeline_id = %s"
        params.append(pipeline_id)
    return query(
        f"""select date_trunc('month', coalesce(d.close_date, d.updated_at::date))::date as month,
                   ps.is_won, ps.is_lost,
                   count(*) as deal_count, coalesce(sum(d.amount), 0) as total_value
            from deals d join pipeline_stages ps on ps.id = d.stage_id
            where d.archived = false and (ps.is_won = true or ps.is_lost = true)
              and coalesce(d.close_date, d.updated_at::date) between %s and %s
              {pipeline_filter}
            group by month, ps.is_won, ps.is_lost
            order by month""",
        params,
    )


def report_new_contacts_over_time(start_date, end_date):
    """New contacts per month, broken out by source, for the lead-volume
    trend chart."""
    return query(
        """select date_trunc('month', created_at)::date as month,
                  coalesce(source, 'unknown') as source, count(*) as contact_count
           from contacts
           where archived = false and created_at::date between %s and %s
           group by month, source
           order by month""",
        (start_date, end_date),
    )
