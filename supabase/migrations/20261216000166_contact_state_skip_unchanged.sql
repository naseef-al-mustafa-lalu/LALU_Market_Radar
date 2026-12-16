-- apply_contact_state() upserted every synced contact on every run and apply_reengage_state() updated every contact on every run (contact_hubspot: 1.7 million updates for 57,000 inserts).
-- A row is now written only when a value changed; hs_state_at ("synced at") is refreshed at most daily.
create or replace function public.apply_contact_state(items jsonb)
 returns integer
 language sql
 security definer
 set search_path to ''
as $function$
  with u as (
    insert into public.contact_hubspot (contact_urn, hs_lifecycle, hs_in_sequence, hs_bounced, hs_bounce_reason, hs_last_sent, hs_mkt_optout, hs_optout_all, hs_owner, hs_neverbounce, hs_dq_reason, hs_state_at, hs_dq_note, hs_dq_at, hs_reengage_date, hs_seq_id, hs_seq_enrolled_at, hs_seq_ended_at, hs_seq_exit, hs_lost_reason, hs_lost_at, hs_lost_deal, hs_lost_kind, hs_bounce_count, hs_lead_unqualified, hs_lead_reengage)
    select i.contact_urn, i.hs_lifecycle, i.hs_in_sequence, i.hs_bounced, i.hs_bounce_reason, i.hs_last_sent, i.hs_mkt_optout, i.hs_optout_all, i.hs_owner, i.hs_neverbounce, i.hs_dq_reason, i.hs_state_at, i.hs_dq_note, i.hs_dq_at, i.hs_reengage_date, i.hs_seq_id, i.hs_seq_enrolled_at, i.hs_seq_ended_at, i.hs_seq_exit, i.hs_lost_reason, i.hs_lost_at, i.hs_lost_deal, i.hs_lost_kind, i.hs_bounce_count, i.hs_lead_unqualified, i.hs_lead_reengage
    from jsonb_to_recordset(coalesce(items, '[]'::jsonb)) as i(contact_urn bigint, hs_lifecycle text, hs_in_sequence boolean, hs_bounced boolean, hs_bounce_reason text, hs_last_sent timestamptz, hs_mkt_optout boolean, hs_optout_all boolean, hs_owner text, hs_neverbounce text, hs_state_at timestamptz, hs_dq_reason text, hs_dq_note text, hs_dq_at timestamptz, hs_reengage_date date, hs_seq_id text, hs_seq_enrolled_at timestamptz, hs_seq_ended_at timestamptz, hs_seq_exit text, hs_lost_reason text, hs_lost_at timestamptz, hs_lost_deal text, hs_lost_kind text, hs_bounce_count integer, hs_lead_unqualified boolean, hs_lead_reengage boolean)
    where exists (select 1 from public.contacts c where c.contact_urn = i.contact_urn)
    on conflict (contact_urn) do update set hs_lifecycle = excluded.hs_lifecycle, hs_in_sequence = excluded.hs_in_sequence, hs_bounced = excluded.hs_bounced, hs_bounce_reason = excluded.hs_bounce_reason, hs_last_sent = excluded.hs_last_sent, hs_mkt_optout = excluded.hs_mkt_optout, hs_optout_all = excluded.hs_optout_all, hs_owner = excluded.hs_owner, hs_neverbounce = excluded.hs_neverbounce, hs_dq_reason = excluded.hs_dq_reason, hs_state_at = excluded.hs_state_at, hs_dq_note = excluded.hs_dq_note, hs_dq_at = excluded.hs_dq_at, hs_reengage_date = excluded.hs_reengage_date, hs_seq_id = excluded.hs_seq_id, hs_seq_enrolled_at = excluded.hs_seq_enrolled_at, hs_seq_ended_at = excluded.hs_seq_ended_at, hs_seq_exit = excluded.hs_seq_exit, hs_lost_reason = excluded.hs_lost_reason, hs_lost_at = excluded.hs_lost_at, hs_lost_deal = excluded.hs_lost_deal, hs_lost_kind = excluded.hs_lost_kind, hs_bounce_count = excluded.hs_bounce_count, hs_lead_unqualified = excluded.hs_lead_unqualified, hs_lead_reengage = excluded.hs_lead_reengage
     where (public.contact_hubspot.hs_lifecycle, public.contact_hubspot.hs_in_sequence, public.contact_hubspot.hs_bounced, public.contact_hubspot.hs_bounce_reason, public.contact_hubspot.hs_last_sent, public.contact_hubspot.hs_mkt_optout, public.contact_hubspot.hs_optout_all, public.contact_hubspot.hs_owner, public.contact_hubspot.hs_neverbounce, public.contact_hubspot.hs_dq_reason, public.contact_hubspot.hs_dq_note, public.contact_hubspot.hs_dq_at, public.contact_hubspot.hs_reengage_date, public.contact_hubspot.hs_seq_id, public.contact_hubspot.hs_seq_enrolled_at, public.contact_hubspot.hs_seq_ended_at, public.contact_hubspot.hs_seq_exit, public.contact_hubspot.hs_lost_reason, public.contact_hubspot.hs_lost_at, public.contact_hubspot.hs_lost_deal, public.contact_hubspot.hs_lost_kind, public.contact_hubspot.hs_bounce_count, public.contact_hubspot.hs_lead_unqualified, public.contact_hubspot.hs_lead_reengage) is distinct from (excluded.hs_lifecycle, excluded.hs_in_sequence, excluded.hs_bounced, excluded.hs_bounce_reason, excluded.hs_last_sent, excluded.hs_mkt_optout, excluded.hs_optout_all, excluded.hs_owner, excluded.hs_neverbounce, excluded.hs_dq_reason, excluded.hs_dq_note, excluded.hs_dq_at, excluded.hs_reengage_date, excluded.hs_seq_id, excluded.hs_seq_enrolled_at, excluded.hs_seq_ended_at, excluded.hs_seq_exit, excluded.hs_lost_reason, excluded.hs_lost_at, excluded.hs_lost_deal, excluded.hs_lost_kind, excluded.hs_bounce_count, excluded.hs_lead_unqualified, excluded.hs_lead_reengage)
        or public.contact_hubspot.hs_state_at is null or public.contact_hubspot.hs_state_at < excluded.hs_state_at - interval '24 hours'
    returning 1)
  select count(*)::integer from u;
