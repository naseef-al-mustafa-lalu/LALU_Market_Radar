-- Re-engagement > Disqualification reason becomes a multi-select: contacts_query accepts p_f.dq as a JSON array of reasons (a contact matches when its disqualification reason, its lost-deal reason or
-- 'lost:' + its lost-deal reason is in the list; an empty list matches nobody). A single text value ('any' or one reason) works as before. Patches the live function in place, so it follows whatever the
-- function holds now; re-runnable.
do $$
declare
  def text := pg_get_functiondef('public.contacts_query(jsonb, text, text, integer, integer)'::regprocedure);
  old text := $q$(case when p_f ->> 'dq' = 'any' then$q$;
  new text := $q$(case when jsonb_typeof(p_f -> 'dq') = 'array' then exists (select 1 from jsonb_array_elements_text(p_f -> 'dq') v where hs_dq_reason = v or hs_lost_reason = v or 'lost:' || hs_lost_reason = v) when p_f ->> 'dq' = 'any' then$q$;
begin
  if position(old in def) = 0 then raise exception 'contacts_query no longer has the expected dq filter: not patched'; end if;
  if position('jsonb_typeof(p_f -> ''dq'')' in def) = 0 then
    execute replace(def, old, new);
  end if;
end $$;
