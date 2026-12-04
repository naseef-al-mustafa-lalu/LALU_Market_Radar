# Changelog

## 3.0.0 (December 2026)
Customer Success: live data, every practice its own. A major version (it was prepared as 2.1.0): the CS pages, datasets and sync replace the v2.0.0 mockup,
so the whole release can be rolled back to the v2.0.0 state (branch `backup/pre-v3.0.0` = main 98e83f3, R1 to R3 in the release notes).
- The Customer Success pages carry no data: Overview (all five sections), All practices, the four profile tabs, Freemium conversion, Settings and
  the four practice reports read the datasets the Customer Success sync publishes. Every practice opens its own profile (no sample profiles,
  no mockup note) and its practice report is generated from its own figures with the template for its plan. Pay as you go and Freemium are
  never offered as a choice; no "[PENDING]" or "to confirm" placeholders.
- Customer Success sync (`src/cs_sync.py`, `src/cs/`): report deals (ops portal), services, tasks and Conversion (CS) deals (sales portal) -> snapshot -> datasets ->
  checks -> publish, straight after the Sales dashboard sync (GitHub: second job of Dashboard sync; n8n: job `dashboards`). Shadow until
  `CS_SYNC_PUBLISH` = 1. Allowlisted properties only; no patient data.
- Tasks and the Conversion pipeline are synced too: the tasks of the HubSpot team *Customer Success* and the Conversion (CS)
  pipeline deals, with their contacts and companies, become datasets `tasks` and `pipeline` in the same run; each page shows when it was last
  synced. One builder (`src/cs/work.py`) for the sync and for the export tools.
- The team's CS settings are saved centrally (dataset `settings`, function `cs_save_settings`, admins) and used by the next sync.
- Admin › Dashboards and syncs › Sync log lists the Sales and Customer Success runs.
- The ops portal is read only by construction: its client refuses every call but a read (GET, search, batch read) before any request leaves the process, on top of the
  allowlists; a test fails if the ops token is used anywhere else or any write call appears in the CS code.
- Only the six ReportSure pipelines are Customer Success's (Fulfilment, Commencement, Finance, High Priority, Clinical, Credit notes), fixed by ID in `src/cs/props.py`
  (`CS_PIPELINES`): no other pipeline is read or stored, and a new pipeline is added only by a release of Atlas. The run stops with a clear error if one of the six is gone
  from HubSpot. "Old Process - Archived" is a closed stage.
- Report deals are kept for the last 13 months (from the first day of the month 12 months back), plus every report still in progress whatever its age (read separately each run;
  new stages count as open). Older closed reports are dropped. The open figures and the Backlog count see the old open reports; no monthly or year-to-date figure does.
  A new check compares the old open reports with HubSpot's own count; the per-pipeline checks count the window only.
- The daily sync no longer re-reads a whole pipeline when a count differs: it compares the stored copy with HubSpot month by month (counts, then IDs for the months that differ,
  details only for deals the copy lacks) within a 400-call budget, waiting once for HubSpot's counts to settle. Deals merged into another record in HubSpot are removed from the
  copy (from `hs_merged_object_ids`, for deals and for the other kinds).
- The stored copy is read by keyset paging (no deep OFFSET, which timed out on 193,000 report deals) and the counts and the practices' companies are read from four fields
  only (ID, pipeline, creation date, companies) instead of every saved field. The Customer Success job's time limit is 90 minutes.
- The pull logs the time and HubSpot calls of each step (counts and seconds only).
- Migration `20261203000138_cs_sync.sql`; rollback `supabase/rollback/v3.0.0_down.sql`.

## 2.0.0 (December 2026)
Major release: Atlas becomes the home for the commercial and Customer Success teams.
- Lalu Care branding; product selector (Lalu Care, Lalu Hub) and team switcher (Commercial, Customer Success); Dashboards first.
- Dashboards tab: the Sales performance dashboard and the Customer Success dashboard (Overview sections, All practices, practice profiles,
  Freemium conversion), data from Supabase (`dashboard_datasets`), never from the repo.
- Customer Success: Tasks (board and list), Conversion pipeline, practice reports as A4 PDFs (SAR only report with a second page).
- Admin: Users and teams with roles (super admin, admin, user) and invites; Products; Data (overview, HubSpot audit, branch sites),
  Data sources, Connections with the switch for where scheduled jobs run (GitHub Actions or n8n); Settings by product and team.
- Scheduled jobs can run from a self-hosted n8n (ops/n8n); dashboard sync state in Supabase with a full sync every Monday.
- Rollback: supabase/rollback/v2.0.0_down.sql; backup: scripts/release/backup_live.sh.
