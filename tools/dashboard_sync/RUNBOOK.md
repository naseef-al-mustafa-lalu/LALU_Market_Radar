# Daily sync runbook (v5: scripted: queries.sql + sync.py)
Say "run sync". All times UK. Steps, in order:

## How a sync runs now (v5)
Say "run sync". Files: queries.sql (every query, named, with its parameters), sync.py (plan, status, save, paste, build, apply, verify, publish-list, docs, selftest), dq.py, build_deals.py, apply_leads.py, tests_aggregates.py.
1. python3 sync.py plan --today <date>     prints the 66 pulls in order with the dates filled in (watermark = last sync date minus one day, day window = 24 days back, month windows = the last 3 months).
2. Run each query with query_crm_data. A result the tool saves to a file: python3 sync.py save <name>. An aggregate printed inline: paste its text with python3 sync.py paste <name> (stdin). python3 sync.py status shows what is still missing.
3. python3 sync.py build --today <date>    rebuilds every dataset whose pulls exist into out/build_<date>/ (deals, leads and Strategic, drop-off, MQL and SQL/Opportunity contacts, daily series, stage totals, cohort months, deal cohort,
   source and job-role breakdowns, funnel data, customers by source) and prints what it noticed (merged contacts, new leads that need their contact fields in pulls/<date>/lead_enrich.json).
4. python3 sync.py apply, then python3 sync.py verify   copies the build over the published copy (backup in out/backup_apply_<date>), takes every control from the control pulls (ctl_*, c_stage_*) and runs the Reconciliation page test.
5. Cross-checks that still need a look: monthly source totals equal the daily Engaged entries; the daily series sums equal the all-time totals in c_alltime (a difference means a merged contact: re-pull the days of that month); a new Strategic lead needs its contact (owner, source, role) from strat_pull.
6. python3 sync.py publish-list lists the datasets that differ from the published copy. Upload each (Artifact publish, asset: true), write the blob ids to out/blobs_<date>.json, then python3 sync.py docs --blobs out/blobs_<date>.json --live <newest read_db list folder> --versions out/versions_<date>.json (name: version, copied from the list output) and send the printed batch with write_db. Read data/users/me runs and check back, then email the report.
Proven by replay on 19 Nov: selftest rebuilds 27 datasets and 55 controls identical to the published ones, and tests_aggregates.py rebuilds the 18 aggregate datasets (window by window) identically. Not yet scripted: merging a changed-only drop-off pull into the full pull (use dq_full), stage durations, organisation types, events, PuM by product, churn and MQL by source (read their pulls and compare with the stored dataset; they change rarely), and the inline report email.

## Older notes (the steps the scripts follow)
1. Pull (HubSpot query_crm_data, lean columns, row-level so it is live; aggregate counts lag records by hours):
   SELECT hs_object_id, firstname, lastname, company, lifecyclestage, hs_v2_date_entered_salesqualifiedlead,
   LEAD.hs_object_id, LEAD.hs_pipeline, LEAD.hs_pipeline_stage, LEAD.hs_lead_disqualification_reason,
   LEAD.hs_v2_date_entered_current_stage, LEAD.disqualified_lead_reengagement_date,
   LEAD.hs_v2_date_entered_unqualified_stage_id_1675714327
   FROM CONTACT WHERE hs_v2_date_entered_salesqualifiedlead IS NOT NULL AND num_associated_deals IS NULL
   ORDER BY hs_object_id ASC LIMIT 500
   Save the rows as data/dq_pull_<date>.tsv (pipe-separated, 12 fields, see the 18 Nov file).
2. Classify: python3 dq.py data/dq_pull_<date>.tsv <today>   (rules live only in dq.py)
3. Checks: rows parsed = rows pulled; contacts = HubSpot count of SQL contacts with no deal; states add up;
   overdue should be 0 (flag, never block publish).
4. Publish: upload dq_dropoff.json, sync_runs.json (append the run), recon.json (control sql_nodeal) as assets;
   write_db batch with if_version.
5. Report the run to the owner.

