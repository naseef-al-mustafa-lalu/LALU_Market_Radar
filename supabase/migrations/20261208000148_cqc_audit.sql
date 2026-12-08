-- What CQC's live register says about practices that look closed or merged in Atlas (written by src/cqc_audit.py; counts and codes only).
create table if not exists public.cqc_audit (
  ods_code text primary key,
  category text not null check (category in ('replacement_registered', 'same_site_other_registration', 'none_registered')),
  cqc_location_id text,
  dereg_date date,
  other_ods text,
  other_name text,
  other_provider text,
  checked_at timestamptz not null default now()
);
alter table public.cqc_audit enable row level security;
create policy read_cqc_audit on public.cqc_audit for select to authenticated using (private.is_allowed());
grant select on public.cqc_audit to authenticated;
