-- Settings > Contact audit: Atlas contacts held back from HubSpot because a person with the same or a similar name is already on the practice under another address.
-- A person decides (same person: link to that HubSpot contact; different person: create); the next push honours the decision. Written by the push (service role); decisions by signed-in users.
create table if not exists public.contact_audit (
  id text primary key,
  kind text not null default 'possible_duplicate',
  contact_urn text not null,
  ods_code text,
  practice_name text,
  atlas_name text,
  atlas_email text,
  reason text,                         -- similar (a partial name match) | several (more than one contact matches)
  candidates jsonb not null default '[]'::jsonb,   -- [{id, name, email, how}]
  found_at timestamptz not null default now(),
  decision text check (decision in ('same', 'different', 'dismissed')),
  decision_contact text,               -- the HubSpot contact id chosen when the decision is 'same'
  decided_by text,
  decided_at timestamptz,
  applied_at timestamptz);              -- when a push acted on the decision
create unique index if not exists contact_audit_urn on public.contact_audit (kind, contact_urn);
alter table public.contact_audit enable row level security;
create policy read_contact_audit on public.contact_audit for select to authenticated using ((select private.is_allowed()));
create policy decide_contact_audit on public.contact_audit for update to authenticated using ((select private.is_allowed())) with check ((select private.is_allowed()));
