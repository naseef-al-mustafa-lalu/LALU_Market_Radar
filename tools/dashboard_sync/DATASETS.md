# Dashboard datasets: how each one is made

`pipeline.build_all(today)` builds 41 of the 53 Sales datasets in one pass from the saved pulls, without touching the published copy, and `tests/test_dashboard_sync_regression.py` proves
all 41 equal the published ones for 27 Nov 2026 (private fixtures, `DS_FIXTURES`). The other 12 below have **no builder in the chat toolkit**: the chat compared a fresh pull with the stored
dataset by eye ("not yet scripted" in RUNBOOK). They cannot be written responsibly without the raw records and a check against the published values, so they are specified here and built in
increment 3, when the HubSpot API ingestion supplies the records. Each is validated by rebuilding it from an API snapshot and comparing it with the published dataset (T2/T3).

| Dataset | Shape (published) | Source and rule (from RUNBOOK) | What the build still needs |
|---|---|---|---|
| mql_src | `[{month, hs_analytics_source, count}]` | contacts by month of first MQL date and `hs_analytics_source` (`emit.series` already writes `s_mql_src` from a contact snapshot) | contact snapshot with `hs_analytics_source` and the MQL date; the 27 Nov folder has no `s_mql_src` pull |
| mql_action | `{contact id: action}` | the action behind each MQL contact (form, meeting, email click); contacts merged away are dropped | which property gives the action: not in the kit |
| mkt_mql_lt | `{contact id: [latest touch category, ...]}` | latest-touch category per MQL contact (merged contacts dropped) | `um_lt_source_category` and the second field's source for MQL contacts |
| lead_reason | `[{id, r}]` (538 leads) | `hs_lead_disqualification_reason` per disqualified lead | lead snapshot with the reason; `leads_changed` already pulls it for changed leads |
| sql_src | `[{month, count}]` | "lead rows by month of the Discovery Call Scheduled date". NOT equal to the MQL leads' stage dates in the published datasets (tested: neither `s`, `d` nor `q` reproduce it), so the exact lead set and date are unrecovered | the lead pull with the Discovery Call Scheduled entry date, and the rule for which leads count |
| cohort_days | `{note, fields, rows}` stage durations by month of entering New | contacts that reached SQL with New, MQL, SQL dates plus the first Sales-pipeline deal linked to each (created, closed won) | contact and deal snapshot with the contact-deal association |
| dq_segment | `{asof, wait, left, n, names, members, rule}` | the SQL-no-deal contacts who left the drop-off flow (open lead, open deal, service), from `dq.py` states plus company and service links | contact-lead-deal-company-service associations; `dq_cdate` pull (missing from the 27 Nov folder) |
| event_deals | `{note, contacts, deals, touch}` | contacts by `um_source_detail_1` for event sources, and Sales-pipeline deals on contacts whose `source_category` is Event, with each contact's touches | `s_event_contacts`, `s_event_deals` pulls (missing) and the touch history |
| deal_org | `[{id, t}]` (66 open deals) | "a deal with any Group company is Group", else the company's org type | open-deal to company association and company org type; `s_deal_org` pull (missing) |
| svc_churn | `[{id, name, created, churned, deal, company}]` (152 services) | HubSpot Services objects with churn dates, and the deal and company they belong to | Services object ingestion (custom object read) |
| churn | `[{month, current_subscription, count, contracted_patient_list_size}]` | companies that churned by month and plan | company snapshot with `current_subscription`, churn date, list size; `s_churn` pull (missing) |
| sync_runs | `[{id, at, mode, calls, read, changed, pass, total, note}]` | one row per run. The 39 existing rows are chat-written history (free-text notes); new rows come from `dashboard_sync_runs` (counts, mode, checks), with `changed` from the run's record counts and a machine-written note | map `dashboard_sync_runs` to this row shape (small; do after the first real run) |

## Notes for increment 3
* Build from the **snapshot**, never by merging a pull into the previous published copy: that merge is how 2 Nov got into the daily series twice (fixed in `build_daily`, which now replaces exactly the dates a pull covers).
* The 93 checks are evaluated by the dashboard page itself (Reconciliation tab), not in Python. The sync gate therefore runs the page headlessly (Playwright, as `tests/dashboards_nav_smoke.py` does) against the built datasets and reads "n of 93"; the HubSpot side of each check is `recon`, taken from independent API totals.
* 26 of the 93 checks have no control pull (targets, fixed settings, cohort figures): they keep their template value, and the page marks which are fixed.