Rules (agreed): drop-off complete = lead Disqualified AND contact at Engaged. Move date = latest disqualification + 56 days,
or the re-engagement date for a Bad timing lead that has one. Overdue = a day or more past the move date, not at Engaged,
no open lead or deal. Open lead = any lead not Qualified/Disqualified (Strategic Archived/Lost count as closed).
Not yet built: deals, leads, contacts, cohorts, stage history, history log, scheduled run, run report email.

## Deals (full refresh: 288 deals, so no changed-only logic is needed)
1. Pull every deal in one query_crm_data call (LIMIT 500): hs_object_id, dealname, pipeline, dealstage, dealtype, hubspot_owner_id,
   contracted_patient_list_size, patient_list_size, amount, hs_acv, actual_annual_contract_value__acv_, closedate, createdate,
   contract_signed_date, contract_start_date, contract_end_date, standard_mrr, actual_mrr_agreed_new, actual_value_per_patient_calculated,
   commercial_model, hs_deal_stage_probability, hs_forecast_probability, hs_manual_forecast_category, hs_v2_date_entered_current_stage,
   lt_source_category, lt_source_detail_1, ft_source_category, ft_source_detail_1, hs_lastmodifieddate, and the stage-entry dates
   hs_v2_date_entered_appointmentscheduled, _2158769374, _2218635455, _2218635456, _4099842278, _contractsent, _closedwon, _closedlost.
   Save with sync/load.py to data/deals_pull_<date>.json.
2. Rebuild with deals.py (won / open / lost / stage_row / rates). Parity gate first: same deal sets as the live data
   (won 138, open 56, lost 91, Sales stage history 174); differences must be genuine HubSpot changes.
3. Rules: lost = Closed Lost (Sales, Conversion), Closed - Chose eMR, Churned (Lost), and only with a close date.
   In stage history a deal counts as lost only while it is currently Closed Lost (a reopened deal is not lost).
4. Checks: financial-year win rate equals HubSpot (count by stage, aggregate); recon all agree.

## Leads (changed-only, watermark = last run; use the day before for overlap)
1. Count: SELECT hs_pipeline, COUNT(*) FROM LEAD WHERE hs_lastmodifieddate >= '<watermark date>' GROUP BY hs_pipeline.
2. Pull the changed leads (no join; pad with the hs_v2_cumulative_time_in_* / latest_time_in_* / date_exited columns so the result is saved to a file):
   hs_object_id, hs_lead_name, hs_createdate, hs_pipeline, hs_pipeline_stage, hs_lead_label, patient_list_size, hs_primary_contact_id,
   hs_v2_date_entered_current_stage, hs_v2_date_entered_new_stage_id_1318266061, _attempting_stage_id_745667965, _connected_stage_id_2058487257,
   _2218634480, _4992794873, _qualified_stage_id_233247981, _unqualified_stage_id_1675714327, hs_lead_disqualification_reason, hs_lastmodifieddate
   FROM LEAD WHERE hs_lastmodifieddate >= '<watermark>' ORDER BY hs_object_id ASC LIMIT 500. Load with leads.load().
3. Parity gate: leads.mql_fields / row_fields must reproduce the stored rows for every lead that did not move; only real changes may differ.
4. Apply: update stage, stage dates, PuM on mql_leads_a/b and lead_rows_a/b; add new leads (a lead with no contact gets blank source fields);
   REMOVE a lead that has moved pipeline (to Strategic it leaves the MQL data and lead_rows); labels H/W/C/U; rebuild leads and leads_nopum
   from lead_rows (rule proven: rebuilding from the old rows gives zero differences); rebuild opp_src (qualified leads per month).
5. Strategic leads: update stage, since, label and modified date for the changed rows (outreach counts need the Strategic pull).
6. Checks (aggregate by stage vs the dashboard; a one-lead gap means a pipeline move or an aggregate lag, so confirm with a row-level read):
   MQL pipeline stages, total, qualified in the month. Update the lead_* controls from HubSpot's own numbers.


