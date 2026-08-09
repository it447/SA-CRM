-- Adds:
--  1. deals.owner_id - the salesperson/assignee for a deal, distinct from
--     created_by (who happened to create the record). Backfilled from
--     created_by so existing deals aren't left ownerless.
--  2. record_id on contacts/companies/deals - a short sequential number
--     (like HubSpot's record IDs) for humans to reference a record by,
--     alongside the uuid primary key everything else (FKs, URLs) still uses.

-- IF NOT EXISTS on every column add makes this migration safe to run more
-- than once - useful since it's easy to lose track of whether it already
-- ran against a given database.
create table if not exists schema_migrations (
  filename   text primary key,
  applied_at timestamptz not null default now()
);

alter table deals add column if not exists owner_id uuid references users(id);
update deals set owner_id = created_by where owner_id is null;

alter table contacts add column if not exists record_id bigserial unique;
alter table companies add column if not exists record_id bigserial unique;
alter table deals add column if not exists record_id bigserial unique;

insert into schema_migrations (filename) values ('003_owner_and_record_ids.sql') on conflict do nothing;