## Review of the 12 (1 Dec 2026): needed or not, and how each joins the sync
Checked against the dashboard code (`sales-dashboard-source/app.js`, the page that is live): which tiles read each dataset.

| Dataset | Needed? | Where the page uses it | How it joins the sync (no manual comparison) |
|---|---|---|---|
| churn | **No** | Nothing reads it: only `svc_churn` is read. | REMOVED 1 Dec 2026: the row is deleted from the live data (backup in `private.dashboard_datasets_backup`) and the `s_churn` pull is gone from queries.sql. |
| svc_churn | Yes, core | 23+ tiles (PuM, ACV, win rate) | Services objects in the snapshot, with deal and company links; control: HubSpot's service totals by stage |
| deal_org | Yes | org type column in the deals tables | Open deals + their companies' `org_type` from the snapshot ("any Group company = Group"); control: open-deal count |
| lead_reason | Yes | disqualification reasons chart and MQL table | `hs_lead_disqualification_reason` per disqualified lead from the lead snapshot; control: HubSpot's disqualified-lead total |
| mql_src | Yes | MQL by source (Marketing coverage chart) | contacts by MQL month and `hs_analytics_source` from the contact snapshot (`emit.series` has the rule); control: sum = HubSpot's MQL contacts ever (an existing control) |
| sql_src | Yes | SQL by month beside MQL | rule unrecovered (see above). Find it by rebuilding candidates from the snapshot and comparing with the published months once, then keep the one that matches; control: sum = qualified leads |
| mql_action | Yes | campaign and event tables, channel charts | the contact property behind "Form submission / Meeting booked / ..." is not in the kit: ingest the candidate properties for MQL contacts and cross-tabulate against the published values once to find it; control: every MQL contact has an action or "Not identifiable" |
| mkt_mql_lt | Yes | latest-touch view of MQLs | latest-touch category and detail per MQL contact from the snapshot; the second field is found the same way as mql_action |
| cohort_days | Yes | cohort chart and table (days between stages) | RUNBOOK step 11 as code on contact dates + the first Sales deal per contact; control: cohort sizes equal `mkt_cohort` |
| dq_segment | Yes | Data quality tiles and table | `dq.py` states + lead, deal and service links from the snapshot; control: members + waiting + left = SQL contacts with no deal (existing control) |
| event_deals | Yes | Event revenue table | contacts by source detail and Sales deals on Event contacts from the snapshot; `touch` needs its rule from `sync3/event/touch.json` |
| sync_runs | Yes | Latest syncs table | written from `dashboard_sync_runs` by the sync itself; the 39 chat-written rows stay as history |

The efficient shape: one snapshot feeds one module of pure builders (a registry: dataset -> builder, inputs, control). Each builder is checked against the published dataset ONCE (the T2 method, offline,
with the discovery step above for sql_src, mql_action and mkt_mql_lt). After that every dataset has an automatic guard on every run: its control is an independent HubSpot total that goes into the 93 checks, so a
wrong build stops publishing (`checks_failed`) instead of needing someone to compare by eye.

## First validation against the live snapshot (30 Nov 2026 snapshot vs the 27 Nov published datasets)
Snapshot: HubSpot totals equal pulled equal stored for all five kinds (48,025 contacts, 299 deals, 812 leads, 10,152 companies, 581 services); a full contact pull takes 4.5 minutes.
Builders in `snapshot_builders.py`, checked by `validate_builders.py` (counts only; separates records HubSpot changed after the published build from build problems):

| Dataset | Result | Reading |
|---|---|---|
| mkt_mql_lt | 733 of 734 equal | 3 new MQL contacts (created 25 to 27 Nov) and 1 changed latest touch: genuine. Validated. |
| mql_src | 65 of 67 month/source rows equal | the 2 that differ and 1 extra row are the same 3 new MQL contacts. Validated. |
| lead_reason | 522 of 538 equal after the wording table | 13 differ because 23 leads were reclassified to "Churned Customer" in HubSpot after the build; 29 disqualified leads (28 at Disqualified) are missing from the published list and 3 published ones no longer have a reason. Wording table is exact for every pair seen. |
| deal_org | 54 of 66 equal | the PUBLISHED list is stale: 11 of its deals are now closed, 1 is gone, and 11 open deals are missing from it (their org column shows a dash on the live dashboard). The build from the snapshot is the correct one. |

| svc_churn | 150 of 151 equal on id, dates, deal and company | the rule is "every Service linked to a deal" (151 of the 152 published are found; the other was deleted). 2 new services since. The published `name` was shortened by hand (only 21 of 152 match a derived name), so services already published keep their name and only new ones get a derived name. |

