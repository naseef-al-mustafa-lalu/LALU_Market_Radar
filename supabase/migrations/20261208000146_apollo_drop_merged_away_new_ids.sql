-- apollo_drop_merged_away(): HubSpot gives a merged contact a new id, so the kept contact is found under its old id or the id the merge returned.
create or replace function public.apollo_drop_merged_away() returns int
language plpgsql security definer set search_path = '' as $$
declare n int;
begin
  update public.apollo_queue q set state = 'not_found', note = 'Merged into a HubSpot contact that has an email'
   where q.state in ('pending','approved','review')
     and exists (select 1 from public.contact_cleanup_actions a join public.contacts c on c.hubspot_contact_id in (a.contact_id, nullif(regexp_replace(a.detail,'[^0-9]','','g'),'')) and c.email is not null
                  where a.action = 'merge' and a.other_id = q.hubspot_contact_id and a.result = 'ok');
  get diagnostics n = row_count;
  return n;
end $$;
