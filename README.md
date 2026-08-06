# Scale Army CRM

Internal Scale Army tool that replaces HubSpot as the system of record for contacts,
companies, and deals. Python/Vercel serverless functions + Postgres (Neon) + Upstash
Redis + vanilla JS frontend.

This is a bigger, longer-lived system than the other two internal tools (Automation
Hub, Cold Email Sequencer) — it's built in phases, and each phase is meant to be run
and confirmed working before the next one starts. This README describes **Phase 1**:
core records (contacts/companies/deals/pipelines), custom properties, activity
timelines, the deal kanban board, and real multi-user auth. Phases 2-6 (ingestion,
email sequencing, lists, automation, reporting) are designed for in the data model
(the tables already exist - see below) but not yet built.

## Why Postgres, not Redis

Automation Hub and the Cold Email Sequencer use Upstash Redis as their only data
store, which works because their data is queues, dedup sets, and simple key-value
state. This project is different: it needs custom properties per record, relational
joins (contact → company → deal), and aggregate reporting queries across those joins.
Redis can't do any of that well. Postgres can. Redis is still used here, but only for
what it's actually good at: session tokens and short-lived caches.

## Architecture

Same single-entrypoint pattern as the other two tools, for the same reason: Vercel's
Python runtime only recognizes one entrypoint per project.

```
api/
  index.py           single entrypoint; dispatches (method, path) -> view function
  _lib/              shared helpers
    db.py            Postgres connection (psycopg2), query() helper
    redis_client.py  Upstash Redis client - sessions only in Phase 1
    auth.py          bcrypt hashing, server-side sessions, require_auth/require_admin
    email_sender.py  Resend wrapper for invite emails
    models.py        all Postgres data access (contacts/companies/deals/etc.)
    http.py          BaseHandler: JSON responses, cookies, request bodies
    utils.py         email validation, domain extraction, tokens
  _views/
    auth.py          login / logout / status / accept_invite
    users.py         admin: list / invite / set_active / set_role
    contacts.py       companies.py       deals.py    CRUD for each object type
    pipelines.py     list pipelines + their stages
    properties.py    property_definitions CRUD (custom fields)
    activities.py    notes / tasks / calls timeline, linked to any object
    dashboard.py     summary stats for the dashboard page
public/              static vanilla JS/HTML/CSS frontend, same shell as the Sequencer
migrations/
  001_init.sql       full schema (Phase 1 tables + Phase 2-6 tables, empty/unused)
  002_seed.sql       default pipeline + stages
```

## Auth: real multi-user, not a shared password

Automation Hub and the Sequencer compare a single `APP_PASSWORD` against a request
header - no accounts, no sessions, no per-user identity. That's fine for a small
internal dashboard; it's not fine for a system of record that needs to track who
created or edited what. This tool has:

- Real accounts in Postgres (`users` table): email, name, bcrypt password hash, role
  (`admin` or `member`), `is_active`, invite token/expiry, `last_login_at`.
- Server-side sessions in Redis (`session:{token}`), delivered via an **HttpOnly,
  Secure, SameSite=Lax cookie** - not a token in localStorage. The session's idle TTL
  (`SESSION_TTL_SECONDS`, default 12h) is refreshed on every authenticated request.
- `created_by` / `updated_by` on every contact, company, deal, and activity, so it's
  always possible to see who touched what.
- Admin-only user management (`/users.html`): invite, deactivate/reactivate, change
  role. Deactivating a user blocks login but keeps their historical `created_by` /
  `updated_by` references intact - never deleted.
- New users are invited by an admin and emailed a one-time signup link (via Resend -
  see SETUP_GUIDE.md). If email isn't configured, the invite link is still shown to
  the admin to relay manually, so inviting people works even before Resend is set up.
