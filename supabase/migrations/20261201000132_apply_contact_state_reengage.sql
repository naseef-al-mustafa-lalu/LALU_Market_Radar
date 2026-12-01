-- apply_contact_state copies the sync's rows into contact_hubspot column by column; the Re-engage flag (migration 131) was not on its list, so the sync's value was dropped.
-- Patched on the live definition, in its four places, only when not already applied, failing loudly if the expected text is not there.
do $$
declare d text; n text;
begin
  d := pg_get_functiondef('public.apply_contact_state(jsonb)'::regprocedure);
  if d not like '%hs_lead_reengage%' then
    n := replace(d, E'hs_bounce_count, hs_lead_unqualified)\n    select i.contact_urn', E'hs_bounce_count, hs_lead_unqualified, hs_lead_reengage)\n    select i.contact_urn');
    if n = d then raise exception 'apply_contact_state: the insert column list was not found'; end if;
    d := n;
    n := replace(d, E'i.hs_bounce_count, i.hs_lead_unqualified\n    from jsonb_to_recordset', E'i.hs_bounce_count, i.hs_lead_unqualified, i.hs_lead_reengage\n    from jsonb_to_recordset');
    if n = d then raise exception 'apply_contact_state: the select list was not found'; end if;
    d := n;
    n := replace(d, 'hs_bounce_count integer, hs_lead_unqualified boolean)', 'hs_bounce_count integer, hs_lead_unqualified boolean, hs_lead_reengage boolean)');
    if n = d then raise exception 'apply_contact_state: the record definition was not found'; end if;
    d := n;
    n := replace(d, E'hs_lead_unqualified = excluded.hs_lead_unqualified\n    returning', E'hs_lead_unqualified = excluded.hs_lead_unqualified, hs_lead_reengage = excluded.hs_lead_reengage\n    returning');
    if n = d then raise exception 'apply_contact_state: the update list was not found'; end if;
    execute n;
  end if;
end $$;