## Dataset shapes (read before building any dataset file)
The dashboard loads a JSON file whose top level is an object with a rows, data or results key holding objects as JUST that list, and drops every other key. So a file like
{asof, counts, rows: [...]} arrives as only the rows and the counts vanish. Never use those three key names (or items) for a list inside an object; use another name
(dq_dropoff uses exceptions). A plain list of row objects is the safest shape for a table (mkt_stage, dq_history, sync_runs, strat_leads). The test harness (harness.js)
now unwraps datasets the same way, so a page test shows what the live page will show. After every publish, also read data/users/me runs in the dashboard store: a dataset
whose rows count is not what you wrote, or that lacks value true when it is an object, was loaded in a different shape than the code expects.

## Contacts
1. Daily entries (aggregates; proven equal to the stored series for every day 26 Oct to 16 Nov): for each of New (hs_v2_date_entered_lead),
   Engaged (hs_v2_date_entered_2207373534) and MQL (hs_v2_date_entered_marketingqualifiedlead):
   SELECT DATE_TRUNC(<prop>, 'DAY'), COUNT(*) FROM CONTACT WHERE <prop> >= '<window start>' GROUP BY DATE_TRUNC(<prop>, 'DAY').
   Replace the stored window in mkt_daily (re-read about three weeks so late changes are caught).
2. Stage totals: SELECT lifecyclestage, COUNT(*) FROM CONTACT GROUP BY lifecyclestage -> mkt_daily.now and the contacts_* controls.
3. MQL contacts: read every contact with an MQL date (2 pages, ordered by id, padded so the result is saved to a file) with lifecyclestage and
   the stage-entry dates. Update st in mkt_mql and stage, mql, sqlD, oppD, custD in mql_rows_a/b. A contact in the stored list but not in HubSpot
   was merged: check hs_merged_object_ids on the surviving record, then remove the row (17 Nov: 261228945597 merged into 927493994740).
4. SQL cohort (cohort_sqldrop): from the SQL-with-no-deal pull (contact fields + createdate, MQL/SQL/Opportunity/Customer dates) joined to dq.py states.
   Documented rule: dropped = disqualified lead (MQL or Prospecting pipeline) or lifecycle moved back before SQL; still open = at SQL with no
   disqualified lead; third field = dropped with a disqualified lead. Controls: coh_sqlnodeal, coh_sqldq (aggregate with both DQ stage ids).
5. Aggregates by lifecycle can lag record changes by hours; use row-level reads for anything that must be current.
6. Contact cohort (mkt_cohort): for each month of entering New (DATE_TRUNC(hs_v2_date_entered_lead,'MONTH')) count contacts: all (N), with an Engaged date (E),
   with an MQL date (M), with both (EM), and the same four restricted to deliverable contacts:
   email IS NOT NULL AND (hs_email_optout IS NULL OR = 'false') AND (hs_email_bounce IS NULL OR = 0). Proven equal to the stored months apart from real changes.
   Daily rows: the same by DAY since the window start. Stage totals now: deliverable New and Engaged (lifecyclestage = 'lead' / '2207373534').
7. Source and job-role breakdowns (mkt_chan, mkt_role and the _d daily files): GROUP BY month (or day) and source_category / job_role_standardised for both
   hs_v2_date_entered_lead (new) and hs_v2_date_entered_2207373534 (engaged). Label map: 'Sales/Customer Success (Sales)' = Sales, 'Website (Direct Traffic)' = Direct Traffic,
   'Email Referral (Email Marketing)' = Email Marketing, 'Direct Meeting Link (Meeting Link)' = Meeting Link, Unassigned role = No job role. Re-read two months for parity.
8. Daily drop-off record: append one row to dq_history each run (date, dropped, waiting, held, overdue, active, none, total).
9. Summaries (all proven equal to HubSpot before replacing): mql_stage = MQL month by current lifecycle label from the 734 MQL contact rows; mql_src =
   GROUP BY MQL month, hs_analytics_source (re-read, update only changed rows); sql_src = lead rows by month of the Discovery Call Scheduled date; deal_lastc =
   deals with notes_last_contacted that are open, or closed with a close date from 1 Jan 2025 (221 on 18 Nov); mql_action and mkt_mql_lt = drop contacts merged away.
   Checked and unchanged: cust_src, deal_org (a deal with any Group company is Group), svc_churn, churn, event_deals (contacts by um_source_detail_1 and
   Sales-pipeline deals on contacts with source_category Event), pum_models (companies by current_subscription).
