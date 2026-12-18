-- Dashboard syncs: the Monday full rebuild runs once. Before, every run on a Monday was full (three scheduled runs, plus retries), because the Monday rule had no "already done today" test.
-- Now a Monday is full only when the last full run was before today (UK time); a failed full run does not set last_full_at, so its retry is full again. Everything else is unchanged:
-- full when there is no state or no full run yet, when the last full run is older than full_max_days, or when there is no snapshot; otherwise changes.
create or replace function public.dashboard_sync_mode(p_dashboard text default 'sales', p_now timestamptz default now())
 returns text
 language sql
 stable security definer
 set search_path to ''
as $function$
  select case
    when s.dashboard is null or s.last_full_at is null then 'full'
    when extract(dow from (p_now at time zone 'Europe/London')) = s.full_sync_dow
         and s.last_full_at < (date_trunc('day', p_now at time zone 'Europe/London') at time zone 'Europe/London') then 'full'
    when s.last_full_at < p_now - make_interval(days => s.full_max_days) then 'full'
    when not exists (select 1 from public.dashboard_sync_snapshot x where x.dashboard = p_dashboard) then 'full'
    else 'changes' end
  from (select 1) one left join public.dashboard_sync_state s on s.dashboard = p_dashboard
$function$;
