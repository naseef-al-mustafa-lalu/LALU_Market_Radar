-- Freemium conversion: the priority group of each practice is set by the Google sheet "Subscription Migration Priority" (the outreach sequences are built on its cohorts).
-- This table holds the sheet's list (practice ODS code and its group). The Customer Success sync uses it instead of working the group out; a practice not on it falls back to the sync's own working.
create table if not exists public.cs_conversion_cohorts (
  ods_code text primary key,
  sheet_name text not null,
  tier_no smallint not null check (tier_no between 1 and 6),
  loaded_at timestamptz not null default now(),
  loaded_from text not null default 'Subscription Migration Priority'
);
alter table public.cs_conversion_cohorts enable row level security;
revoke all on public.cs_conversion_cohorts from anon, authenticated;
comment on table public.cs_conversion_cohorts is 'Priority group (1 to 6) of each freemium practice as set by the Google sheet. Read by the CS sync with the service key.';
