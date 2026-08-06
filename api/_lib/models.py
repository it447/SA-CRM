"""Postgres-backed data access for every Phase 1 object type.

Soft-delete only: nothing here ever issues a DELETE against a record with
real business history (contacts, companies, deals) - "archived" flips to
true instead, same pattern as the Sequencer's `archived: true` on sequences.
"""
import json

from .db import query
from .utils import extract_domain, normalize_email, now_utc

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


def resolve_company_id_for_email(email, explicit_company_id=None):
    """Auto-link a contact to a company by matching email domain against an
    existing company's domain - including consumer providers (gmail.com etc.)
    per explicit product decision, no exclusion list. Only links to a company
    that already exists; never fabricates a new one just because a domain
    doesn't match anything yet."""
    if explicit_company_id:
        return explicit_company_id
    domain = extract_domain(email)
    company = find_company_by_domain(domain)
    return company["id"] if company else None


def create_contact(email, firstname, lastname, phone, company_id, source, custom_properties, user_id):
    email = normalize_email(email)
    resolved_company_id = resolve_company_id_for_email(email, company_id)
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


# ------------------------------------------------------------------- deals

def list_deals(include_archived=False):
    where = "" if include_archived else "where d.archived = false"
    return query(
        f"""select d.*, co.name as company_name, c.firstname as contact_firstname,
                   c.lastname as contact_lastname, ps.name as stage_name
            from deals d
            left join companies co on co.id = d.company_id
            left join contacts c on c.id = d.primary_contact_id
            left join pipeline_stages ps on ps.id = d.stage_id
            {where} order by d.created_at desc"""
    )


def get_deal(deal_id):
    return query(
        """select d.*, co.name as company_name, c.firstname as contact_firstname,
                  c.lastname as contact_lastname, ps.name as stage_name
           from deals d
           left join companies co on co.id = d.company_id
           left join contacts c on c.id = d.primary_contact_id
           left join pipeline_stages ps on ps.id = d.stage_id
           where d.id = %s""",
        (deal_id,), fetch="one",
    )


def create_deal(name, company_id, primary_contact_id, pipeline_id, stage_id, amount, close_date,
                 custom_properties, user_id):
    return query(
        """insert into deals (name, company_id, primary_contact_id, pipeline_id, stage_id, amount,
                               close_date, custom_properties, created_by, updated_by)
           values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning *""",
        (name, company_id, primary_contact_id, pipeline_id, stage_id, amount, close_date,
         json.dumps(custom_properties or {}), user_id, user_id),
        fetch="one",
    )


def update_deal(deal_id, name=None, company_id=None, primary_contact_id=None, amount=None,
                 close_date=None, custom_properties=None, user_id=None):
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
