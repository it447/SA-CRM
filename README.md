# Scale Army CRM

Internal Scale Army tool that replaces HubSpot as the system of record for contacts,
companies, and deals. Python/Vercel serverless functions + Postgres (Neon) + Upstash
Redis + vanilla JS frontend.

This is a bigger, longer-lived system than the other two internal tools (Automation
Hub, Cold Email Sequencer) — it's built in phases, and each phase is meant to be run
and confirmed working before the next one starts. This README describes **Phase 1**
(core records, custom properties, activity timelines, the deal kanban board, real
multi-user auth), plus **Phase 4** (lists/segments) and **Phase 6** (reporting),
built next out of order at product request. Phase 2 (ingestion) and Phase 3/5
(email sequencing, automation) are designed for in the data model (the tables
already exist - see below) but not yet built.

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
    migrations.py    migration runner - see "Database migrations" below
    models.py        all Postgres data access (contacts/companies/deals/etc.)
    http.py          BaseHandler: JSON responses, cookies, request bodies
    utils.py         email validation, domain extraction, tokens
  _views/
    auth.py          login / logout / status / accept_invite
    admin.py         admin: migration status / run pending migrations
    users.py         admin: list / invite / set_active / set_role
    contacts.py       companies.py       deals.py    CRUD for each object type
                     + contacts.import_csv (bulk upsert)
    pipelines.py     pipelines/stages: list, create, rename, archive
    properties.py    property_definitions CRUD (custom fields)
    activities.py    notes / tasks / calls timeline, linked to any object
    dashboard.py     summary stats for the dashboard page
    lists.py         static + dynamic lists: CRUD, members, add/remove
    reports.py       pipeline/deals/contacts aggregate queries for Reports
public/              static vanilla JS/HTML/CSS frontend, same shell as the Sequencer
  js/vendor/chart.umd.js  Chart.js, vendored (not CDN) for the Reports page
migrations/
  001_init.sql       full schema (Phase 1 tables + Phase 2-6 tables, empty/unused)
  002_seed.sql       default pipeline + stages
  003_owner_and_record_ids.sql   deals.owner_id; record_id on contacts/companies/deals
