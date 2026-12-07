-- Re-engagement rules (spec 30 Nov, updated 7 Dec 2026). Atlas decides a contact's re-engagement state from HubSpot's Re-engage fields:
--   Re-engage stage lead (date in the future = held back, date reached = due), a returned lead (Due, "With owner since"), a Disqualified lead (fallback),
--   or a lost deal (mapped reason + interval). Every candidate lands in one of: due, held, needs_reason, excluded.
-- Returned leads stay out of Eligible, audiences and exports until the app flag reengage_returned_in_audience is true (default false).
-- The paused flag (reengage_paused, migration 131) stays on until go-live, so nothing is contactable from the Re-engagement view yet.

alter table public.contact_hubspot
  add column if not exists hs_re_stage text,        -- 're' = a lead in a Re-engage stage; 'ret' = a lead that came back (returned date set); null = neither
  add column if not exists hs_re_reason text,       -- Re-engage Reason (reengage_reason) of the deciding lead
  add column if not exists hs_re_date date,         -- latest Re-engage Date across the contact's Re-engage leads (no lead is contacted early)
  add column if not exists hs_re_returned date,     -- latest Re-engage returned date
  add column if not exists hs_re_excl boolean;      -- any lead of the contact is Excluded (Not a Good Fit, Unsubscribed, Churned Customer, Engaged With Another Contact, Practice Closed/Merged)

insert into public.app_flags (key, value) values ('reengage_returned_in_audience', 'false'::jsonb) on conflict (key) do nothing;

create or replace function public.apply_reengage_state(items jsonb) returns integer
language plpgsql security definer set search_path = '' as $$
declare n integer;
begin
  update public.contact_hubspot h set hs_re_stage = i.hs_re_stage, hs_re_reason = i.hs_re_reason, hs_re_date = i.hs_re_date, hs_re_returned = i.hs_re_returned, hs_re_excl = coalesce(i.hs_re_excl, false)
  from jsonb_to_recordset(items) as i(contact_urn bigint, hs_re_stage text, hs_re_reason text, hs_re_date date, hs_re_returned date, hs_re_excl boolean)
  where h.contact_urn = i.contact_urn;
  get diagnostics n = row_count;
  return n;
end $$;
revoke all on function public.apply_reengage_state(jsonb) from public, anon, authenticated;
grant execute on function public.apply_reengage_state(jsonb) to service_role;

-- HubSpot's internal disqualification names to the labels used everywhere else (labels pass through; No Email is treated as Stale Contact).
create or replace function private.re_label(v text) returns text language sql immutable set search_path = '' as $$
  select case v when 'BAD_TIMING' then 'Bad Timing' when 'BUDGET_CONSTRAINTS' then 'Budget Constraints' when 'NO_DECISION_MAKING_POWER' then 'No Decision-making Power'
    when 'COMPETITOR_PREFERENCE' then 'Competitor Preference' when 'NOT_A_GOOD_FIT' then 'Not a Good Fit' when 'NO_INTEREST' then 'No Interest'
    when 'PRIOR_NEGATIVE_EXPERIENCE' then 'Prior Negative Experience' when 'TECHNICAL_LIMITATIONS' then 'Technical Limitations' when 'No Email' then 'Stale Contact'
    else nullif(v, '') end $$;

