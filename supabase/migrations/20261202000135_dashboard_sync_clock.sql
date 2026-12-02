-- The dashboard sync's clock lives in the database, not in GitHub's schedule (which fires late, rarely or not at all).
-- Every 5 minutes pg_cron calls the dashboard-sync-trigger function; it starts the sync when dashboard_sync_due says a chosen slot has begun without a run.
create extension if not exists pg_cron;
create extension if not exists pg_net;

-- due: a chosen UK slot began in the last 6 hours with no run started since, and no dispatch in the last 20 minutes (a queued run has not recorded itself yet)
create or replace function public.dashboard_sync_due(p_now timestamptz default now()) returns boolean language sql stable security definer set search_path = '' as $$
  with s as (select value as v from public.app_flags where key = 'dashboard_sync_schedule' and coalesce((value ->> 'enabled')::boolean, false)),
       slots as (
         select (t at time zone 'Europe/London') as slot_start
         from s, generate_series(0, 5) k,
              lateral (select date_trunc('hour', p_now at time zone 'Europe/London') - make_interval(hours => k) as t) x
         where (s.v -> 'days') @> to_jsonb(extract(isodow from x.t)::integer)
           and (s.v -> 'hours') @> to_jsonb(extract(hour from x.t)::integer))
  select exists (select 1 from slots sl where not exists (
           select 1 from public.dashboard_sync_runs r where r.dashboard = 'sales' and r.started_at >= sl.slot_start))
     and not exists (select 1 from public.app_flags f where f.key = 'dashboard_sync_dispatched' and (f.value ->> 'at')::timestamptz > p_now - interval '20 minutes') $$;
revoke all on function public.dashboard_sync_due(timestamptz) from public, anon;
grant execute on function public.dashboard_sync_due(timestamptz) to service_role;

select cron.unschedule('dashboard-sync-clock') where exists (select 1 from cron.job where jobname = 'dashboard-sync-clock');
select cron.schedule('dashboard-sync-clock', '*/5 * * * *', $job$ select net.http_post(url := 'https://qvdnpvouqecfsinsvvwf.supabase.co/functions/v1/dashboard-sync-trigger', headers := '{"Content-Type": "application/json"}'::jsonb, body := '{}'::jsonb) $job$);