- **Bootstrap admin**: the very first login is special-cased. If the `users` table is
  empty and the submitted email/password match `BOOTSTRAP_ADMIN_EMAIL` /
  `BOOTSTRAP_ADMIN_PASSWORD`, that account is created on the spot as an admin. This
  only ever fires once (it's gated on the table being empty) - after that, every login
  goes through the normal bcrypt check, and every other user gets in only via an
  admin's invite.

## Data model

Postgres, one migration (`migrations/001_init.sql`), designed as a whole up front so
Phase 2+ tables don't require reshaping the Phase 1 tables later:

| Table | Phase | Notes |
|---|---|---|
| `users` | 1 | accounts, roles, invites |
| `companies`, `contacts` | 1 | `custom_properties jsonb`; contacts dedup on `lower(email)` |
| `pipelines`, `pipeline_stages` | 1 | seeded with one default pipeline (see below) |
| `deals` | 1 | FKs to company/contact/pipeline/stage; `custom_properties jsonb` |
| `property_definitions` | 1 | the schema registry for custom fields (see below) |
| `activities` | 1 | notes/tasks/calls now; `email` type reserved for Phase 3 |
| `form_submissions` | 2 | table only, no API/UI yet |
| `sequences`, `sequence_steps`, `enrollments`, `email_log` | 3 | table only; ported from the Sequencer's Redis model once this phase starts |
| `lists`, `list_members` | 4 | table only |
| `automations` | 5 | table only |

Contact/company/deal field names follow HubSpot's own naming where there's an obvious
equivalent (`firstname`, `lastname`) - this is deliberate, so a future CSV
export/import from HubSpot maps cleanly, and the Sequencer's merge-tag system (which
currently reads HubSpot property names) needs minimal changes if it's ever repointed
at this system. **No migration off HubSpot is being built yet** - this CRM is meant to
run in parallel with HubSpot for a while first.

Nothing with real business history is ever hard-deleted. Contacts, companies, and
deals get an `archived` flag instead - same pattern as the Sequencer's `archived: true`
on sequences.

### Custom properties

Two patterns were possible: a fully normalized `custom_property_values` (object_type,
object_id, property_key, value) table, or a `jsonb` column directly on each object
table. This uses the `jsonb` column - simpler joins, and Postgres's `jsonb` querying
is more than enough for this scale. `property_definitions` is the schema registry:
one row per custom field (object type, key, label, type, dropdown options if
applicable), and the UI reads it to render the right input type in the
add/edit forms and detail pages.

### Pipelines

`migrations/002_seed.sql` creates one default pipeline ("Sales Pipeline") with six
stages (New → Qualified → Proposal → Negotiation → Won/Lost). Multiple pipelines are
supported by the schema and the kanban board's pipeline switcher, but Phase 1 doesn't
ship a pipeline/stage editor UI - stages are managed via SQL for now.

## Phase 1 feature list

- Contacts, companies, deals, pipelines/stages, and custom properties (contacts,
  companies, and deals can each have their own custom fields).
- Contact and company detail pages with an activity timeline (notes, tasks with due
  dates and a "mark done" action, and a manual "log a call" entry - no telephony
  integration, just a text box, per the build spec).
- Deal detail pages with the same timeline.
- Deal pipeline view: kanban board, native HTML5 drag-and-drop between stages.
- List/table views for contacts, companies with search and sortable columns
  (click a column header to sort, click again to reverse).
- Login, sessions, admin-only user management, two roles (`admin`, `member`).

## Deliberately not built (Phase 1)

- **Calling** - no click-to-call, recording, or disposition logging. "Log a call" on
  the activity timeline is a manual note-entry field, nothing more. Same reasoning as
  the Sequencer skipping full mailbox warm-up: not worth the integration/compliance
  overhead for how lightly it's used.
- **Open/click tracking on emails** - not applicable yet (Phase 3), but the intent
  carries over from the Sequencer: plain text, no tracking pixels, better
  deliverability. Email reporting will be sent/replied/bounced, not opens.
- **Pipeline/stage editor UI** - stages exist and are fully functional (the kanban
  board reads them dynamically), but adding/reordering them is SQL-only for now.
- **Self-service password reset** - only invite-based onboarding exists. A locked-out
  user needs an admin to look into it directly (there's no forgot-password flow yet).

## Setup

See `SETUP_GUIDE.md` for a plain step-by-step walkthrough. Short version:

1. Create a Postgres database (Neon recommended - free tier, and Vercel's Marketplace
   integration injects `DATABASE_URL` automatically). Run `migrations/001_init.sql`
   then `migrations/002_seed.sql` against it.
2. Create an Upstash Redis database (same as the other two tools - directly via
   upstash.com or Vercel's Marketplace "KV" integration; either variable naming works).
3. Sign up for [Resend](https://resend.com) and verify a sending domain, for invite
   emails. Optional to start - invites still work without it, just require manually
   sharing the link.
4. Set the environment variables in `.env.example`.
5. `vercel deploy`.
6. Log in once with `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD` to create the
   first admin account, then invite everyone else from `/users.html`.

## Local development

Vercel's Python functions run one-per-file under `api/`. Use `vercel dev` to run the
whole app (API + static frontend) locally against your real Postgres/Redis instances.