Still to build and validate: sql_src (rule unrecovered), mql_action (needs candidate properties ingested), cohort_days, dq_segment, event_deals, sync_runs.

### mql_action (built 1 Dec 2026): 723 of 734 published labels reproduced (98.5%)
Rule (recovered from the published labels with a one-off discovery pull of candidate contact properties): the action is whichever of **form conversion, marketing email click, sales email click, meeting booked**
has its time closest to the MQL date (within two days before it, or at most an hour after it; on an exact tie marketing click, then sales click, then meeting, then form); if none qualifies, **Event registration**
for a contact whose source category is Webinar, else **Not identifiable**. The four timestamp properties are now part of the normal contact snapshot.
The 11 differences (3 new MQL contacts are not counted): 7 published "Event registration" contacts from non-Webinar sources (their registration signal is not in any property ingested), 2 Webinar-source contacts
the chat left as "Not identifiable", and 2 near-ties (a marketing click 0.01 days after the MQL; a meeting booked 0.04 days before a form). OPEN DECISION for the owner at the end: accept this 98.5% reproduction
(the only effect is a few contacts moving between "Event registration" and "Not identifiable"), or look for the webinar registration signal (webinar attendance property or event objects) to close the 7.

### sql_src (built 1 Dec 2026)
Rule (found by testing 30 candidate dates against the published months): **MQL-pipeline leads by the month they entered Discovery Call Scheduled** (stage 2218634480), from 2025-01 to the current month. Equal to the published
dataset in 22 of 23 months; November differs by 5 leads that all reached the stage before 27 Nov, i.e. the published November figure had not been refreshed (the chat refreshed it only when lead rows changed).

### cohort_days (built 1 Dec 2026): rule confirmed on live data
Per month a contact entered New (from 2025-04 to the last complete month): contacts that reached SQL; contacts and total days for MQL to SQL (SQL on or after MQL); for SQL to the first Sales-pipeline deal created (only when
that deal was created on or after the SQL date); for that deal created to closed won (only when it is won). Whole days, UK dates (UTC gives the same figures). Against the 18 Nov published copy: 15 of 19 months identical, and the
MQL-to-SQL and deal-to-won counts match exactly (125 and 34). The 4 months that differ are explained by changes after 18 Nov: 2 April 2025 contacts reached SQL later, 1 March 2026 contact's SQL date moved 147 days on,
and new first deals were created for the September and October 2026 cohorts.

### dq_segment (built 1 Dec 2026): 40 of 41 published members reproduced, all with the same state
Rule: contacts who reached SQL and are now at New, MQL, SQL or Prospecting. Left out and listed by name: contacts with an open lead (any stage but Disqualified or Qualified), an open deal, or a direct Service. The rest are members:
**overdue** when the latest disqualified date (or, with no disqualified lead, the SQL date) is 56 or more days before the as-of date, **waiting** otherwise or while a Bad Timing lead's re-engagement date is still ahead.
The published copy is as of 23 Nov, and the segment's reset workflow has since moved 37 of its 41 members back to Engaged, so the check puts contacts that entered their current stage after 23 Nov back at SQL: then 40 of the 41
published members are found, each with the same state; the one published member missing has since had its lead moved to a Re-engage stage, and 3 extra contacts have closed deals (open deals or leads changed since). Direct Service
links need the service-to-contact association, now part of the service snapshot (next full pull).

