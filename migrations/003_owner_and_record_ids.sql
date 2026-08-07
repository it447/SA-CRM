-- Adds:
--  1. deals.owner_id - the salesperson/assignee for a deal, distinct from
--     created_by (who happened to create the record). Backfilled from
--     created_by so existing deals aren't left ownerless.
--  2. record_id on contacts/companies/deals - a short sequential number
--     (like HubSpot's record IDs) for humans to reference a record by,
--     alongside the uuid primary key everything else (FKs, URLs) still uses.

alter table deals add column owner_id uuid references users(id);
update deals set owner_id = created_by where owner_id is null;

alter table contacts add column record_id bigserial unique;
alter table companies add column record_id bigserial unique;
alter table deals add column record_id bigserial unique;
