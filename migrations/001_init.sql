-- Scale Army CRM - initial schema
--
-- Tables are created in one migration, covering the full data model described
-- in the build spec, not just Phase 1. Getting the relational shape (foreign
-- keys, object types, naming) right up front matters more than staging it,
-- since contacts/companies/deals become the system of record other tables
-- hang off of. Application code (API + UI) for the Phase 2+ tables
-- (form_submissions, sequences/sequence_steps/enrollments, email_log, lists,
-- automations) is NOT built yet - they're marked below - but the tables exist
-- so later phases are additive, not migrations that touch Phase 1 tables.
--
-- Run this once against a fresh database, e.g.:
--   psql "$DATABASE_URL" -f migrations/001_init.sql

create extension if not exists pgcrypto;

-- =========================================================================
-- Phase 1: auth
-- =========================================================================

create table users (
  id                      uuid primary key default gen_random_uuid(),
  email                   text not null unique,
  name                    text not null,
  password_hash           text,                      -- null until an invite is accepted
  role                    text not null default 'member' check (role in ('admin', 'member')),
  is_active               boolean not null default true,
  invite_token            text unique,                -- null once the invite has been accepted
  invite_token_expires_at timestamptz,
  invited_by              uuid references users(id),
  created_at              timestamptz not null default now(),
  last_login_at           timestamptz
);

-- =========================================================================
-- Phase 1: core CRM records
-- =========================================================================

create table companies (
  id                uuid primary key default gen_random_uuid(),
  name              text not null,
  domain            text,                             -- lowercased, no scheme (e.g. "acme.com")
  custom_properties jsonb not null default '{}'::jsonb,
  archived          boolean not null default false,   -- soft-delete; never hard-deleted
  created_by        uuid references users(id),
  updated_by        uuid references users(id),
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now()
);
create index companies_domain_idx on companies (domain) where domain is not null;

create table contacts (
  id                uuid primary key default gen_random_uuid(),
  email             text not null,                    -- always stored lowercased
  firstname         text,
  lastname          text,
  phone             text,
  company_id        uuid references companies(id),
  source            text,                              -- which form/ad/import this came from
  custom_properties jsonb not null default '{}'::jsonb,
  archived          boolean not null default false,
  created_by        uuid references users(id),
  updated_by        uuid references users(id),
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now()
);
-- Dedup on email is the whole point of this index: ingestion (webhook/CSV)
-- looks up by lower(email) before deciding to create vs update.
create unique index contacts_email_lower_idx on contacts (lower(email));
create index contacts_company_id_idx on contacts (company_id);

create table pipelines (
  id         uuid primary key default gen_random_uuid(),
  name       text not null,
  is_default boolean not null default false,
  archived   boolean not null default false,
  created_at timestamptz not null default now()
);

create table pipeline_stages (
  id            uuid primary key default gen_random_uuid(),
  pipeline_id   uuid not null references pipelines(id),
  name          text not null,
  display_order integer not null,
  is_won        boolean not null default false,
  is_lost       boolean not null default false,
  archived      boolean not null default false
);
create index pipeline_stages_pipeline_id_idx on pipeline_stages (pipeline_id, display_order);

create table deals (
  id                  uuid primary key default gen_random_uuid(),
  name                text not null,
  company_id          uuid references companies(id),
  primary_contact_id  uuid references contacts(id),
  pipeline_id         uuid not null references pipelines(id),
  stage_id            uuid not null references pipeline_stages(id),
  amount              numeric(14, 2),
  close_date          date,
  custom_properties   jsonb not null default '{}'::jsonb,
  archived            boolean not null default false,
  created_by          uuid references users(id),
  updated_by          uuid references users(id),
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now()
);
create index deals_pipeline_stage_idx on deals (pipeline_id, stage_id);
create index deals_company_id_idx on deals (company_id);

create table property_definitions (
  id               uuid primary key default gen_random_uuid(),
  object_type      text not null check (object_type in ('contact', 'company', 'deal')),
  field_key        text not null,
  field_label      text not null,
  field_type       text not null check (field_type in ('text', 'number', 'date', 'dropdown', 'boolean')),
  dropdown_options jsonb,                              -- e.g. ["Option A", "Option B"], only for field_type='dropdown'
  created_at       timestamptz not null default now(),
  unique (object_type, field_key)
);

-- =========================================================================
-- Phase 1: activity timeline (notes / tasks / manual call log)
-- email-type activities are added starting Phase 3, once email_log exists.
-- =========================================================================