10. Strategic (strat_leads): per lead, out = hs_lead_outreach_activity_count, first = hs_lead_first_outreach_date, mod = hs_lastmodifieddate (UK date),
   eng (shown as the Last activity column) = the lead's Last Activity Date (hs_last_activity_date), blank when HubSpot has none.
11. Stage durations (cohort_days), worked from HubSpot dates only, by month the contact entered New: read every contact that reached SQL with its New, MQL, SQL dates
   (padded query so the result saves to a file) and every Sales-pipeline deal linked to those contacts (CONTACT join DEAL: deal id, created, close, stage).
   MQL to SQL = MQL date to SQL date (SQL on or after MQL). SQL to Opportunity = SQL date to the first Sales deal created (contacts whose first deal predates SQL are
   left out). Opportunity to Won = that first deal created to closed won (only when that deal is won). Always verify: every deal date against the deal pull,
   and a few contacts worked by hand from get_crm_objects. Do not skip publishing because it differs from the old table: HubSpot is the source of truth.
12. Run report (always check the live page too, see Dataset shapes): after every run, send a plain-text report to naseef.al-mustafa@lalu.co.uk with the Gmail send_message tool (checks, what changed, what is open, link).
13. Contacts by stage (mkt_stage, feeds the Contacts by stage table on the Marketing page). One row per stage (New = lifecyclestage 'lead', Engaged = '2207373534',
   MQL = 'marketingqualifiedlead'): n = SELECT lifecyclestage, COUNT(*) ... GROUP BY lifecyclestage; nd = the same restricted to deliverable contacts
   (email IS NOT NULL AND (hs_email_optout IS NULL OR = 'false') AND (hs_email_bounce IS NULL OR = 0)); days = AVG(hs_v2_time_in_current_stage) in milliseconds divided by
   86,400,000, rounded to one decimal. Pull all three in the same run as the stage totals so mkt_daily.now, mkt_cohort.now (new, newd, eng, engd) and mkt_stage agree.
   Six controls in recon (stage_new, stage_eng, stage_mql, stage_new_d, stage_eng_d, stage_mql_d) take the HubSpot figures from that pull.
   The Entered in the Period overlay needs no new pull: it reads the daily entry counts in mkt_daily (step 1).
14. Conversion funnel (Marketing page): plain stages, each a share of the contacts that entered New in the Period (Entered New, Engaged = reached Engaged at any time, MQL, SQL and Opportunity = reached that lifecycle stage at any time). It follows the
   first-touch source filter (mksrc), the job role filter (mkrole) and an Exclude imports switch in the card (param mkximp, with a chip in the filter bar); a selected source overrides the
   switch; a source and a role together show a message because the counts for that combination are not stored. With no filter the bars come from mkt_cohort (N, E, M, deliverable). With a filter:
   source = mkt_chan new (N) and mkt_fnl es (E); job role = mkt_role new (N) and mkt_fnl er (E); excluding imports = all sources except Import in those two; excluding imports with a role =
   mkt_fnl nr (N) and er2 (E). MQL, the Engaged-after-MQL count and the disqualified drop-off always come from the contact rows in mkt_mql with the disqualified leads in mql_leads_a/b, filtered the
   same way. The note under the funnel is three short sentences. It works for any Period, including days. The funnel ignores the other marketing filters.
15. Funnel data (mkt_fnl months, mkt_fnl_d days since the window start; keys es, er, nr, er2 and never rows, data or results). Each series is [period, key, count] from aggregates grouped by
   DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH' or 'DAY'): es = contacts that reached Engaged (hs_v2_date_entered_2207373534 not null) by source_category; er = the same by job_role_standardised;
   nr = contacts that entered New with (source_category IS NULL OR source_category != 'Import') by job role; er2 = those that also reached Engaged, by job role. Source labels use the usual map
   (see step 7) and Unassigned role = No job role. Keep only non-zero rows. Each run re-pull the months in the window (new months and any late changes) and the days since the window start; the daily
   Engaged series are empty while no recent contact has reached Engaged. Cross-checks to run every time: es and er each sum, per month, to the Engaged count in mkt_cohort; nr sums to all New minus Import
   in mkt_chan; er2 sums to es minus Import. Four recon controls (fnl_e_src, fnl_e_role, fnl_ni_n, fnl_ni_e) take their HubSpot totals from four plain COUNT queries. The page now carries 79 checks.
