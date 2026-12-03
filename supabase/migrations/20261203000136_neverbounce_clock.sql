-- The NeverBounce check's clock lives in the database, not in GitHub's schedule (which fires late, rarely or not at all, and the check skips a start after 09:00 UK).
-- Every 5 minutes pg_cron calls the neverbounce-clock function; it starts the check when neverbounce_due says so.
-- due: checks are on, today (UK) is a day ticked in Settings (Monday = 0, as the job reads it), the UK time is 06:00 to 08:59, and no start has been recorded today.
create or replace function public.neverbounce_due(p_now timestamptz default now()) returns boolean language sql stable security definer set search_path = '' as $$
  with uk as (select p_now at time zone 'Europe/London' as t),
       s as (select coalesce(value, '{"enabled": true, "days": [0]}'::jsonb) as v from (select 1) x left join public.app_flags f on f.key = 'neverbounce_settings')
  select coalesce((select coalesce((v ->> 'enabled')::boolean, true) from s), true)
     and exists (select 1 from s, uk where (v -> 'days') @> to_jsonb((extract(isodow from uk.t)::integer - 1))
                                        and extract(hour from uk.t) >= 6 and extract(hour from uk.t) < 9)
     and not exists (select 1 from public.app_flags f, uk where f.key = 'neverbounce_dispatched' and ((f.value ->> 'at')::timestamptz at time zone 'Europe/London')::date = uk.t::date) $$;
revoke all on function public.neverbounce_due(timestamptz) from public, anon;
grant execute on function public.neverbounce_due(timestamptz) to service_role;

select cron.unschedule('neverbounce-clock') where exists (select 1 from cron.job where jobname = 'neverbounce-clock');
select cron.schedule('neverbounce-clock', '*/5 * * * *', $job$ select net.http_post(url := 'https://qvdnpvouqecfsinsvvwf.supabase.co/functions/v1/neverbounce-clock', headers := '{"Content-Type": "application/json"}'::jsonb, body := '{}'::jsonb) $job$);
