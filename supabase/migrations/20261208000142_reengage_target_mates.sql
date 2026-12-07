-- Target contact for Stale Contact / No Decision-making Power: another contact on the same lead first, then the practice's key contact, then the lowest contact id.
alter table public.contact_hubspot add column if not exists hs_re_mates text[];   -- HubSpot ids of the other contacts on this contact's Re-engage leads

create or replace function public.apply_reengage_state(items jsonb) returns integer
language plpgsql security definer set search_path = '' as $$
declare n integer;
begin
  update public.contact_hubspot h set hs_re_stage = i.hs_re_stage, hs_re_reason = i.hs_re_reason, hs_re_date = i.hs_re_date, hs_re_returned = i.hs_re_returned, hs_re_excl = coalesce(i.hs_re_excl, false),
         hs_re_mates = case when i.hs_re_mates is null then null else (select array_agg(x) from jsonb_array_elements_text(i.hs_re_mates) x) end
  from jsonb_to_recordset(items) as i(contact_urn bigint, hs_re_stage text, hs_re_reason text, hs_re_date date, hs_re_returned date, hs_re_excl boolean, hs_re_mates jsonb)
  where h.contact_urn = i.contact_urn;
  get diagnostics n = row_count;
  return n;
end $$;
revoke all on function public.apply_reengage_state(jsonb) from public, anon, authenticated;
grant execute on function public.apply_reengage_state(jsonb) to service_role;

do $$
declare d text; n text;
begin
  d := pg_get_functiondef('public.contacts_query(jsonb,text,text,integer,integer)'::regprocedure);
  if d not like '%hs_re_mates%' then
    n := replace(d, 'h2.hs_re_stage, h2.hs_re_excl,', 'h2.hs_re_stage, h2.hs_re_excl, h2.hs_re_mates,');
    if n = d then raise exception 'contacts_query: the select list was not found'; end if;
    d := n;
    n := replace(d, 'order by o.is_primary desc nulls last, o.contact_urn limit 1', 'order by (o.hubspot_contact_id::text = any(coalesce(b.hs_re_mates, array[]::text[]))) desc, o.is_primary desc nulls last, o.contact_urn limit 1');
    if n = d then raise exception 'contacts_query: the target order was not found'; end if;
    execute n;
  end if;
end $$;