16. SQL and Opportunity (Contacts by stage rows and the SQL and Opportunity bars of the Conversion funnel). One contact-level pull (padded so it saves to a file): every contact with
   hs_v2_date_entered_salesqualifiedlead or hs_v2_date_entered_opportunity not null, with hs_v2_date_entered_lead (New date), those two dates, lifecyclestage, source_category and
   job_role_standardised. It becomes mkt_sqo, a plain list of rows {id, new, sql, opp, src, role} (UK dates, source labels mapped as in step 7, Unassigned role = blank). The funnel counts, for
   the Period, contacts whose New date is in the Period (and that pass the source, role and Exclude imports filters) with an sql date (SQL bar) or an opp date (Opportunity bar); the stage table's
   Entered the stage in the Period counts rows whose sql or opp date is in the Period. Contacts with no New date are kept for the stage table but not the funnel. mkt_stage gets two more rows
   (SQL = lifecyclestage salesqualifiedlead, Opportunity = opportunity) from the same three aggregates as the other stages (step 13). Controls: stage_sql, stage_opp, stage_sql_d, stage_opp_d, and
   sqo_sql and sqo_opp (rows with an sql or opp date, against two plain COUNT queries). Check: rows at SQL and Opportunity now equal the lifecycle counts, and the SQL cohort by New month equals the
   stage-duration table (cohort_days column 2). The page now carries 85 checks.
