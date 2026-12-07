-- After the HubSpot duplicate-contact clean-up: a person waiting in the Apollo queue whose HubSpot record was merged away into a contact that Atlas holds with an email
-- has nothing to look up. Take them out of the queue (no credits are spent). Counts only.
create or replace function public.apollo_drop_merged_away() returns int
language plpgsql security definer set search_path = '' as $$
declare n int;
begin
  update public.apollo_queue q set state = 'not_found', note = 'Merged into a HubSpot contact that has an email'
   where q.state in ('pending','approved','review')
     and exists (select 1 from public.contact_cleanup_actions a join public.contacts c on c.hubspot_contact_id = a.contact_id and c.email is not null
                  where a.action = 'merge' and a.other_id = q.hubspot_contact_id and a.result = 'ok');
  get diagnostics n = row_count;
  return n;
end $$;
revoke all on function public.apollo_drop_merged_away() from public, anon, authenticated;
grant execute on function public.apollo_drop_merged_away() to service_role;
