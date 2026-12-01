-- Interim re-engagement rule (HubSpot now splits closed leads into Disqualified and Re-engage, paused until a Re-engage Date).
-- Until Atlas reads the new fields (full rules go live 21 to 23 Dec 2026):
--   1. a contact whose lead is in a Re-engage stage is held back in every campaign type (new suppression reason 'reengage', on by default);
--   2. re-engagement campaigns are paused: in the Re-engagement view nobody is eligible, so nothing can be made into an audience or exported (app flag reengage_paused).
-- The patches are made on the live definitions (the functions are long), each only when not already applied, and fail loudly if the expected text is not there.

alter table public.contact_hubspot add column if not exists hs_lead_reengage boolean;   -- a lead of this contact is in a Re-engage stage (set by the daily HubSpot sync)
comment on column public.contact_hubspot.hs_lead_reengage is 'True when any lead of the contact is in a Re-engage stage (MQL 6464758005, Prospecting 6526947542, Strategic 5777377501).';

do $$
declare d text; n text;
begin
  -- the full contact view carries the new column
  d := pg_get_viewdef('public.contacts_full'::regclass);
  if d not like '%hs_lead_reengage%' then
    n := replace(rtrim(d, E';\n '), E'h.hs_mkt_subscription_at\n   FROM', E'h.hs_mkt_subscription_at,\n    h.hs_lead_reengage\n   FROM');
    if n not like '%hs_lead_reengage%' then raise exception 'contacts_full: the expected text was not found'; end if;
    execute 'create or replace view public.contacts_full as ' || n;
  end if;

  -- the suppression calculation gets the new reason
  d := pg_get_functiondef('private.contact_status_calc(jsonb,bigint[],integer,integer)'::regprocedure);
  if d not like '%''reengage''%' then
    n := replace(d, E'then ''not_subscribed'' end\n    ], null)',
      E'then ''not_subscribed'' end,\n      case when coalesce((select r -> ''suppression'' ->> ''reengage'' from cfg), ''true'') = ''true'' and coalesce(m.hs_lead_reengage, false) then ''reengage'' end\n    ], null)');
    if n not like '%''reengage''%' then raise exception 'contact_status_calc: the expected text was not found'; end if;
    execute n;
  end if;

  -- the Re-engagement view honours the pause and says so
  d := pg_get_functiondef('public.contacts_query(jsonb,text,text,integer,integer)'::regprocedure);
  if d not like '%reengage_paused%' then
    n := replace(d, E'as r),\n  cand as materialized',
                    E'as r),\n  pause as materialized (select coalesce((select value = ''true''::jsonb from public.app_flags where key = ''reengage_paused''), false) as paused),\n  cand as materialized');
    if n = d then raise exception 'contacts_query: the pause block anchor was not found'; end if;
    d := n;
    n := replace(d, E'array_remove(array_remove(array_remove(s.reasons, ''lifecycle''), ''disqualified''), ''closed_lost'') else s.reasons end as st_reasons',
                    E'array_remove(array_remove(array_remove(s.reasons, ''lifecycle''), ''disqualified''), ''closed_lost'') || case when (select paused from pause) then array[''paused''] else array[]::text[] end else s.reasons end as st_reasons');
    if n = d then raise exception 'contacts_query: the reasons expression was not found'; end if;
    d := n;
    n := replace(d, E'case when p_mode = ''reengage'' and s.status = ''suppressed''',
                    E'case when p_mode = ''reengage'' and (select paused from pause) and s.status <> ''excluded'' then ''suppressed'' when p_mode = ''reengage'' and s.status = ''suppressed''');
    if n = d then raise exception 'contacts_query: the status expression was not found'; end if;
    d := n;
    n := replace(d, E'''total'', (select count(*) from base),', E'''paused'', (select paused from pause), ''total'', (select count(*) from base),');
    if n = d then raise exception 'contacts_query: the result anchor was not found'; end if;
    execute n;
  end if;
end $$;

insert into public.app_flags (key, value) values ('reengage_paused', 'true'::jsonb) on conflict (key) do nothing;   -- set to false when the full re-engagement rules go live