17. Full sync order (19 Nov): drop-off (changed-only check of contacts and leads modified since the last pull, then classify with today's date), deals (full pull, build_deals.py then keep each deal in its stored shard position),
   deal controls (won by pipeline, won sums, open by pipeline with the coalesced PuM, lost by stage, FY query), leads (changed-only pull, apply_leads.py rules: MQL leads update, Prospecting leads in lead_rows with pl, Strategic from its own pull;
   leads = lead_rows by created month and stage, leads_nopum = rows with no PuM, opp_src = MQL leads with a Qualified date by month), contacts (daily series since the window start, all-time totals check, stage totals, MQL list, SQL or
   Opportunity contacts, cohort months, breakdowns for the months that changed, funnel data, deal cohort for the recent months), summaries, publish, read back, email.
   Rules learned: (a) dates are UK dates (Europe/London); a UTC date is a day early for the nightly 23:00 UTC workflows. (b) a contact whose lifecycle is reset has its Date entered Engaged moved to the reset date, so old days lose an entry:
   re-pull the daily series for the months where the monthly source total no longer equals the daily total. (c) a merged contact disappears from HubSpot and from every count: compare the stored daily series totals with the all-time COUNT
   (SUM of CASE ... IS NOT NULL works on a plain CONTACT query) and re-pull the days of any month that differs. (d) SUM(CASE ...) over a contact-lead join counts one lead per contact: use a WHERE filter for lead counts.
   (e) the OR-window form of a monthly query still returns every month between the first and last, with zeros; use one window.
18. Contacts by stage filters (mkt_stage_x: a plain list of {k, st, g, n, nd, d}, k = role | src | nir for job role, first-touch source and non-import by job role). Pulled by the six x_* queries in queries.sql in the same minute as the stage totals (the API allows two group-by dimensions, so a source with a job role is not available and the table says so). Checks: each breakdown sums to the stage totals (count and deliverable), nir equals the totals minus Import, and the weighted average days match the stage averages to a tenth of a day. Controls: stagex_src_n, stagex_role_n, stagex_src_nd, stagex_role_nd. The page now carries 89 checks. A stage total that moves between pulls is HubSpot lifecycle lag: always refresh the totals with the breakdowns.
19. Lessons from 20 Nov. (a) Padding a query with extra columns does not make the tool save a joined result to a file: an 84-row, 80-column drop-off pull came back inline at 115,000 characters. Keep the drop-off pull to its 13 columns (about 20,000 characters) and merge by contact: add or replace the lines of contacts whose lead or lifecycle changed, then check the contact count against ctl_sql_nodeal. (b) A lead deleted in HubSpot never appears in a changed-leads pull. After applying changes compare the MQL pipeline stage counts with ctl_lead_stages; a difference means a deleted or moved lead: list that stage's ids from HubSpot and drop the ids the dashboard has but HubSpot does not. (c) A contact that newly reaches SQL with no deal is a new row in the drop-off pull (count check catches it). (d) Never run the same long query twice for the same data; read the saved file instead.
20. No primary contact (23 Nov). HubSpot cannot always set a primary contact on a lead, so a lead with no hs_primary_contact_id takes its source and job role from its associated contacts (query LEAD joined to CONTACT: source_category, um_source_detail_1, hs_latest_source, hs_latest_source_data_1, job_role_standardised). With several contacts that agree, use them; where they differ, use the first and say so. A latest touch with no category in the dashboard list (for example OFFLINE / EXTENSION) is stored as Other. A lead with no associated contact stays blank. 5 of 729 MQL-pipeline leads were in this state: Spilsby Surgery and The St James Medical Practice (no contact at all), Elm Tree Surgery, Hart Health Partnership - Fleet Medical Centre and The Ridings Medical Group.
21. MQL basis (23 Nov, agreed with the user). MQLs generated on the Marketing tab are the MQL pipeline leads created in the period, at any stage; a new lead is a new MQL even on a returning contact. A lead whose Marketing Lead Source says freemium conversion is listed but not counted. The contact figure (contacts whose first MQL date is in the period) is shown beside it. Attribution comes from the lead (marketing_lead_source, marketing_lead_source_detail_1, and the 'other' text) where recorded; query lead_attr returns those leads each sync and they are stored on the MQL lead row as as, ad and fz. Leads created automatically (email campaigns) have no lead attribution, so they show the contact's latest touch. Add any new row to mql_leads_a or mql_leads_b with its as and ad when the lead is new. Naming (23 Nov, after the user changed the picklist): Marketing Lead Source now has Paid Media, Organic, Event, Webinar, Website, Email Referral (label Referral), Other, Email campaign, Prospecting, Previous customer, Inbound enquiry and Conversion (Freemium & PAYG). The query returns the stored value, so Email Referral is displayed as Referral by the page. A lead is not an MQL when its source is Conversion (Freemium & PAYG): store that value in as and the page leaves it out (the typed 'freemium' text still sets fz as a fallback).
Not rebuilt: nothing outstanding in the sync itself. Not possible from this chat: an automatic daily run (it runs when you say "run sync").


Lesson 22 (23 Nov): never type a dataset value or a reconciliation control by hand. Save the HubSpot pull as a file, build the dataset from it with sync.build_pum_models, and take the control from a second, differently shaped pull (ctl_pum_by_stage.tsv) with sync.pum_controls_from_pull. If the two disagree, stop and say so. The rule for PuM by product is: a company counts if it has a Commercial Model and is not at Opportunity or Past Customer.

24. 24 Nov: three lessons from the full sync. (a) The drop-off pull is saved as the raw HubSpot table (dq_full_raw.tsv) and converted with dq_convert.py into the pipe format dq.py reads, keeping stored names and companies; a changed-only drop-off pull is not enough, pull the full list. (b) mkt_daily.now (stage totals) and mkt_stage_x are not built by sync.py build: set now from c_stage_totals, and run build_stage_x.py on the six x_* pulls. (c) The funnel series (f_es, f_er, f_er2) must be re-pulled from 2025-04-01 whenever the Engaged reset has run, because it adds Engaged contacts to old New months; check each month against k_E. Also: keep the sync2 folder and the dashboard working files copied to /mnt/user-data/outputs, the working folder is wiped between turns.
