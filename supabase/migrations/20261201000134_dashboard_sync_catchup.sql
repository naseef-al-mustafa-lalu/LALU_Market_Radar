-- GitHub fires scheduled workflows late, early or only a few times a day, so "is this exact hour chosen" missed the slot.
-- Now: has a chosen slot (UK day and hour) begun in the last 6 hours without a run started since it? Then the sync is due, whenever any trigger asks.
create or replace function public.dashboard_sync_due(p_now timestamptz default now()) returns boolean language sql stable security definer set search_path = '' as $$
  with s as (select value as v from public.app_flags where key = 'dashboard_sync_schedule' and coalesce((value ->> 'enabled')::boolean, false)),
       slots as (
         select (t at time zone 'Europe/London') as slot_start
         from s, generate_series(0, 5) k,
              lateral (select date_trunc('hour', p_now at time zone 'Europe/London') - make_interval(hours => k) as t) x
         where (s.v -> 'days') @> to_jsonb(extract(isodow from x.t)::integer)
           and (s.v -> 'hours') @> to_jsonb(extract(hour from x.t)::integer))
  select exists (select 1 from slots sl where not exists (
           select 1 from public.dashboard_sync_runs r where r.dashboard = 'sales' and r.started_at >= sl.slot_start)) $$;
revoke all on function public.dashboard_sync_due(timestamptz) from public, anon;
grant execute on function public.dashboard_sync_due(timestamptz) to service_role;
