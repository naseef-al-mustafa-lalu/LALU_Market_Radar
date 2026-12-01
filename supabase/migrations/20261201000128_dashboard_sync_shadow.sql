-- Phase 2 (automatic dashboard sync): the job starts in shadow mode, writing dashboard 'sales_shadow' and never 'sales' until every test passes.
-- 'sales_shadow' needs its own row in public.dashboards (dashboard data is read through private.can_read_dashboard) and its own sync state.
-- Same team as Sales performance, so the Commercial team and admins can open it to compare. Re-runnable.
insert into public.dashboards (id, business, team, title)
  values ('sales_shadow', 'care', 'commercial', 'Sales performance (shadow)') on conflict (id) do nothing;
insert into public.dashboard_sync_state (dashboard) values ('sales_shadow') on conflict do nothing;
