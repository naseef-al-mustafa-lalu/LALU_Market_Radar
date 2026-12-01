-- When the dashboard sync runs: days of the week and hours of the day (UK time), set in Admin > Dashboards and syncs.
-- GitHub's own schedule is fixed in the workflow file, so the workflow wakes every hour and asks dashboard_sync_due whether this hour is one the team chose; if not it stands down.
insert into public.app_flags (key, value) values ('dashboard_sync_schedule', '{"enabled": true, "days": [1, 2, 3, 4, 5, 6, 7], "hours": [7]}'::jsonb) on conflict (key) do nothing;   -- days: 1 Monday to 7 Sunday; hours: 0 to 23, UK time

create or replace function public.dashboard_sync_schedule() returns jsonb language sql stable security definer set search_path = '' as $$
  select coalesce(value, '{}'::jsonb) || jsonb_build_object('can_change', private.is_admin()) from public.app_flags where key = 'dashboard_sync_schedule' and private.is_allowed() $$;

create or replace function public.set_dashboard_sync_schedule(p_enabled boolean, p_days integer[], p_hours integer[]) returns void language plpgsql security definer set search_path = '' as $$
begin
  if not private.is_admin() then raise exception 'admins only'; end if;
  if exists (select 1 from unnest(coalesce(p_days, '{}'::integer[])) d where d not between 1 and 7) or exists (select 1 from unnest(coalesce(p_hours, '{}'::integer[])) h where h not between 0 and 23) then raise exception 'days are 1 to 7 and hours are 0 to 23'; end if;
  if p_enabled and (cardinality(coalesce(p_days, '{}'::integer[])) = 0 or cardinality(coalesce(p_hours, '{}'::integer[])) = 0) then raise exception 'choose at least one day and one hour'; end if;
  insert into public.app_flags (key, value) values ('dashboard_sync_schedule', jsonb_build_object('enabled', p_enabled,
      'days', coalesce((select jsonb_agg(d order by d) from (select distinct d from unnest(coalesce(p_days, '{}'::integer[])) d) x), '[]'::jsonb),
      'hours', coalesce((select jsonb_agg(h order by h) from (select distinct h from unnest(coalesce(p_hours, '{}'::integer[])) h) x), '[]'::jsonb),
      'updated_by', private.me(), 'updated_at', now()))
    on conflict (key) do update set value = excluded.value;
end $$;

-- the workflow asks this each hour: is this UK day and hour one the team chose, and has the sync not already started in this hour?
create or replace function public.dashboard_sync_due(p_now timestamptz default now()) returns boolean language sql stable security definer set search_path = '' as $$
  with s as (select value as v from public.app_flags where key = 'dashboard_sync_schedule'),
       uk as (select p_now at time zone 'Europe/London' as t)
  select coalesce((select coalesce((v ->> 'enabled')::boolean, false) and (v -> 'days') @> to_jsonb(extract(isodow from (select t from uk))::integer) and (v -> 'hours') @> to_jsonb(extract(hour from (select t from uk))::integer) from s), false)
    and not exists (select 1 from public.dashboard_sync_runs r where r.dashboard = 'sales' and r.status in ('ok', 'checks_failed', 'running') and date_trunc('hour', r.started_at at time zone 'Europe/London') = date_trunc('hour', (select t from uk))) $$;

revoke all on function public.dashboard_sync_schedule(), public.set_dashboard_sync_schedule(boolean, integer[], integer[]), public.dashboard_sync_due(timestamptz) from public, anon;
grant execute on function public.dashboard_sync_schedule(), public.set_dashboard_sync_schedule(boolean, integer[], integer[]) to authenticated;
grant execute on function public.dashboard_sync_due(timestamptz) to service_role;