-- The state of one contact. Interval days: Bad Timing 91, No Response / Ghosted 91, No Interest 182, Technical Limitations 182,
-- Competitor Preference 364, Prior Negative Experience 364, No Decision-making Power 14, Stale Contact 14; Budget Constraints = the next 1 April; no date later than today + 364 days.
create or replace function private.re_state(i_stage text, i_date date, i_returned date, i_reason text, i_excl boolean, dq text, dq_note text, dq_at timestamptz, lost text, lost_at timestamptz, ret_on boolean)
returns table (re_state text, re_kind text, re_label text, re_reason text, re_src text, re_due date, re_returned boolean, re_check boolean)
language plpgsql stable set search_path = '' as $$
declare r text; d date; lr text; lbl text; closed date; days int; useLost boolean; fmt constant text := 'FMDD Mon YYYY';
begin
  re_check := coalesce(dq_note, '') ilike '%Mass move - Old, Cold leads%';
  re_returned := false; re_src := null; re_due := null; re_reason := null;
  if coalesce(i_excl, false) then
    re_state := 'excluded'; re_kind := 'excluded'; re_label := 'Excluded'; return next; return;
  end if;
  if i_stage = 're' then
    r := private.re_label(i_reason); re_reason := r; re_src := 'Lead'; re_due := i_date;
    if r is null then re_state := 'needs_reason'; re_kind := 'needs_reason'; re_label := 'Needs reason';
    elsif i_date is null then re_state := 'held'; re_kind := 'awaiting'; re_label := 'Awaiting re-engage date';
    elsif i_date > current_date then re_state := 'held'; re_kind := 'not_due'; re_label := 'Not due until ' || to_char(i_date, fmt);
    else re_state := 'due'; re_kind := 'due'; re_label := 'Due'; end if;
    return next; return;
  end if;
  if i_stage = 'ret' then
    re_state := 'due'; re_kind := 'due'; re_returned := true; re_src := 'Lead'; re_reason := private.re_label(i_reason); re_due := i_returned;
    re_label := 'With owner since ' || coalesce(to_char(i_returned, fmt), '(date not recorded)');
    if not coalesce(ret_on, false) then re_kind := 'returned'; end if;
    return next; return;
  end if;
  -- no Re-engage fields: the Disqualification Reason (a lead not yet moved) or the latest lost deal, whichever is newer
  useLost := nullif(lost, '') is not null and (nullif(dq, '') is null or dq_at is null or lost_at > dq_at);
  if useLost then
    re_src := 'Deal';
    r := case lost when 'No Budget / Too Expensive' then 'Budget Constraints' when 'Selected Competitor' then 'Competitor Preference' when 'Timing / Project Delayed' then 'Bad Timing'
         when 'Lost Stakeholder Buy-In' then 'No Interest' when 'Other External Factors' then 'Bad Timing' end;   -- Sales Process Issue, Poor Fit / Missing Requirements, No Decision / Chose to Do Nothing and no reason: Needs reason
    if r is null or lost_at is null then
      re_state := 'needs_reason'; re_kind := 'needs_reason'; re_label := 'Needs reason'; re_reason := r; return next; return;
    end if;
    re_reason := r; closed := lost_at::date;
    if r = 'Budget Constraints' then d := make_date(extract(year from closed)::int + (case when closed >= make_date(extract(year from closed)::int, 4, 1) then 1 else 0 end), 4, 1);
    else days := case r when 'Bad Timing' then 91 when 'No Interest' then 182 when 'Competitor Preference' then 364 end; d := closed + days; end if;
    d := least(greatest(d, current_date), current_date + 364); re_due := d;
    if d > current_date then re_state := 'held'; re_kind := 'not_due'; re_label := 'Not due until ' || to_char(d, fmt);
    else re_state := 'due'; re_kind := 'due'; re_label := 'Due'; end if;
    return next; return;
  end if;
  r := private.re_label(dq); re_src := 'Lead'; re_reason := r;
  if r in ('Not a Good Fit', 'Unsubscribed', 'Churned Customer', 'Engaged With Another Contact at Practice', 'Practice Closed/Merged') then
    re_state := 'excluded'; re_kind := 'excluded'; re_label := 'Excluded';
  elsif r is null or r in ('Other', 'No reason recorded') then
    re_state := 'needs_reason'; re_kind := 'needs_reason'; re_label := 'Needs reason';
  else   -- disqualified with a re-engage-type reason, not yet moved: HubSpot sets the date at switch-over
    re_state := 'held'; re_kind := 'awaiting'; re_label := 'Awaiting re-engage date';
  end if;
  return next;
end $$;
grant execute on function private.re_label(text) to authenticated, service_role;
grant execute on function private.re_state(text, date, date, text, boolean, text, text, timestamptz, text, timestamptz, boolean) to authenticated, service_role;

