-- Review tab, "Reveal in Apollo": use the address Apollo holds for a person without revealing it first (the person has checked it is theirs),
-- and let "Not found" close a person whose row also holds an unconfirmed address (it used to need the address to be empty).
create or replace function public.apollo_accept_held_email(p_urn bigint) returns integer
 language plpgsql security definer set search_path to 'public'
as $function$
declare n integer;
begin
  if not private.is_allowed() then raise exception 'not allowed'; end if;
  update public.apollo_queue set state = 'accepted', note = 'Accepted by hand: held address chosen in the Review tab'
    where contact_urn = p_urn and state = 'approved' and apollo_email is not null
      and (note ilike 'needs reveal in Apollo%' or note ilike 'matched at the practice, but Apollo gave no person id%');
  get diagnostics n = row_count; return n;
end $function$;
revoke all on function public.apollo_accept_held_email(bigint) from public, anon;
grant execute on function public.apollo_accept_held_email(bigint) to authenticated;

create or replace function public.apollo_close_not_found(p_urn bigint) returns integer
 language plpgsql security definer set search_path to 'public'
as $function$
declare n integer;
begin
  if not private.is_allowed() then raise exception 'not allowed'; end if;
  update public.apollo_queue set state = 'not_found', note = 'closed by hand: revealed in Apollo, no email came back', checked_at = now()
    where contact_urn = p_urn and state = 'approved'
      and (note ilike 'needs reveal in Apollo%' or note ilike 'matched at the practice, but Apollo gave no person id%');
  get diagnostics n = row_count; return n;
end $function$;
