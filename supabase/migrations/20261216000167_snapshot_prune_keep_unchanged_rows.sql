create or replace function public.dashboard_sync_prune(p_dashboard text, p_run bigint)
 returns integer
 language plpgsql
 security definer
 set search_path to ''
as $function$
begin
  -- A full run used to delete every row of the dashboard not stamped with this run (seen_run <> p_run). Since PR 127 a row that has not changed is not written again, so its seen_run is
  -- older and that delete would have removed every unchanged record. Records HubSpot no longer lists are removed by id during the pull (relist / drop_unseen), so nothing is deleted here.
  update public.dashboard_sync_state set last_full_at = now(), updated_at = now() where dashboard = p_dashboard;
  return 0;
end $function$;
