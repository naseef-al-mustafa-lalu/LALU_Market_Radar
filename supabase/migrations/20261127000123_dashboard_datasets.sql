-- Dashboards tab: the datasets behind each embedded dashboard (first one: Sales performance, built from HubSpot).
-- One row per dataset, written by the dashboard sync with the service key (tools/publish_dashboard.py); read only by allowed users.
-- The data never lives in the repo or on GitHub Pages: the page fetches it here after sign-in.
create table if not exists public.dashboard_datasets (
  dashboard  text        not null,                       -- 'sales'
  name       text        not null,                       -- dataset id used by the dashboard code, e.g. 'deals_won'
  version    integer     not null default 1,             -- bumped on every write
  payload    jsonb       not null,
  updated_at timestamptz not null default now(),
  primary key (dashboard, name)
);
alter table public.dashboard_datasets enable row level security;
drop policy if exists read_dashboard_datasets on public.dashboard_datasets;
create policy read_dashboard_datasets on public.dashboard_datasets for select to authenticated using ((select private.is_allowed()));
comment on table public.dashboard_datasets is 'Datasets for the Dashboards tab. RLS: allowed users read; only the service key writes (sync).';

-- freshness for the Dashboards menu without downloading every payload
create or replace function public.dashboard_status()
returns table (dashboard text, datasets bigint, updated_at timestamptz)
language sql stable security invoker as $$
  select dashboard, count(*), max(updated_at) from public.dashboard_datasets group by dashboard
$$;
grant execute on function public.dashboard_status() to authenticated;
