# Changelog

## 3.2.0 (December 2026)
- The Sales preview (`sales_shadow`) hides the Targets and Reconciliation tabs like the live Sales dashboard does (they are in Atlas's own menu). The live dashboard's behaviour is unchanged.
- Fixed before it fired: `dashboard_sync_prune()` deleted every snapshot row not stamped with the current full run, which since PR 127 (unchanged rows are not rewritten) would have removed almost every record on the next full run (Monday 21 Dec). It now only records the full run; records HubSpot no longer lists are already removed by id during the pull (migration `20261216000167`, applied).
- Fewer database writes (contacts): `apply_contact_state()` upserted every synced contact and `apply_reengage_state()` updated every contact on every run (`contact_hubspot`: 1.7 million updates for 57,000 inserts); both now write a row only when a value changed, and the contact's sync stamp (`hs_state_at`) is refreshed at most daily (migration `20261216000166`, applied).
- Fewer database writes: `refresh_org_graph()` and `apply_federation_pcns()` rewrote about 10,000 organisation rows and 17,000 relationship rows on every run (1.5 million updates against 19,000 inserts); they now write a row only when it changed (migration `20261216000165`, applied). The HubSpot sync no longer rewrites every practice (`gp_practices`) and network link on every run, and the Oscar import no longer rewrites every no-email ledger row: `Rest.upsert_changed` writes only rows that differ, and refreshes the sync-time stamp at most daily.
- A HubSpot read (GET, search, batch read) that fails with a dropped or timed-out connection is repeated up to five times with a pause, instead of failing the sync (the 16 Dec Sales run failed on `ChunkedEncodingError`); writes are never repeated. The sync report's "Datasets written" now counts the datasets that changed and were written, not every dataset built.
- Sales dashboard preview: `dashboards/sales_shadow/` and a Dashboards menu entry "Sales performance (preview)" that shows only when Atlas is opened with `?preview=1` (remembered in the browser). It reads the `sales_shadow` datasets, so a new page version can be checked on a copy of the data before it goes live.
- Marketing page rolled back to the version before PR 136 (Summary and Operational passes v9 to v13 and their scripts removed from `page_attribution.py`; the page restored from the pre-PR 136 backup). The data side stays: deal_lead (PR 135), the cohort fields, the owner field `ow` on `lead_attr` and the monday Cost status rule (Approved or Done). The rebuild follows a new brief.
- Marketing Operational (brief v1, PR 4 of 6): five tiles (MQL leads, Prospecting leads, Strategic leads, Contacts entered MQL, Contacts in MQL today with a Today pill) under a slim open-MQL banner that opens Origination; one aligned Activity performance table (Events, Webinars, Campaigns, the same columns, a Detail column: date, attended of registered, or lead source category; webinar series open to sessions; No campaign recorded collapsed); one leads list (the period's MQL leads, or every lead of the clicked row); three equal charts (lead source group, MQLs by converting activity, lead label); the contact-level figures in one collapsed section; an Owner column on the open MQL lead table (`lead_attr` now carries each lead's HubSpot owner, `ow`, with names in its labels). Needs one changes sync for the owners.
- monday Cost counts only when the item's Status is Approved or Done (a Declined, Under Review, Pipeline, Working on it, Awaiting Information, Stuck or blank Status is a quote, not spend); the excluded items are listed in the run notes. The MQLs vs target tile reads "Behind by 211 (316 due by today)" / "Ahead by …".
- The new Summary tiles follow the other pages' style: four to a row as on Sales (`six r4w mid`), several values through the page's own multi-value tile (a number with its caption), the change arrow first in the small line, the page's own pill for the filter badge and its own heading badge, Contacts needed as a three-figure multi-value.
- Marketing Summary (brief v1, PR 3 of 6): eight equal tiles in two rows of four (New contacts, Engaged contacts, MQLs vs target, MQL → SQL; Open pipeline, Won to date, Spend vs return, Best channel); ▲▼ hidden (a dash) when last financial year's same-day figure is under 50; the Summary in its five sections (Are we on target?, How did we get here?, How did leads progress?, Channel performance, What do we need next?); a Lead progression panel (MQL → SQL → Opportunity → Won, conversion, median days per completed stage, still in stage, average age); the header texts under the title removed; MQL detail and Who is being reached, by job role removed from Summary only; the contact-level channel card moved out of Summary to the end of Operational (it joins the collapsed contact-level section in PR 4); the line above the channel table reads Top activity and Cheapest MQLs; New / Engaged by month is replaced by MQLs by month, split by channel (stacked bars, a click on a segment filters to the channel); the target line on MQLs against target is now labelled Expected pace; Contacts needed shows the MQLs still needed this FY and the contacts needed per month for the months left; the Lead label donut and New / Engaged by month move to Operational; MQLs against target (about 60%) and MQLs by month by channel (about 40%) sit side by side; the sections run tiles, trend, Channel performance, Lead progression, Contacts needed, each headed by a question; the channel table has group headers (Volume, Conversion, Value, Return) and the Unknown row is listed, highlighted, only when it is above 0; Contacts needed is a slim strip of three figures with the detail expandable. A Cost's period follows the HubSpot event start, else the first HubSpot lead with the code, else monday's own date (kept in `mkt_activity` as `date`, listed in the run notes); a cost with no date at all is undated; a cost with no lead or event yet sits on a Cost with no leads yet row.
- Marketing Summary (brief v1, PR 2 of 6): the scorecard becomes a Volume row (Contacts, MQLs vs target, MQL → SQL) and a Money row (Open pipeline, Deals won, Won to date, Cost, ROI) with an As-of stamp, definitions in hover tooltips and ▲▼ against the same number of days into the previous financial year; a new lead-based Channel performance table (Events, Email, Webinars, Website, Outbound and sales-led, Paid media, Other, Unknown) with unattributed won deals and undated cost outside the totals. Every figure is worked out on the page from `lead_attr`, `deal_lead` and `act_events` (Cost from monday only). The contact-level channel card is renamed Channel performance (contacts) and stays.
- Marketing page data foundation (brief v1, PR 1 of 6): every deal's links to leads are read on every sync (association type 583 marks the primary lead) and stored with the deal; new dataset `deal_lead` (each deal once, by id, with its primary lead, flagged when it has two, unattributed when it has none); `lead_attr` rows gain the organisation, the date the lead reached SQL and its pipeline now; run notes report unattributed won deals, deals with two primary leads and monday Cost with no HubSpot date. No page change.
- Activity performance: a row's lead list uses the same Period as the row; a code HubSpot has no name for is named by the monday item whose slug matches (a label only, never a figure; the field test allows the name, still only Cost as a figure); Attended shows a dash when HubSpot has no attendance for an event (webinars always show numbers).
Atlas calculates every Activity performance figure from HubSpot; monday gives Cost only.
- Marketing › Activity performance (Events, Webinars, Campaigns): one row per campaign code (Lead Source Detail 2) found on a lead or deal, plus every HubSpot marketing event that has an
  `event_slug`. Leads, MQLs (started in the MQL pipeline or in it now), MQL PuM, Deals, Won, Won PuM, Won value and Open pipeline are worked out on the page from `lead_attr` and
  `deal_attr` for the selected Period; Registrations (registrations less cancellations) and Attended come from the new `act_events` dataset (HubSpot marketing events, pulled by
  `src/marketing_events.py` every sync); Cost, Cost per lead, Cost per deal and ROI use the monday Cost, with a dash when it is blank or zero. Names of codes come from HubSpot (the marketing
  event, else the Prospecting Campaign option, else the code), on every table that shows a campaign or event; no monday item name is used.
- `lead_attr` rows carry the created date, an MQL flag and the Patient List Size; `deal_attr` rows the created date, won, lost or open, amount and contracted patient list size.
- `mkt_activity` is reduced to the code, its Cost and the board's own counts (kept only for comparison); the page reads Cost only (the field test now checks this).
- Pre-publish: Atlas's figures against the board's counts are listed in the run notes (known causes marked), with the codes that have no monday item; they never block publishing.
- A campaign code is an exact key (an email lead's Recent Campaign value, a prospecting lead's Prospecting Campaign value, an event's event_slug): never lowercased or slugified for grouping, matched to monday's slugs after trimming, ignoring case; several comma-separated slugs on a board item are split before the Cost lookup. Leads and deals with no code are on one "No campaign recorded" row per lead source category (no Cost), so the table's total equals every lead; the run notes warn if it does not equal HubSpot's lead count (all time and this month). Names: marketing event, then Prospecting Campaign option, then Recent Campaign option, then the code.
- Webinars come from HubSpot's marketing events with source detail "Contrast webinars": a session's code is the last part of its URL (it equals the code on its leads), its series is its event name without a leading "Copy of", and Registrations and Attended add up per series. An older lead code without the 8-character suffix counts to the series, not a session. Events sharing one URL are added together. A webinar always shows numbers, never a dash.
- The two event reconciliation checks read HubSpot's own counts every run and block like the others (PR 129).

## 3.1.0 (December 2026)
Attribution switch-over (Sales Bible v2): the Sales dashboard counts a lead's source, campaign and converting touch from the lead itself, and takes events, webinars and
campaigns, with their cost, from the monday ROI board.
- New datasets: `lead_attr`, `deal_attr` (New Business deals only, copied from the primary lead), `prosp_leads` (every Prospecting lead) and `mkt_activity` (the monday Primary Care
  Events & ROI Tracker board, read-only, `MONDAY_API_TOKEN`). The sync checks every lead has a source category and that `prosp_leads` equals HubSpot's own Prospecting count;
  the monday figures against `lead_attr` per slug only warn.
- Marketing: Campaigns and Events become one Activity performance table (Events, Webinars with their sessions, Campaigns; cost per lead, cost per deal and ROI; the board's
  "as of" date). Lead source group and MQLs by converting activity come from the lead; MQL leads created shows the lead's own source, detail and campaign.
- Origination: Lead source, Campaign / event and Converting touch on the MQL, Qualified, Strategic and Prospecting lead tables; a Lead source chart; the Prospecting tab is real
  (leads added, open, qualified, PuM, by stage, by campaign, every lead); the first / last touch toggles are gone; the Marketing filters filter by the lead's source.
- Sales and Overview: Lead source and Origin on the won, open and all-deals tables ("n/a" for deal types other than New Business, "Not recorded" for a New Business deal with none).
- The old builders (`event_deals`, `mkt_mql_lt`, `EVENT_NAMES`) still build, unread, until RevOps retires the old HubSpot fields (planned 18 Jan 2027).
- `src/attribution_check.py` and the Attribution check workflow compare the published datasets with the monday board and HubSpot (live) or with the release-day figures held in
  Atlas (release). The Attribution page workflow applies `tools/dashboard_sync/page_attribution.py` to the stored page, keeping the old page first.
- Also in this release: yearly totals on a practice's Portfolio tiles and in All practices (Customer Success); full Customer Success syncs reconcile deal counts after the read; CQC
  provider companies, CQC IDs and Operating Provider links in HubSpot (`src/cqc_hubspot.py`).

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
