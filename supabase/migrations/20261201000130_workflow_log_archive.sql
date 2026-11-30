-- Internal copy of GitHub Actions run logs. The repository is public, so its logs are deleted from GitHub after each run is copied here
-- (tools/archive_workflow_logs.py, nightly). The copy is a private storage bucket plus an index table; neither has a policy, so only the service key (the job) can read or write them.
insert into storage.buckets (id, name, public) values ('workflow-logs', 'workflow-logs', false) on conflict (id) do update set public = false;

create table if not exists public.workflow_log_archive (
  run_id       bigint primary key,                 -- GitHub's run id
  workflow     text,
  event        text,
  branch       text,
  conclusion   text,
  run_started  timestamptz,
  size_bytes   bigint,                             -- the zip as stored; null when GitHub no longer had the logs
  object_path  text,                               -- path inside the workflow-logs bucket
  note         text,
  archived_at  timestamptz not null default now(),
  deleted_from_github_at timestamptz               -- set once GitHub's copy is removed
);
create index if not exists workflow_log_archive_started on public.workflow_log_archive (run_started desc);
alter table public.workflow_log_archive enable row level security;   -- no policies: service key only
comment on table public.workflow_log_archive is 'Index of the private copy of GitHub Actions run logs (bucket workflow-logs). Service key only.';
