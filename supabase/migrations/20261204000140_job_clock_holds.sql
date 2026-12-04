-- Jobs that use the same HubSpot portal must not run at once (they share its rate limit; a 429 failed a dashboard sync while the HubSpot sync was running).
-- `holds_off` lists the workflows that must have no queued or running run before this job is started; the clock leaves the job due and tries again 5 minutes later.
-- The dashboard sync's own clock (function dashboard-sync-trigger) holds off while the HubSpot sync runs. Times stay apart: dashboard sync 07:00 on weekdays (Atlas > Admin), HubSpot sync 08:30.
alter table public.scheduled_jobs add column if not exists holds_off text[] not null default '{}';
update public.scheduled_jobs set holds_off = array['dashboard-sync.yml'] where name in ('hubspot', 'apollo');
