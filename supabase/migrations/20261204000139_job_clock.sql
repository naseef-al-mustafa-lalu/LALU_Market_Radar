-- One clock for every scheduled Atlas job, in the database. GitHub's own schedule fires late, rarely or not at all (the hourly Apollo job ran 12 times in 7 days, the daily
-- HubSpot sync up to 13 hours late and once not at all), so every 5 minutes pg_cron calls the job-clock function; it starts each job whose slot has come and whose last start is older
-- than that slot (a missed slot is caught up for `catchup_hours`, never started twice). The dashboard sync and the NeverBounce check keep their own clocks.
create table if not exists public.scheduled_jobs (
  name          text primary key,
  workflow      text not null,                                  -- the workflow file started with workflow_dispatch on main
  kind          text not null check (kind in ('daily', 'weekly', 'interval')),
  at_utc        time,                                           -- daily / weekly: the time of day (UTC)
  weekday       smallint check (weekday between 1 and 7),       -- weekly: ISO weekday, 1 = Monday
  every_minutes integer,                                        -- interval: minutes since the last start
  catchup_hours integer not null default 6,                     -- how long after a missed slot the job is still started
  enabled       boolean not null default true,
  last_dispatch timestamptz,
  updated_at    timestamptz not null default now()
);
alter table public.scheduled_jobs enable row level security;   -- read and written only by the clock (service role)

insert into public.scheduled_jobs (name, workflow, kind, at_utc, weekday, every_minutes, catchup_hours) values
  ('pipeline',              'pipeline.yml',              'daily',    '07:30', null, null, 6),
  ('hubspot',               'hubspot.yml',               'daily',    '08:30', null, null, 6),
  ('apollo',                'apollo.yml',                'interval', null,    null, 60,   0),
  ('patients',              'patients.yml',              'weekly',   '09:00', 1,    null, 24),
  ('archive-workflow-logs', 'archive-workflow-logs.yml', 'daily',    '02:40', null, null, 12)
on conflict (name) do nothing;

create or replace function public.due_jobs(p_now timestamptz default now()) returns setof text language sql stable security definer set search_path = '' as $$
  select j.name from public.scheduled_jobs j
  where j.enabled and (
    (j.kind = 'interval' and (j.last_dispatch is null or p_now - j.last_dispatch >= make_interval(mins => j.every_minutes)))
    or (j.kind in ('daily', 'weekly') and exists (
      select 1 from generate_series(0, 1) d,
        lateral (select (((p_now at time zone 'UTC')::date - d + j.at_utc) at time zone 'UTC') as slot) s
      where s.slot <= p_now and s.slot > p_now - make_interval(hours => j.catchup_hours)
        and (j.kind = 'daily' or extract(isodow from (s.slot at time zone 'UTC'))::integer = j.weekday)
        and (j.last_dispatch is null or j.last_dispatch < s.slot))))
  order by j.name $$;
revoke all on function public.due_jobs(timestamptz) from public, anon, authenticated;
grant execute on function public.due_jobs(timestamptz) to service_role;

select cron.unschedule('job-clock') where exists (select 1 from cron.job where jobname = 'job-clock');
select cron.schedule('job-clock', '*/5 * * * *', $job$ select net.http_post(url := 'https://qvdnpvouqecfsinsvvwf.supabase.co/functions/v1/job-clock', headers := '{"Content-Type": "application/json"}'::jsonb, body := '{}'::jsonb) $job$);