$function$;

create or replace function public.apply_reengage_state(items jsonb)
 returns integer
 language plpgsql
 security definer
 set search_path to ''
as $function$
declare n integer;
begin
  update public.contact_hubspot h set hs_re_stage = i.hs_re_stage, hs_re_reason = i.hs_re_reason, hs_re_date = i.hs_re_date, hs_re_returned = i.hs_re_returned, hs_re_excl = coalesce(i.hs_re_excl, false), hs_re_mates = i.mates
  from (select r.*, case when r.hs_re_mates is null then null else (select array_agg(x) from jsonb_array_elements_text(r.hs_re_mates) x) end as mates
          from jsonb_to_recordset(items) as r(contact_urn bigint, hs_re_stage text, hs_re_reason text, hs_re_date date, hs_re_returned date, hs_re_excl boolean, hs_re_mates jsonb)) i
  where h.contact_urn = i.contact_urn
    and (h.hs_re_stage is distinct from i.hs_re_stage or h.hs_re_reason is distinct from i.hs_re_reason or h.hs_re_date is distinct from i.hs_re_date or h.hs_re_returned is distinct from i.hs_re_returned
         or h.hs_re_excl is distinct from coalesce(i.hs_re_excl, false) or h.hs_re_mates is distinct from i.mates);
  get diagnostics n = row_count;
  return n;
end $function$;
