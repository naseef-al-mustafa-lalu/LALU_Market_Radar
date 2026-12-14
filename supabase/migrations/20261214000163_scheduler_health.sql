-- Atlas > Admin > Dashboards and syncs shows a warning when the scheduler is not starting jobs.
-- The database clock (pg_cron neverbounce-clock) calls the neverbounce-clock function every 5 minutes; pg_net keeps each call's answer for about 6 hours.
-- This reads those answers: when the last call that worked, and the last error text (for example GitHub refusing an expired token), so the page can say so.
create or replace function public.scheduler_health() returns jsonb language plpgsql stable security definer set search_path = '' as $$
declare r jsonb;
begin
  if not coalesce((select private.is_allowed()), false) then return null; end if;
  select jsonb_build_object(
    'last_call', max(created),
    'last_ok', max(created) filter (where status_code between 200 and 299),
    'last_error', (array_agg(left(coalesce(content, ''), 300) order by created desc) filter (where status_code >= 400))[1])
  into r
  from net._http_response
  where created > now() - interval '6 hours' and (content like '{"started"%' or content like '{"due"%' or status_code is null);
  return coalesce(r, '{}'::jsonb);
end $$;
revoke all on function public.scheduler_health() from public, anon;
grant execute on function public.scheduler_health() to authenticated;