```

### Database migrations

Every `migrations/*.sql` file is idempotent (`create table if not exists`, `add
column if not exists`, etc.) and self-registers into a `schema_migrations` table it
also creates if missing. `_lib/migrations.py` reads that table to know what's already
applied and runs whatever isn't - exposed as `GET /api/admin/migrations` (status) and
`POST /api/admin/migrations/run` (apply pending ones), both admin-only, with a button
in **Settings → Admin**. Adding a new migration to the repo is enough; no one ever
needs to open a database console and paste SQL by hand, for this migration or any
future one. `vercel.json`'s `includeFiles` ships the `migrations/` folder inside the
serverless function bundle so the files are readable at runtime, not just at build
time.

The very first login is a special case: a brand-new database has no `users` table
yet, so the initial bootstrap-admin check (`_maybe_bootstrap_admin` in
`_views/auth.py`) catches that failure and calls the same migration runner once before
retrying - so setup never requires touching Neon's SQL Editor either, not even for the
very first table. See `.env.example`'s `DATABASE_URL` / `BOOTSTRAP_ADMIN_EMAIL` /
`BOOTSTRAP_ADMIN_PASSWORD`.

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
- Admin-only user management (`/settings.html`, Users tab): invite, deactivate/
  reactivate, change role. Deactivating a user blocks login but keeps their
  historical `created_by` / `updated_by` references intact - never deleted.
  `GET /api/users/list` itself is open to any authenticated user (not just admins) -
  the deal-owner picker needs the team roster too; the mutating endpoints
  (invite/set_active/set_role) stay admin-only.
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
| `lists`, `list_members` | 4 | built - see "Lists" below |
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
applicable). Any authenticated user (not just admins) can add one from
**Settings > Properties** - the field key is auto-derived from the label
(`slugify()` in `public/js/api.js`), and the UI reads the registry to render the
right input type everywhere that object type's add/edit forms and detail pages show up.

### Pipelines

`migrations/002_seed.sql` creates one default pipeline ("Sales Pipeline") with six
stages (New → Qualified → Proposal → Negotiation → Won/Lost). Additional pipelines can
be created from **Settings > Pipelines** (or the "Manage pipelines" link on the Deals
page) - a new one is seeded with the same six default stages, then stages can be
renamed, marked won/lost, or archived from there too. Archiving a stage that still has
non-archived deals in it is refused (`archive_pipeline_stage` in `models.py`) rather
than silently orphaning those deals off the kanban board.

### Deal ownership and record IDs

`deals.owner_id` is the assigned salesperson, separate from `created_by` (who happened
to create the record) - defaults to the creator, reassignable from the deal's edit
form. Contacts, companies, and deals also each have a `record_id` (`bigserial`,
independent per table) alongside their `uuid` primary key, shown as "#N" on list/detail
pages - a short human-referenceable number, HubSpot-style, without disturbing the uuid
every foreign key and URL already uses.

### Contact → company auto-linking

Creating a contact (manually or via CSV import) resolves its company by email domain:
if a company with that domain already exists, the contact links to it; if not, a new
company is auto-created named after the domain (e.g. `acme.com`) rather than left
unlinked - including consumer domains (gmail.com etc.), per explicit product decision,
no exclusion list. CSV import additionally accepts a `company_domain` column when the
desired company doesn't match the contact's own email domain.

### CSV import

`POST /api/contacts/import` (`public/contacts.html`'s "Import CSV" button) is an
upsert, not a strict create: a row whose email already exists updates that contact
rather than erroring, since a HubSpot migration is expected to re-run overlapping
exports. Parsing happens client-side (`parseCsv()` in `public/js/api.js`, a small
RFC4180-ish parser - no library, consistent with the no-build-step frontend) so the
backend only ever sees already-parsed JSON rows. Capped at 1000 rows per call
(`MAX_IMPORT_ROWS` in `_views/contacts.py`) to stay well inside Vercel's serverless
function duration limit.

### Lists (Phase 4)

Two kinds, both stored in the Phase 1-created `lists`/`list_members` tables (no new
migration needed):

- **Static** - a plain set of contacts or companies, added/removed by hand from
  `/list.html` (a search-and-checkbox picker). Membership is just rows in
  `list_members`.
- **Dynamic** - a saved filter (`lists.definition = {"kind": "dynamic", "filters":
  [...]}`) evaluated live against `contacts`/`companies` on every read - there's no
  cron job or materialized snapshot, so a dynamic list is always current and can never
  go stale. `build_filter_where()` in `_lib/models.py` turns the stored filter rules
  into a parameterized SQL `WHERE` clause; filter fields are restricted to a hardcoded
  allow-list of standard columns plus whatever custom properties already exist for
  that object type (looked up via `property_definitions`, never taken as a raw column
  name), so a filter can't be used to inject arbitrary SQL. Supported operators depend
  on the field's type (text/number/date/boolean/dropdown): is/is not, contains,
  greater/less than, and is known/is unknown.
- The filter-builder UI (`public/js/lists.js`) is shared between the create-list modal
  and the "Edit filters" action on a dynamic list's detail page.

### Reports (Phase 6)

`/reports.html`, three charts built from data that already exists (no new tables):
pipeline value by stage (funnel-style bar chart, colored by stage status), deals
won/lost by month (bucketed on `close_date`, falling back to `updated_at`), and new
contacts by month broken out by `source`. All three take an optional pipeline filter
and a date range (defaulting to the last 6 months). Charts render with
[Chart.js](https://www.chartjs.org/), vendored at `public/js/vendor/chart.umd.js`
rather than loaded from a CDN `<script>` tag, so the page still works for a teammate
behind a corporate firewall that blocks third-party CDNs. Every chart has an
always-visible legend, a color scheme chosen to stay colorblind-safe (validated
against this app's actual dark/light card backgrounds, not just eyeballed), and a
collapsible "View as table" fallback with the same numbers, since color should never
be the only way to read a chart.

## Phase 1 feature list

- Contacts, companies, deals, pipelines/stages, and custom properties (contacts,
  companies, and deals can each have their own custom fields, added from
  Settings > Properties).
- Contact and company detail pages with an activity timeline (notes, tasks with due
  dates and a "mark done" action, and a manual "log a call" entry - no telephony
  integration, just a text box, per the build spec) and a card of associated deals
  (name, pipeline, stage, owner, amount).
- Deal detail pages with the same timeline, plus an owner and record ID.
- Deal pipeline view: kanban board, native HTML5 drag-and-drop between stages;
  create additional pipelines and manage their stages from Settings > Pipelines.
- List/table views for contacts, companies with search and sortable columns
  (click a column header to sort, click again to reverse), including a record ID.
- CSV import for contacts (upsert on email, with company auto-link/create).
- Login, sessions, two roles (`admin`, `member`); admin-only user management plus
  properties/pipelines management open to any authenticated user, all under
  `/settings.html`.

## Deliberately not built (Phase 1)

- **Calling** - no click-to-call, recording, or disposition logging. "Log a call" on
  the activity timeline is a manual note-entry field, nothing more. Same reasoning as
  the Sequencer skipping full mailbox warm-up: not worth the integration/compliance
  overhead for how lightly it's used.
- **Open/click tracking on emails** - not applicable yet (Phase 3), but the intent
  carries over from the Sequencer: plain text, no tracking pixels, better
  deliverability. Email reporting will be sent/replied/bounced, not opens.
- **Self-service password reset** - only invite-based onboarding exists. A locked-out
  user needs an admin to look into it directly (there's no forgot-password flow yet).

## Setup

See `SETUP_GUIDE.md` for a plain step-by-step walkthrough. Short version:

1. Create a Postgres database (Neon recommended - free tier, and Vercel's Marketplace
   integration injects `DATABASE_URL` automatically). No manual SQL step - see
   "Database migrations" above.
2. Create an Upstash Redis database (same as the other two tools - directly via
   upstash.com or Vercel's Marketplace "KV" integration; either variable naming works).
3. Sign up for [Resend](https://resend.com) and verify a sending domain, for invite
   emails. Optional to start - invites still work without it, just require manually
   sharing the link.
4. Set the environment variables in `.env.example`.
5. `vercel deploy`.
6. Log in once with `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD` - this sets up
   the database tables and creates the first admin account in one step - then invite
   everyone else from `/settings.html`.

## Local development

Vercel's Python functions run one-per-file under `api/`. Use `vercel dev` to run the
whole app (API + static frontend) locally against your real Postgres/Redis instances.
