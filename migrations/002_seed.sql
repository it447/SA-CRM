-- Default pipeline + stages so deals have somewhere to live immediately.
-- Safe to run once; guarded so re-running doesn't create duplicates.

create table if not exists schema_migrations (
  filename   text primary key,
  applied_at timestamptz not null default now()
);

insert into pipelines (id, name, is_default)
select gen_random_uuid(), 'Sales Pipeline', true
where not exists (select 1 from pipelines where is_default = true);

insert into pipeline_stages (id, pipeline_id, name, display_order, is_won, is_lost)
select gen_random_uuid(), p.id, s.name, s.display_order, s.is_won, s.is_lost
from pipelines p
cross join (values
  ('New', 0, false, false),
  ('Qualified', 1, false, false),
  ('Proposal', 2, false, false),
  ('Negotiation', 3, false, false),
  ('Won', 4, true, false),
  ('Lost', 5, false, true)
) as s(name, display_order, is_won, is_lost)
where p.is_default = true
  and not exists (select 1 from pipeline_stages where pipeline_id = p.id);

insert into schema_migrations (filename) values ('002_seed.sql') on conflict do nothing;
