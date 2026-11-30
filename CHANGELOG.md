# Changelog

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