### event_deals (built 1 Dec 2026): all 177 published event contacts found with the same event; 29 of 31 published deals found
Rule (recovered by comparing candidates with the published copy): a contact belongs to an event when the event is **named in its form, source or campaign text** (first and recent conversion event name, first-touch and latest-touch
source detail, first and last converting campaign: Best Practice, LMC, Management In Practice, Digital Transformation), else its latest-touch category is Event (the detail names the event, else "Other"), else its first-touch category.
touch = the event and the date of the conversion that named it (first conversion date, or recent conversion date when that named it; created date as the last resort). Deals: Sales and Conversion pipeline deals linked through an
associated contact that belongs to an event, or whose own first or latest source category is Event; the row is [event, id, status, created, close date, amount, PuM (contracted, else patient list), the contact's MQL date, touch date].
Against the 27 Nov copy: 177 of 177 touch contacts have the same event (170 also the same date); 2 more contacts since; deals 29 of 31 found with 24 identical rows (the other 5 differ in one amount, one MQL date, four touch dates);
2 published deals no longer have an event contact (their contacts' sources changed), 1 new deal since.

### sync_runs (built 1 Dec 2026)
`snapshot_builders.sync_runs(snap, labels, prev, runs)`: the 39 chat-written rows stay exactly as they are, then one row per finished automatic run (status ok or checks_failed; failed runs only alert Slack) read from
`dashboard_sync_runs`: id = the UK date (with `-run2`, `-run3` when several in a day), `at` = start time in UK time, mode (Changes only or Full rebuild), `calls` = HubSpot requests (the Hub client now counts them), `read` = records
pulled, `changed` = what was pulled by kind, `pass` and `total` = checks, `note` = the run report. A run already listed (same start minute) is never added twice. The current run's own row is added by the pipeline just before publishing.

## Pipeline from the snapshot: progress (1 Dec 2026)
`pull_writers.py` turns snapshot records into the pull files the validated build reads, in the layout of HubSpot's SQL tool (raw value, `_iso` twin, `_formatted` label), so no build rule is rewritten. Checked against the saved
27 Nov pulls, property by property on records present in both:
* **deals_full / deal_lastc**: on the 231 deals unchanged since, every property agrees once names are trimmed and `&` is escaped as the tool does; date-only fields become midnight UTC; blanks are empty strings.
* **leads_changed**: on the 28 unchanged leads every property agrees (millisecond-less ISO times fixed).
* **c_mql_p1/p2 and c_sqo** (MQL contacts, SQL and Opportunity contacts): across all 736 and 302 contacts every ingested property agrees, except values that change by themselves (last modified, time in stage) and the
  1 to 2 contacts whose lifecycle genuinely moved; the builders read only a has-email flag, never the address.
Label maps (pipeline, stage, owner, option labels) come from HubSpot's pipeline, owner and property definitions at run time.

Still to write for the one-pass pipeline: strat_pull.tsv and dq_full.tsv (Strategic leads with their contact; the SQL-no-deal drop-off rows), the aggregate TSVs (daily, monthly, cohort, breakdown, funnel and stage files,
with header templates kept in the repo and windows taken from the run date instead of the chat's fixed dates), the independent control totals from the API (the `ctl_*` files), the headless check that reads "n of 93", and the
run wrapper that adds the current run to `sync_runs`. The 93 checks are the acceptance test of the whole chain: if they all agree against HubSpot's independent totals, the datasets are right.

## Attribution datasets (Sales Bible v2, added 14 Dec 2026)
New datasets with no published copy yet. They are built every run and published beside the old ones; the page reads them alongside the old contact-based fields until the
switch-over (brief: `claude/atlas-origination-marketing-rewire.md` in the Sales Bible v2 project). They are not in `snapshot_builders.BUILDERS`, which `validate_builders.py`
compares with the published copy, but in `NEW_BUILDERS`.

| Dataset | Shape | Source and rule |
|---|---|---|
| lead_attr | `{note, labels, leads: {lead id: {c, d1, d2, ct, ctd, op, pc, sdr}}}` | the lead's own attribution, stamped at creation, as HubSpot's internal values: Lead Source Category (`c`), Detail 1 (`d1`), Detail 2 (`d2`, the campaign or event slug, the key of the monday ROI board), Converting Touch category and detail 1 (`ct`, `ctd`), Original lead pipeline id (`op`), Prospecting Campaign (`pc`), Initial SDR (`sdr`); blanks left out. `labels` maps each field's values to HubSpot's names, and `labels.group` maps a source category to the group the Marketing page reports (`SOURCE_GROUP`: Marketing sourced, Outbound and sales-led, Other, Unknown) |
| deal_attr | `{note, labels, deals: {deal id: {c, d1, d2, ct, ctd, op, pc, sdr}}}` | the same fields copied onto the deal from its primary lead (`originating_lead_pipeline`, `deal_prospecting_campaign`, `deal_initial_sdr`); New Business deals only |
| prosp_leads | `[{id, name, created, stage, since, pum, camp, owner, sdr, open, c, d1, d2}]` | every lead created in, or now in, the Prospecting pipeline (`1654501563`), for Origination › Prospecting in place of its sample data; `camp` is the Prospecting Campaign's internal value (a slug; the page shows the monday item's name for it, else the slug) |
| mkt_activity | `{note, asof, board, groups, items: [{id, name, group, start, end, series, type, slug, event, cost, regs, att, leads, mqls, mql_pum, deals, won, won_pum, won_val, open, sessions: [...]}]}` | `src/monday_activity.py`: the monday ROI board (18436393833) as it is, read-only, needs `MONDAY_API_TOKEN`. The board's figures are kept by the nightly n8n sync and checked against HubSpot, so Atlas shows them without recounting; Marketing's cost comes from there too |