-- contacts_query: the Re-engagement view reads private.re_state. Every column the state adds is on each row (re_state, re_kind, re_label, re_reason, re_src, re_due, re_returned, re_check, re_target).
create or replace function public.contacts_query(p_f jsonb default '{}'::jsonb, p_mode text default 'standard'::text, p_what text default 'rows'::text, p_limit integer default 100, p_offset integer default 0)
returns jsonb language sql stable set search_path = '' as $f$
  with rules as materialized (select coalesce((select value from public.app_flags where key = 'contact_rules'), '{}'::jsonb) as r),
  pause as materialized (select coalesce((select value = 'true'::jsonb from public.app_flags where key = 'reengage_paused'), false) as paused),
  sw as materialized (select coalesce((select value = 'true'::jsonb from public.app_flags where key = 'reengage_returned_in_audience'), false) as ret_on),
  cand0 as materialized (
    select c.*, p.practice_name as p_name, p.postcode as p_post, p.country as p_country,
      s.section as st_section, s.excluded as st_excluded, s.role_id as st_role,
      h2.hs_re_stage, h2.hs_re_excl, rs.re_state, rs.re_kind, rs.re_label, rs.re_reason, rs.re_src, rs.re_due, rs.re_returned, rs.re_check,
      case when p_mode = 'reengage' then array_remove(array_remove(array_remove(s.reasons, 'lifecycle'), 'disqualified'), 'closed_lost') || case when (select paused from pause) then array['paused'] else array[]::text[] end else s.reasons end as st_reasons,
      case when p_mode = 'reengage' and (select paused from pause) and s.status <> 'excluded' then 'suppressed' when p_mode = 'reengage' and s.status = 'suppressed' and cardinality(array_remove(array_remove(array_remove(s.reasons, 'lifecycle'), 'disqualified'), 'closed_lost')) = 0 then 'eligible' else s.status end as st_status
    from public.contacts_full c
    join public.contact_status s using (contact_urn)
    left join public.gp_practices p on p.ods_code = c.ods_code
    left join public.contact_hubspot h2 on h2.contact_urn = c.contact_urn
    left join lateral (select * from private.re_state(h2.hs_re_stage, h2.hs_re_date, h2.hs_re_returned, h2.hs_re_reason, h2.hs_re_excl, c.hs_dq_reason, c.hs_dq_note, c.hs_dq_at, c.hs_lost_reason, c.hs_lost_at, (select ret_on from sw)) where p_mode = 'reengage') rs on true
    where p_mode <> 'reengage' or (
      (h2.hs_re_stage is not null
       or (nullif(c.hs_dq_reason, '') is not null and private.ct_dq_on((select r from rules), c.hs_dq_reason))
       or (nullif(c.hs_lost_reason, '') is not null and private.ct_dq_on((select r from rules), 'lost:' || c.hs_lost_reason)))
      and rs.re_state <> 'excluded'
      and not coalesce(p.hubspot_customer, false))),
  cand as materialized (
    select cand0.*,
      case when p_mode = 'reengage' then cand0.st_reasons || case cand0.re_kind when 'not_due' then array['re_not_due'] when 'awaiting' then array['re_awaiting'] when 'needs_reason' then array['re_needs_reason'] when 'returned' then array['re_returned'] else array[]::text[] end else cand0.st_reasons end as st_reasons2,
      case when p_mode = 'reengage' and cand0.st_status <> 'excluded' and cand0.re_kind <> 'due' then 'suppressed' else cand0.st_status end as st_status2
    from cand0),
  base as materialized (
    select * from cand
    where (nullif(p_f ->> 'section', '') is null or st_section = p_f ->> 'section')
      and (nullif(p_f ->> 'status', '') is null or st_status2 = p_f ->> 'status')
      and (nullif(p_f ->> 'role', '') is null or st_role = p_f ->> 'role')
      and (nullif(p_f ->> 'country', '') is null or p_country = p_f ->> 'country')
      and (nullif(p_f ->> 'source', '') is null or coalesce(source, 'oscar') = p_f ->> 'source')
      and (nullif(p_f ->> 'reason', '') is null or (p_f ->> 'reason') = any(st_reasons2))
      and (nullif(p_f ->> 'lifecycle', '') is null or hs_lifecycle = p_f ->> 'lifecycle')
      and (nullif(p_f ->> 'dq', '') is null or (case when jsonb_typeof(p_f -> 'dq') = 'array' then (hs_re_stage is not null or exists (select 1 from jsonb_array_elements_text(p_f -> 'dq') v where hs_dq_reason = v or hs_lost_reason = v or 'lost:' || hs_lost_reason = v or private.re_label(v) = re_reason)) when p_f ->> 'dq' = 'any' then (hs_re_stage is not null or nullif(hs_dq_reason, '') is not null or nullif(hs_lost_reason, '') is not null)
           else (hs_dq_reason = p_f ->> 'dq' or hs_lost_reason = p_f ->> 'dq' or 'lost:' || hs_lost_reason = p_f ->> 'dq' or private.re_label(p_f ->> 'dq') = re_reason) end))
      and (p_f -> 'exclude' is null or contact_urn not in (select jsonb_array_elements_text(p_f -> 'exclude')::bigint))
      and (p_f -> 'urns' is null or contact_urn in (select jsonb_array_elements_text(p_f -> 'urns')::bigint))
      and (nullif(btrim(coalesce(p_f ->> 'q', '')), '') is null or concat_ws(' ', first_name, last_name, full_name, email, job_title, title, ods_code, p_name, p_post) ilike '%' || replace(replace(btrim(p_f ->> 'q'), '%', '\%'), '_', '\_') || '%'))
  select jsonb_build_object(
    'paused', (select paused from pause), 'returned_in_audience', (select ret_on from sw), 'total', (select count(*) from base),
    'eligible', (select count(*) from base where st_status2 = 'eligible'),
    'suppressed', (select count(*) from base where st_status2 = 'suppressed'),
    'due', (select count(*) from base where case when p_mode = 'reengage' then re_state = 'due' else hs_reengage_date is not null and hs_reengage_date <= current_date end),
    'held_by', case when p_mode = 'reengage' then coalesce((select jsonb_object_agg(k, n) from (select case when re_kind in ('due', 'excluded') then 'suppressed' else re_kind end k, count(*) n from base where st_status2 <> 'eligible' group by 1) z), '{}'::jsonb) else '{}'::jsonb end,
    'reasons', case when p_mode = 'reengage' then coalesce((select jsonb_agg(distinct v) from (select unnest(array[nullif(hs_dq_reason, ''), nullif(hs_lost_reason, ''), re_reason]) v from cand) z where v is not null), '[]'::jsonb) else '[]'::jsonb end,
    'urns', case when p_what = 'ids' then coalesce((select jsonb_agg(contact_urn order by contact_urn) from base), '[]'::jsonb) else '[]'::jsonb end,
    'hubspot_ids', case when p_what = 'ids' then coalesce((select jsonb_agg(distinct hubspot_contact_id) from base where st_status2 = 'eligible' and hubspot_contact_id is not null), '[]'::jsonb) else '[]'::jsonb end,
    'ods', case when p_what = 'ids' then coalesce((select jsonb_agg(distinct ods_code) from base where st_status2 = 'eligible' and hubspot_contact_id is not null and ods_code is not null), '[]'::jsonb) else '[]'::jsonb end,
    'rows', case when p_what = 'rows' then coalesce((select jsonb_agg(to_jsonb(x) order by x.k, x.contact_urn)
      from (select b.*, (case when p_mode = 'reengage' then (case when b.re_state = 'due' then -2 else -1 end) else 0 end
        + case b.st_status2 when 'eligible' then 0 when 'suppressed' then 1 else 2 end + case when b.st_section = 'main' then 0 else 0.5 end) as k,
        (case when p_mode = 'reengage' and b.re_reason in ('Stale Contact', 'No Decision-making Power') then coalesce(
          (select jsonb_build_object('name', coalesce(nullif(btrim(concat_ws(' ', o.first_name, o.last_name)), ''), o.full_name), 'job_title', coalesce(o.job_title, o.title), 'email', o.email)
             from public.contacts_full o left join public.contact_hubspot oh on oh.contact_urn = o.contact_urn
             where o.ods_code = b.ods_code and o.contact_urn <> b.contact_urn and o.email is not null and coalesce(o.email_opt_out, false) = false and not coalesce(oh.hs_re_excl, false)
             order by o.is_primary desc nulls last, o.contact_urn limit 1), jsonb_build_object('none', true)) end) as re_target
        from base b order by k, b.contact_urn limit least(greatest(p_limit, 0), case when private.can_download() then 100000 else 2000 end) offset greatest(p_offset, 0)) x), '[]'::jsonb) else '[]'::jsonb end);
$f$;
