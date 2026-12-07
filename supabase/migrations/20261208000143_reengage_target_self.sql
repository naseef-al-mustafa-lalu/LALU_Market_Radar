-- Target contact by reason: Stale Contact and No Decision-making Power look for another contact (on the lead, then the key contact, then the lowest id; none = "Needs a new contact");
-- every other reason targets the contact on the lead itself.
do $$
declare d text; n text;
begin
  d := pg_get_functiondef('public.contacts_query(jsonb,text,text,integer,integer)'::regprocedure);
  if d not like '%''self'', true%' then
    n := replace(d, 'jsonb_build_object(''none'', true)) end) as re_target', 'jsonb_build_object(''none'', true)) else (case when p_mode = ''reengage'' then jsonb_build_object(''name'', coalesce(nullif(btrim(concat_ws('' '', b.first_name, b.last_name)), ''''), b.full_name), ''job_title'', coalesce(b.job_title, b.title), ''email'', b.email, ''self'', true) end) end) as re_target');
    if n = d then raise exception 'contacts_query: the target expression was not found'; end if;
    execute n;
  end if;
end $$;
