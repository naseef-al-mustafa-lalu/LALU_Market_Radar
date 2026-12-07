-- Queue for the one-off HubSpot duplicate-contact clean-up (merges, company links, junk job titles).
-- Holds HubSpot ids only (no names); rows are loaded by hand, never from the repo. Only the service role reads it.
create table if not exists public.contact_cleanup_actions (
  id bigserial primary key,
  row_group text not null,
  step int not null default 1,
  action text not null check (action in ('merge','set_primary_company','add_company','remove_company','clear_jobtitle')),
  contact_id text not null,
  other_id text,
  company_id text,
  result text,
  detail text,
  done_at timestamptz
);
alter table public.contact_cleanup_actions enable row level security;
create index if not exists contact_cleanup_actions_group on public.contact_cleanup_actions (row_group, step);