create table activities (
  id             uuid primary key default gen_random_uuid(),
  object_type    text not null check (object_type in ('contact', 'company', 'deal')),
  object_id      uuid not null,
  activity_type  text not null check (activity_type in ('note', 'task', 'call', 'email')),
  body           text,
  due_at         timestamptz,                          -- tasks only
  completed_at   timestamptz,                          -- tasks only
  email_log_id   uuid,                                  -- email activities only; FK added in 002 once email_log exists
  created_by     uuid references users(id),
  created_at     timestamptz not null default now()
);
create index activities_object_idx on activities (object_type, object_id, created_at desc);

-- =========================================================================
-- Phase 2: ingestion (tables only - no API/UI yet)
-- =========================================================================

create table form_submissions (
  id          uuid primary key default gen_random_uuid(),
  source      text,                                     -- which form/webhook this arrived from
  payload     jsonb not null,                            -- raw incoming payload, for debugging
  contact_id  uuid references contacts(id),               -- the contact it was matched/created against
  received_at timestamptz not null default now()
);

-- =========================================================================
-- Phase 3: email sequencing (tables only - ported from the Cold Email
-- Sequencer's Redis model once this phase starts; no API/UI yet)
-- =========================================================================

create table sequences (
  id          uuid primary key default gen_random_uuid(),
  name        text not null,
  status      text not null default 'draft' check (status in ('draft', 'active', 'paused')),
  archived    boolean not null default false,            -- never hard-deleted
  created_by  uuid references users(id),
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create table sequence_steps (
  id            uuid primary key default gen_random_uuid(),
  sequence_id   uuid not null references sequences(id),
  display_order integer not null,
  subject       text,
  body          text,
  delay_days    integer not null default 0
);
create index sequence_steps_sequence_id_idx on sequence_steps (sequence_id, display_order);

create table enrollments (
  id            uuid primary key default gen_random_uuid(),
  sequence_id   uuid not null references sequences(id),
  contact_id    uuid not null references contacts(id),
  status        text not null default 'active'
                check (status in ('active', 'completed', 'replied', 'bounced', 'unsubscribed', 'failed')),
  current_step  integer not null default 0,
  next_send_at  timestamptz,
  enrolled_at   timestamptz not null default now(),
  updated_at    timestamptz not null default now(),
  unique (sequence_id, contact_id)
);
create index enrollments_status_idx on enrollments (status, next_send_at);

create table email_log (
  id            uuid primary key default gen_random_uuid(),
  contact_id    uuid references contacts(id),
  enrollment_id uuid references enrollments(id),
  subject       text,
  body          text,
  status        text not null check (status in ('sent', 'bounced', 'replied', 'failed')),
  thread_ref    text,                                    -- Gmail thread id, for the reply UI
  sent_at       timestamptz not null default now()
);
create index email_log_contact_id_idx on email_log (contact_id, sent_at desc);

alter table activities add constraint activities_email_log_fk
  foreign key (email_log_id) references email_log(id);

-- =========================================================================
-- Phase 4: lists / segments (tables only - no API/UI yet)
-- =========================================================================

create table lists (
  id          uuid primary key default gen_random_uuid(),
  name        text not null,
  object_type text not null check (object_type in ('contact', 'company')),
  -- {"kind": "static"} for a manually-managed list, or
  -- {"kind": "dynamic", "filters": [...]} for a saved-filter list that
  -- auto-updates as records change.
  definition  jsonb not null default '{"kind": "static"}'::jsonb,
  archived    boolean not null default false,
  created_by  uuid references users(id),
  created_at  timestamptz not null default now()
);

create table list_members (
  list_id    uuid not null references lists(id),
  object_id  uuid not null,                             -- polymorphic: contacts.id or companies.id per lists.object_type
  added_at   timestamptz not null default now(),
  primary key (list_id, object_id)
);

-- =========================================================================
-- Phase 5: automation (tables only - no API/UI yet)
-- =========================================================================

create table automations (
  id           uuid primary key default gen_random_uuid(),
  name         text not null,
  trigger_type text not null,                           -- e.g. "list_entered", "deal_stage_entered", "form_submitted"
  trigger_config jsonb not null default '{}'::jsonb,
  action_type  text not null,                            -- e.g. "slack_notification" (Phase 5 ships with this one)
  action_config jsonb not null default '{}'::jsonb,
  is_active    boolean not null default true,
  created_by   uuid references users(id),
  created_at   timestamptz not null default now()
);
