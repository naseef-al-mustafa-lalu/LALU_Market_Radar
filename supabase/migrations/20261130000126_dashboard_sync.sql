-- Dashboard sync (scheduled job, ops/n8n or GitHub Actions by the switch in public.job_runner): the state it keeps between runs.
-- Daily it pulls only what changed in HubSpot since the last cut; every Monday (UK time) it does a FULL sync that rebuilds the
-- snapshot from scratch and drops records HubSpot no longer has (deleted or merged), so the figures cannot creep.
-- Written only with the service key (the job); the team can read the run history.

-- One row per dashboard: where the last run got to, and when the last full sync was
create table if not exists public.dashboard_sync_state (
  dashboard        text primary key,                         -- 'sales'
  last_cut         timestamptz,                              -- changes since this time are pulled on the next daily run
  last_full_at     timestamptz,                              -- the last completed full sync
  full_sync_dow    smallint not null default 1 check (full_sync_dow between 0 and 6),   -- 1 = Monday (UK)
  full_max_days    smallint not null default 7 check (full_max_days between 1 and 31),  -- a full sync is forced when the last one is older
  updated_at       timestamptz not null default now()
);
insert into public.dashboard_sync_state (dashboard) values ('sales') on conflict do nothing;

-- The snapshot the datasets are built from: one row per HubSpot record the dashboard uses
create table if not exists public.dashboard_sync_snapshot (
  dashboard    text        not null,
  kind         text        not null check (kind in ('contact', 'lead', 'deal', 'company', 'service')),
  id           text        not null,                         -- HubSpot record id
  props        jsonb       not null,                         -- the properties the dashboard uses, as HubSpot returned them
  modified_at  timestamptz,                                  -- HubSpot's last modified date
  seen_run     bigint,                                       -- the run that last saw the record (a full sync removes rows it did not see)
  updated_at   timestamptz not null default now(),
  primary key (dashboard, kind, id)
);
create index if not exists dashboard_sync_snapshot_kind on public.dashboard_sync_snapshot (dashboard, kind, modified_at);

-- One row per run: what it did, the checks and the report
create table if not exists public.dashboard_sync_runs (
  id             bigserial primary key,
  dashboard      text        not null,
  mode           text        not null check (mode in ('changes', 'full')),
  status         text        not null default 'running' check (status in ('running', 'ok', 'checks_failed', 'failed')),
  started_at     timestamptz not null default now(),
  finished_at    timestamptz,
  cut_from       timestamptz,                                -- changes pulled since (daily runs)
  records        jsonb,                                      -- counts pulled, added, changed and removed by kind
  checks_total   integer,
  checks_agree   integer,
  checks         jsonb,                                      -- each reconciliation check: name, HubSpot value, dashboard value
  datasets       jsonb,                                      -- datasets written, with their new versions
  report         text,                                       -- the run report as posted to Slack
  error          text
);
create index if not exists dashboard_sync_runs_recent on public.dashboard_sync_runs (dashboard, started_at desc);

alter table public.dashboard_sync_state    enable row level security;   -- no policies: the job writes with the service key,
alter table public.dashboard_sync_snapshot enable row level security;   -- and the team reads only through the functions below
alter table public.dashboard_sync_runs     enable row level security;

-- Which kind of run is due today: 'full' on the full-sync weekday (UK), when the last full sync is too old, or when there is no snapshot yet
create or replace function public.dashboard_sync_mode(p_dashboard text default 'sales', p_now timestamptz default now())
returns text language sql stable security definer set search_path = '' as $$
  select case
    when s.dashboard is null or s.last_full_at is null then 'full'
    when extract(dow from (p_now at time zone 'Europe/London')) = s.full_sync_dow then 'full'
    when s.last_full_at < p_now - make_interval(days => s.full_max_days) then 'full'
    when not exists (select 1 from public.dashboard_sync_snapshot x where x.dashboard = p_dashboard) then 'full'
    else 'changes' end
  from (select 1) one left join public.dashboard_sync_state s on s.dashboard = p_dashboard
$$;

-- After a successful FULL run: drop snapshot rows that run did not see (deleted or merged in HubSpot)
create or replace function public.dashboard_sync_prune(p_dashboard text, p_run bigint)
returns integer language plpgsql security definer set search_path = '' as $$
declare n integer;
begin
  delete from public.dashboard_sync_snapshot where dashboard = p_dashboard and (seen_run is null or seen_run <> p_run);
  get diagnostics n = row_count;
  update public.dashboard_sync_state set last_full_at = now(), updated_at = now() where dashboard = p_dashboard;
  return n;
end $$;

-- Run history for the team (Admin › Dashboards and syncs): no snapshot data, just what each run did
create or replace function public.dashboard_sync_recent(p_dashboard text default 'sales', p_limit integer default 30)
returns table (id bigint, mode text, status text, started_at timestamptz, finished_at timestamptz, records jsonb, checks_total integer, checks_agree integer, report text, error text)
language sql stable security definer set search_path = '' as $$
  select r.id, r.mode, r.status, r.started_at, r.finished_at, r.records, r.checks_total, r.checks_agree, r.report, r.error
  from public.dashboard_sync_runs r
  where r.dashboard = p_dashboard and private.is_allowed()
  order by r.started_at desc limit least(greatest(p_limit, 1), 200)
$$;

revoke all on function public.dashboard_sync_mode(text, timestamptz), public.dashboard_sync_prune(text, bigint), public.dashboard_sync_recent(text, integer) from public, anon;
grant execute on function public.dashboard_sync_recent(text, integer) to authenticated;
grant execute on function public.dashboard_sync_mode(text, timestamptz), public.dashboard_sync_prune(text, bigint) to service_role;
