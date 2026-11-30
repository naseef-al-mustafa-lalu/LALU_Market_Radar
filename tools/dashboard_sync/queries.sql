-- LALU dashboard sync: every HubSpot query, named, with its parameters and the file the result is saved as.
-- Run each with query_crm_data. A result saved to a file (large result) is copied with:  python3 sync.py save <name> [path]
-- An inline result (aggregates) is saved with:  python3 sync.py paste <name>   (reads the TSV text from stdin)
-- Parameters: {{today}} UK date, {{watermark}} last sync date minus 1 day, {{window}} first day of the rolling day window (3 weeks back),
--             {{month_from}} first month still re-read (the month before the previous month), {{fy_from}}/{{fy_to}} financial year.
-- "kind": file = row-level, saved by the tool; tsv = aggregate text pasted.  "order" is the order to run them in.

-- name: dq_changed | kind: file | order: 1 | out: dq_changed.json
SELECT hs_object_id, firstname, lastname, company, lifecyclestage, hs_v2_date_entered_salesqualifiedlead, LEAD.hs_object_id, LEAD.hs_pipeline, LEAD.hs_pipeline_stage, LEAD.hs_lead_disqualification_reason, LEAD.hs_v2_date_entered_current_stage, LEAD.disqualified_lead_reengagement_date, LEAD.hs_v2_date_entered_unqualified_stage_id_1675714327, lastmodifieddate, LEAD.hs_lastmodifieddate FROM CONTACT WHERE hs_v2_date_entered_salesqualifiedlead IS NOT NULL AND num_associated_deals IS NULL AND (lastmodifieddate >= '{{watermark}}' OR LEAD.hs_lastmodifieddate >= '{{watermark}}') ORDER BY hs_object_id ASC LIMIT 500

-- name: dq_full | kind: tsv | order: 1 | out: dq_full.tsv | note: full pull, only when the changed rows are not enough (first run, or the total below differs)
SELECT hs_object_id, firstname, lastname, company, lifecyclestage, hs_v2_date_entered_salesqualifiedlead, LEAD.hs_object_id, LEAD.hs_pipeline, LEAD.hs_pipeline_stage, LEAD.hs_lead_disqualification_reason, LEAD.hs_v2_date_entered_current_stage, LEAD.disqualified_lead_reengagement_date, LEAD.hs_v2_date_entered_unqualified_stage_id_1675714327 FROM CONTACT WHERE hs_v2_date_entered_salesqualifiedlead IS NOT NULL AND num_associated_deals IS NULL ORDER BY hs_object_id ASC LIMIT 500

-- name: ctl_sql_nodeal | kind: tsv | order: 1 | out: ctl_sql_nodeal.tsv
SELECT COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_salesqualifiedlead IS NOT NULL AND num_associated_deals IS NULL

-- name: deals_full | kind: file | order: 2 | out: deals_full.json
SELECT hs_object_id, dealname, pipeline, dealstage, dealtype, hubspot_owner_id, contracted_patient_list_size, patient_list_size, amount, hs_acv, actual_annual_contract_value__acv_, closedate, createdate, contract_signed_date, contract_start_date, contract_end_date, standard_mrr, actual_mrr_agreed_new, actual_value_per_patient_calculated, commercial_model, hs_deal_stage_probability, hs_forecast_probability, hs_manual_forecast_category, hs_v2_date_entered_current_stage, lt_source_category, lt_source_detail_1, ft_source_category, ft_source_detail_1, hs_lastmodifieddate, hs_v2_date_entered_appointmentscheduled, hs_v2_date_entered_2158769374, hs_v2_date_entered_2218635455, hs_v2_date_entered_2218635456, hs_v2_date_entered_4099842278, hs_v2_date_entered_contractsent, hs_v2_date_entered_closedwon, hs_v2_date_entered_closedlost FROM DEAL ORDER BY hs_object_id ASC LIMIT 500

-- name: ctl_won_by_pipeline | kind: tsv | order: 2 | out: ctl_won_by_pipeline.tsv
SELECT pipeline, COUNT(*), SUM(amount), SUM(contracted_patient_list_size) FROM DEAL WHERE hs_is_closed_won = true GROUP BY pipeline

-- name: ctl_won_sums | kind: tsv | order: 2 | out: ctl_won_sums.tsv
SELECT SUM(hs_acv), SUM(actual_annual_contract_value__acv_), SUM(standard_acv), SUM(standard_mrr), SUM(actual_mrr_agreed_new), SUM(actual_mrr_agreed), SUM(amount) FROM DEAL WHERE hs_is_closed_won = true AND closedate >= '2025-01-01'

-- name: ctl_open_by_pipeline | kind: tsv | order: 2 | out: ctl_open_by_pipeline.tsv
SELECT pipeline, COUNT(*), SUM(amount), SUM(patient_list_size), SUM(contracted_patient_list_size) FROM DEAL WHERE hs_is_closed = false GROUP BY pipeline

-- name: ctl_open_pum | kind: tsv | order: 2 | out: ctl_open_pum.tsv | note: PuM as the dashboard counts it (contracted, else patient list)
SELECT pipeline, COUNT(*), SUM(CASE WHEN contracted_patient_list_size IS NOT NULL THEN contracted_patient_list_size ELSE patient_list_size END) FROM DEAL WHERE hs_is_closed = false GROUP BY pipeline

-- name: ctl_lost_by_stage | kind: tsv | order: 2 | out: ctl_lost_by_stage.tsv
SELECT pipeline, dealstage, COUNT(*) FROM DEAL WHERE hs_is_closed = true AND hs_is_closed_won = false AND closedate IS NOT NULL GROUP BY pipeline, dealstage

-- name: ctl_fy | kind: tsv | order: 2 | out: ctl_fy.tsv
SELECT COUNT(*), SUM(CASE WHEN hs_is_closed_won = true THEN 1 ELSE 0 END), SUM(CASE WHEN hs_is_closed = true AND hs_is_closed_won = false THEN 1 ELSE 0 END), SUM(CASE WHEN hs_is_closed_won = true THEN contracted_patient_list_size ELSE 0 END) FROM DEAL WHERE pipeline = 'default' AND createdate >= '{{fy_from}}' AND createdate < '{{fy_to}}'

-- name: deal_lastc | kind: file | order: 2 | out: deal_lastc.json
SELECT hs_object_id, notes_last_contacted, closedate, createdate, hs_lastmodifieddate, dealstage, pipeline, hs_v2_date_entered_current_stage, hs_v2_time_in_current_stage, hs_v2_cumulative_time_in_appointmentscheduled, hs_v2_latest_time_in_appointmentscheduled, hs_v2_date_entered_appointmentscheduled, hs_v2_date_entered_2158769374, hs_v2_date_entered_2218635455, hs_v2_date_entered_2218635456, hs_v2_date_entered_4099842278, hs_v2_date_entered_contractsent, hs_v2_date_entered_closedwon, hs_v2_date_entered_closedlost, dealname, amount FROM DEAL WHERE notes_last_contacted IS NOT NULL ORDER BY hs_object_id ASC LIMIT 500

-- name: leads_count | kind: tsv | order: 3 | out: leads_count.tsv
SELECT hs_pipeline, COUNT(*) FROM LEAD WHERE hs_lastmodifieddate >= '{{watermark}}' GROUP BY hs_pipeline

-- name: leads_changed | kind: file | order: 3 | out: leads_changed.json
SELECT hs_object_id, hs_lead_name, hs_createdate, hs_pipeline, hs_pipeline_stage, hs_lead_label, patient_list_size, hs_primary_contact_id, hs_v2_date_entered_current_stage, hs_v2_date_entered_new_stage_id_1318266061, hs_v2_date_entered_attempting_stage_id_745667965, hs_v2_date_entered_connected_stage_id_2058487257, hs_v2_date_entered_2218634480, hs_v2_date_entered_4992794873, hs_v2_date_entered_qualified_stage_id_233247981, hs_v2_date_entered_unqualified_stage_id_1675714327, hs_lead_disqualification_reason, hs_lastmodifieddate, hs_v2_cumulative_time_in_new_stage_id_1318266061, hs_v2_cumulative_time_in_attempting_stage_id_745667965, hs_v2_cumulative_time_in_connected_stage_id_2058487257, hs_v2_cumulative_time_in_2218634480, hs_v2_cumulative_time_in_4992794873, hs_v2_latest_time_in_new_stage_id_1318266061, hs_v2_latest_time_in_attempting_stage_id_745667965, hs_v2_latest_time_in_connected_stage_id_2058487257, hs_v2_date_exited_new_stage_id_1318266061, hs_v2_date_exited_attempting_stage_id_745667965, hs_v2_date_exited_connected_stage_id_2058487257 FROM LEAD WHERE hs_lastmodifieddate >= '{{watermark}}' ORDER BY hs_object_id ASC LIMIT 500

-- name: strat_pull | kind: tsv | order: 3 | out: strat_pull.tsv
SELECT hs_object_id, hs_lead_name, hs_createdate, hs_pipeline_stage, hs_lead_label, patient_list_size, hs_v2_date_entered_current_stage, hubspot_owner_id, hs_lead_outreach_activity_count, hs_lead_first_outreach_date, hs_last_activity_date, hs_lastmodifieddate, CONTACT.firstname, CONTACT.lastname, CONTACT.company, CONTACT.source_category, CONTACT.um_source_detail_1, CONTACT.job_role_standardised FROM LEAD WHERE hs_pipeline = '3996662008' ORDER BY hs_object_id ASC LIMIT 100

-- name: ctl_lead_stages | kind: tsv | order: 3 | out: ctl_lead_stages.tsv
SELECT hs_pipeline_stage, COUNT(*) FROM LEAD WHERE hs_pipeline = 'lead-pipeline-id' GROUP BY hs_pipeline_stage

-- name: ctl_lead_qual_month | kind: tsv | order: 3 | out: ctl_lead_qual_month.tsv
SELECT COUNT(*) FROM LEAD WHERE hs_pipeline = 'lead-pipeline-id' AND hs_v2_date_entered_qualified_stage_id_233247981 >= '{{month_start}}'

-- name: ctl_strat_stages | kind: tsv | order: 3 | out: ctl_strat_stages.tsv
SELECT hs_pipeline_stage, COUNT(*) FROM LEAD WHERE hs_pipeline = '3996662008' GROUP BY hs_pipeline_stage

-- name: c_daily_new | kind: tsv | order: 4 | out: c_daily_new.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'DAY'), COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '{{window}}' GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'DAY') ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'DAY') ASC

-- name: c_daily_engaged | kind: tsv | order: 4 | out: c_daily_engaged.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_2207373534, 'DAY'), COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_2207373534 >= '{{window}}' GROUP BY DATE_TRUNC(hs_v2_date_entered_2207373534, 'DAY') ORDER BY DATE_TRUNC(hs_v2_date_entered_2207373534, 'DAY') ASC

-- name: c_daily_mql | kind: tsv | order: 4 | out: c_daily_mql.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_marketingqualifiedlead, 'DAY'), COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_marketingqualifiedlead >= '{{window}}' GROUP BY DATE_TRUNC(hs_v2_date_entered_marketingqualifiedlead, 'DAY') ORDER BY DATE_TRUNC(hs_v2_date_entered_marketingqualifiedlead, 'DAY') ASC

-- name: c_alltime | kind: tsv | order: 4 | out: c_alltime.tsv | note: whole-history check; if a total differs from the stored daily series, re-pull the days of the month that differs
SELECT SUM(CASE WHEN hs_v2_date_entered_lead IS NOT NULL THEN 1 ELSE 0 END), SUM(CASE WHEN hs_v2_date_entered_2207373534 IS NOT NULL THEN 1 ELSE 0 END), SUM(CASE WHEN hs_v2_date_entered_marketingqualifiedlead IS NOT NULL THEN 1 ELSE 0 END), SUM(CASE WHEN hs_v2_date_entered_salesqualifiedlead IS NOT NULL THEN 1 ELSE 0 END), SUM(CASE WHEN hs_v2_date_entered_opportunity IS NOT NULL THEN 1 ELSE 0 END) FROM CONTACT

-- name: c_stage_totals | kind: tsv | order: 4 | out: c_stage_totals.tsv
SELECT lifecyclestage, COUNT(*), AVG(hs_v2_time_in_current_stage) FROM CONTACT WHERE lifecyclestage = 'lead' OR lifecyclestage = '2207373534' OR lifecyclestage = 'marketingqualifiedlead' OR lifecyclestage = 'salesqualifiedlead' OR lifecyclestage = 'opportunity' GROUP BY lifecyclestage

-- name: c_stage_deliverable | kind: tsv | order: 4 | out: c_stage_deliverable.tsv
SELECT lifecyclestage, COUNT(*) FROM CONTACT WHERE (lifecyclestage = 'lead' OR lifecyclestage = '2207373534' OR lifecyclestage = 'marketingqualifiedlead' OR lifecyclestage = 'salesqualifiedlead' OR lifecyclestage = 'opportunity') AND email IS NOT NULL AND (hs_email_optout IS NULL OR hs_email_optout = 'false') AND (hs_email_bounce IS NULL OR hs_email_bounce = 0) GROUP BY lifecyclestage

-- name: c_mql_p1 | kind: file | order: 5 | out: c_mql_p1.json
SELECT hs_object_id, lifecyclestage, hs_v2_date_entered_marketingqualifiedlead, hs_v2_date_entered_salesqualifiedlead, hs_v2_date_entered_opportunity, hs_v2_date_entered_customer, hs_v2_date_entered_lead, hs_v2_date_entered_2207373534, hs_v2_date_exited_marketingqualifiedlead, hs_v2_date_exited_salesqualifiedlead, hs_v2_date_exited_2207373534, hs_v2_date_exited_lead, hs_v2_cumulative_time_in_marketingqualifiedlead, hs_v2_latest_time_in_marketingqualifiedlead, hs_v2_cumulative_time_in_salesqualifiedlead, lastmodifieddate, createdate FROM CONTACT WHERE hs_v2_date_entered_marketingqualifiedlead IS NOT NULL ORDER BY hs_object_id ASC LIMIT 500

-- name: c_mql_p2 | kind: file | order: 5 | out: c_mql_p2.json | note: same as c_mql_p1 with AND hs_object_id > <last id of page 1>
SELECT hs_object_id, lifecyclestage, hs_v2_date_entered_marketingqualifiedlead, hs_v2_date_entered_salesqualifiedlead, hs_v2_date_entered_opportunity, hs_v2_date_entered_customer, hs_v2_date_entered_lead, hs_v2_date_entered_2207373534, hs_v2_date_exited_marketingqualifiedlead, hs_v2_date_exited_salesqualifiedlead, hs_v2_date_exited_2207373534, hs_v2_date_exited_lead, hs_v2_cumulative_time_in_marketingqualifiedlead, hs_v2_latest_time_in_marketingqualifiedlead, hs_v2_cumulative_time_in_salesqualifiedlead, lastmodifieddate, createdate FROM CONTACT WHERE hs_v2_date_entered_marketingqualifiedlead IS NOT NULL AND hs_object_id > {{last_id_p1}} ORDER BY hs_object_id ASC LIMIT 500

-- name: c_sqo | kind: file | order: 5 | out: c_sqo.json
SELECT hs_object_id, hs_v2_date_entered_lead, hs_v2_date_entered_marketingqualifiedlead, hs_v2_date_entered_salesqualifiedlead, hs_v2_date_entered_opportunity, hs_v2_date_entered_customer, lifecyclestage, source_category, job_role_standardised, createdate, num_associated_deals, hs_v2_date_entered_2207373534, hs_v2_date_exited_lead, hs_v2_date_exited_marketingqualifiedlead, hs_v2_date_exited_salesqualifiedlead, hs_v2_date_exited_opportunity, hs_v2_date_exited_2207373534, hs_v2_cumulative_time_in_lead, hs_v2_cumulative_time_in_marketingqualifiedlead, hs_v2_cumulative_time_in_salesqualifiedlead, hs_v2_cumulative_time_in_opportunity, hs_v2_time_in_current_stage, lastmodifieddate, firstname, lastname, email FROM CONTACT WHERE hs_v2_date_entered_salesqualifiedlead IS NOT NULL OR hs_v2_date_entered_opportunity IS NOT NULL ORDER BY hs_object_id ASC LIMIT 500

-- name: c_sqo_deals | kind: tsv | order: 5 | out: c_sqo_deals.tsv | note: changed-only; deals modified since the watermark that are linked to SQL contacts. Compare each pair with data/contact_deals_*.psv
SELECT hs_object_id, createdate, closedate, dealstage, pipeline, hs_lastmodifieddate, CONTACT.hs_object_id FROM DEAL WHERE hs_lastmodifieddate >= '{{watermark}}' AND CONTACT.hs_v2_date_entered_salesqualifiedlead IS NOT NULL ORDER BY hs_object_id ASC LIMIT 200

-- name: ctl_contact_ever | kind: tsv | order: 5 | out: ctl_contact_ever.tsv
SELECT SUM(CASE WHEN hs_v2_date_entered_marketingqualifiedlead IS NOT NULL THEN 1 ELSE 0 END), SUM(CASE WHEN hs_v2_date_entered_salesqualifiedlead IS NOT NULL THEN 1 ELSE 0 END), SUM(CASE WHEN hs_v2_date_entered_opportunity IS NOT NULL THEN 1 ELSE 0 END) FROM CONTACT

-- name: ctl_sqldrop_pop | kind: tsv | order: 5 | out: ctl_sqldrop_pop.tsv
SELECT COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_marketingqualifiedlead IS NOT NULL AND hs_v2_date_entered_salesqualifiedlead IS NOT NULL AND hs_v2_date_entered_opportunity IS NULL AND hs_v2_date_entered_customer IS NULL AND num_associated_deals IS NULL

-- name: ctl_sqldrop_dq | kind: tsv | order: 5 | out: ctl_sqldrop_dq.tsv | note: use WHERE for lead filters; SUM(CASE ...) over a contact-lead join counts one lead per contact
SELECT COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_marketingqualifiedlead IS NOT NULL AND hs_v2_date_entered_salesqualifiedlead IS NOT NULL AND hs_v2_date_entered_opportunity IS NULL AND hs_v2_date_entered_customer IS NULL AND num_associated_deals IS NULL AND LEAD.hs_pipeline_stage = 'unqualified-stage-id'

-- name: k_N | kind: tsv | order: 6 | out: k_N.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '2025-04-01' GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ASC
-- name: k_E | kind: tsv | order: 6 | out: k_E.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '2025-04-01' AND hs_v2_date_entered_2207373534 IS NOT NULL GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ASC
-- name: k_M | kind: tsv | order: 6 | out: k_M.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '2025-04-01' AND hs_v2_date_entered_marketingqualifiedlead IS NOT NULL GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ASC
-- name: k_EM | kind: tsv | order: 6 | out: k_EM.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '2025-04-01' AND hs_v2_date_entered_2207373534 IS NOT NULL AND hs_v2_date_entered_marketingqualifiedlead IS NOT NULL GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ASC
-- name: k_Nd | kind: tsv | order: 6 | out: k_Nd.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '2025-04-01' AND email IS NOT NULL AND (hs_email_optout IS NULL OR hs_email_optout = 'false') AND (hs_email_bounce IS NULL OR hs_email_bounce = 0) GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ASC
-- name: k_Ed | kind: tsv | order: 6 | out: k_Ed.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '2025-04-01' AND hs_v2_date_entered_2207373534 IS NOT NULL AND email IS NOT NULL AND (hs_email_optout IS NULL OR hs_email_optout = 'false') AND (hs_email_bounce IS NULL OR hs_email_bounce = 0) GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ASC
-- name: k_Md | kind: tsv | order: 6 | out: k_Md.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '2025-04-01' AND hs_v2_date_entered_marketingqualifiedlead IS NOT NULL AND email IS NOT NULL AND (hs_email_optout IS NULL OR hs_email_optout = 'false') AND (hs_email_bounce IS NULL OR hs_email_bounce = 0) GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ASC
-- name: k_EMd | kind: tsv | order: 6 | out: k_EMd.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '2025-04-01' AND hs_v2_date_entered_2207373534 IS NOT NULL AND hs_v2_date_entered_marketingqualifiedlead IS NOT NULL AND email IS NOT NULL AND (hs_email_optout IS NULL OR hs_email_optout = 'false') AND (hs_email_bounce IS NULL OR hs_email_bounce = 0) GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ASC
-- name: k_Nd_daily | kind: tsv | order: 6 | out: k_Nd_daily.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'DAY'), COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '{{window}}' AND email IS NOT NULL AND (hs_email_optout IS NULL OR hs_email_optout = 'false') AND (hs_email_bounce IS NULL OR hs_email_bounce = 0) GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'DAY') ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'DAY') ASC

-- name: b_new_src | kind: tsv | order: 7 | out: b_new_src.tsv | note: one window only ({{month_from}} onward); the result lists every month in between with zeros
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), source_category, COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '{{month_from}}' GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), source_category ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ASC
-- name: b_new_role | kind: tsv | order: 7 | out: b_new_role.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), job_role_standardised, COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '{{month_from}}' GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), job_role_standardised ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ASC
-- name: b_eng_src | kind: tsv | order: 7 | out: b_eng_src.tsv | note: entries by the month the contact entered Engaged; start earlier than month_from if a reset moved old entries
SELECT DATE_TRUNC(hs_v2_date_entered_2207373534, 'MONTH'), source_category, COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_2207373534 >= '{{eng_from}}' GROUP BY DATE_TRUNC(hs_v2_date_entered_2207373534, 'MONTH'), source_category ORDER BY DATE_TRUNC(hs_v2_date_entered_2207373534, 'MONTH') ASC
-- name: b_eng_role | kind: tsv | order: 7 | out: b_eng_role.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_2207373534, 'MONTH'), job_role_standardised, COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_2207373534 >= '{{eng_from}}' GROUP BY DATE_TRUNC(hs_v2_date_entered_2207373534, 'MONTH'), job_role_standardised ORDER BY DATE_TRUNC(hs_v2_date_entered_2207373534, 'MONTH') ASC
-- name: b_new_src_d | kind: tsv | order: 7 | out: b_new_src_d.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'DAY'), source_category, COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '{{day_from}}' GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'DAY'), source_category ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'DAY') ASC
-- name: b_eng_src_d | kind: tsv | order: 7 | out: b_eng_src_d.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_2207373534, 'DAY'), source_category, COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_2207373534 >= '{{day_from}}' GROUP BY DATE_TRUNC(hs_v2_date_entered_2207373534, 'DAY'), source_category ORDER BY DATE_TRUNC(hs_v2_date_entered_2207373534, 'DAY') ASC
-- name: b_new_role_d | kind: tsv | order: 7 | out: b_new_role_d.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'DAY'), job_role_standardised, COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '{{day_from}}' GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'DAY'), job_role_standardised ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'DAY') ASC
-- name: b_eng_role_d | kind: tsv | order: 7 | out: b_eng_role_d.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_2207373534, 'DAY'), job_role_standardised, COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_2207373534 >= '{{day_from}}' GROUP BY DATE_TRUNC(hs_v2_date_entered_2207373534, 'DAY'), job_role_standardised ORDER BY DATE_TRUNC(hs_v2_date_entered_2207373534, 'DAY') ASC

-- name: f_es | kind: tsv | order: 8 | out: f_es.tsv | note: funnel data: contacts that entered New in a month and reached Engaged, by source. er = same by job role; nr = non-import entered New by role; er2 = non-import reached Engaged by role
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), source_category, COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '{{month_from}}' AND hs_v2_date_entered_2207373534 IS NOT NULL GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), source_category ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ASC
-- name: f_er | kind: tsv | order: 8 | out: f_er.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), job_role_standardised, COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '{{month_from}}' AND hs_v2_date_entered_2207373534 IS NOT NULL GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), job_role_standardised ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ASC
-- name: f_nr | kind: tsv | order: 8 | out: f_nr.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), job_role_standardised, COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '{{month_from}}' AND (source_category IS NULL OR source_category != 'Import') GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), job_role_standardised ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ASC
-- name: f_er2 | kind: tsv | order: 8 | out: f_er2.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), job_role_standardised, COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '{{month_from}}' AND hs_v2_date_entered_2207373534 IS NOT NULL AND (source_category IS NULL OR source_category != 'Import') GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH'), job_role_standardised ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'MONTH') ASC
-- name: f_nr_d | kind: tsv | order: 8 | out: f_nr_d.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_lead, 'DAY'), job_role_standardised, COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '{{window}}' AND (source_category IS NULL OR source_category != 'Import') GROUP BY DATE_TRUNC(hs_v2_date_entered_lead, 'DAY'), job_role_standardised ORDER BY DATE_TRUNC(hs_v2_date_entered_lead, 'DAY') ASC
-- name: ctl_f_e | kind: tsv | order: 8 | out: ctl_f_e.tsv
SELECT COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '2025-04-01' AND hs_v2_date_entered_2207373534 IS NOT NULL
-- name: ctl_f_ni_n | kind: tsv | order: 8 | out: ctl_f_ni_n.tsv
SELECT COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '2025-04-01' AND (source_category IS NULL OR source_category != 'Import')
-- name: ctl_f_ni_e | kind: tsv | order: 8 | out: ctl_f_ni_e.tsv
SELECT COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_lead >= '2025-04-01' AND hs_v2_date_entered_2207373534 IS NOT NULL AND (source_category IS NULL OR source_category != 'Import')

-- name: dc_linked | kind: tsv | order: 9 | out: dc_linked.tsv | note: deal cohort, by the month the contact was created
SELECT DATE_TRUNC(createdate, 'MONTH'), COUNT(hs_object_id) FROM CONTACT WHERE hs_v2_date_entered_marketingqualifiedlead > '2020-01-01' AND DEAL.pipeline = 'default' AND createdate >= '{{month_from}}' GROUP BY DATE_TRUNC(createdate, 'MONTH') ORDER BY DATE_TRUNC(createdate, 'MONTH') ASC
-- name: dc_won | kind: tsv | order: 9 | out: dc_won.tsv
SELECT DATE_TRUNC(createdate, 'MONTH'), COUNT(hs_object_id) FROM CONTACT WHERE hs_v2_date_entered_marketingqualifiedlead > '2020-01-01' AND DEAL.pipeline = 'default' AND DEAL.dealstage = 'closedwon' AND createdate >= '{{month_from}}' GROUP BY DATE_TRUNC(createdate, 'MONTH') ORDER BY DATE_TRUNC(createdate, 'MONTH') ASC
-- name: dc_lost | kind: tsv | order: 9 | out: dc_lost.tsv
SELECT DATE_TRUNC(createdate, 'MONTH'), COUNT(hs_object_id) FROM CONTACT WHERE hs_v2_date_entered_marketingqualifiedlead > '2020-01-01' AND DEAL.pipeline = 'default' AND DEAL.dealstage = 'closedlost' AND createdate >= '{{month_from}}' GROUP BY DATE_TRUNC(createdate, 'MONTH') ORDER BY DATE_TRUNC(createdate, 'MONTH') ASC
-- name: dc_dq | kind: tsv | order: 9 | out: dc_dq.tsv
SELECT DATE_TRUNC(createdate, 'MONTH'), COUNT(hs_object_id) FROM CONTACT WHERE hs_v2_date_entered_marketingqualifiedlead > '2020-01-01' AND LEAD.hs_pipeline_stage = 'unqualified-stage-id' AND createdate >= '{{month_from}}' GROUP BY DATE_TRUNC(createdate, 'MONTH') ORDER BY DATE_TRUNC(createdate, 'MONTH') ASC

-- name: s_cust_src | kind: tsv | order: 10 | out: s_cust_src.tsv
SELECT DATE_TRUNC(hs_v2_date_entered_customer, 'MONTH'), hs_analytics_source, COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_customer >= '{{month_from}}' GROUP BY DATE_TRUNC(hs_v2_date_entered_customer, 'MONTH'), hs_analytics_source ORDER BY DATE_TRUNC(hs_v2_date_entered_customer, 'MONTH') ASC
-- name: s_mql_src | kind: tsv | order: 10 | out: s_mql_src.tsv | note: only when MQL-ever changed
SELECT DATE_TRUNC(hs_v2_date_entered_marketingqualifiedlead, 'MONTH'), hs_analytics_source, COUNT(*) FROM CONTACT WHERE hs_v2_date_entered_marketingqualifiedlead >= '2025-04-01' GROUP BY DATE_TRUNC(hs_v2_date_entered_marketingqualifiedlead, 'MONTH'), hs_analytics_source ORDER BY DATE_TRUNC(hs_v2_date_entered_marketingqualifiedlead, 'MONTH') ASC
-- name: s_churn | kind: tsv | order: 10 | out: s_churn.tsv
SELECT DATE_TRUNC(date_churned, 'MONTH'), current_subscription, COUNT(*), SUM(contracted_patient_list_size) FROM SERVICE WHERE date_churned >= '2025-02-01' GROUP BY DATE_TRUNC(date_churned, 'MONTH'), current_subscription ORDER BY DATE_TRUNC(date_churned, 'MONTH') ASC
-- name: s_event_contacts | kind: tsv | order: 10 | out: s_event_contacts.tsv
SELECT um_source_detail_1, COUNT(*) FROM CONTACT WHERE source_category = 'Event' GROUP BY um_source_detail_1 ORDER BY COUNT(*) DESC
-- name: s_event_deals | kind: tsv | order: 10 | out: s_event_deals.tsv
SELECT hs_object_id, dealstage, createdate, closedate, amount, contracted_patient_list_size, patient_list_size, CONTACT.um_source_detail_1, CONTACT.hs_v2_date_entered_marketingqualifiedlead FROM DEAL WHERE pipeline = 'default' AND CONTACT.source_category = 'Event' ORDER BY hs_object_id ASC LIMIT 100
-- name: s_pum_models | kind: tsv | order: 10 | out: s_pum_models.tsv | note: companies at the Opportunity lifecycle stage are not counted (4 on All reports on 19 Nov); three Freemium companies at New or Merged/Closed are counted as customers for now (agreed 19 Nov), so Freemium stays 177; the contracted size comes from closed-won deals
SELECT current_subscription, COUNT(*), SUM(patient_list_size) FROM COMPANY WHERE current_subscription IS NOT NULL AND (lifecyclestage IS NULL OR (lifecyclestage != 'opportunity' AND lifecyclestage != '4726262995')) GROUP BY current_subscription
-- name: s_deal_org | kind: tsv | order: 10 | out: s_deal_org.tsv | note: only when the open deals changed; a deal with any Group company is Group
SELECT hs_object_id, COMPANY.org_type FROM DEAL WHERE hs_is_closed = false ORDER BY hs_object_id ASC LIMIT 200

-- name: x_role_n | kind: tsv | order: 4 | out: x_role_n.tsv | note: contacts now at each stage by job role (count and average days). The API allows two group-by dimensions only, so there is no stage by source by role query. x_src_*: by source; x_nir_*: non-import by job role (adds AND (source_category IS NULL OR source_category != 'Import')); *_nd: the deliverable count. Run all six in the same minute as c_stage_totals and c_stage_deliverable and check every breakdown sums to those totals
SELECT lifecyclestage, job_role_standardised, COUNT(*), AVG(hs_v2_time_in_current_stage) FROM CONTACT WHERE lifecyclestage = 'lead' OR lifecyclestage = '2207373534' OR lifecyclestage = 'marketingqualifiedlead' OR lifecyclestage = 'salesqualifiedlead' OR lifecyclestage = 'opportunity' GROUP BY lifecyclestage, job_role_standardised
-- name: x_role_nd | kind: tsv | order: 4 | out: x_role_nd.tsv
SELECT lifecyclestage, job_role_standardised, COUNT(*) FROM CONTACT WHERE (lifecyclestage = 'lead' OR lifecyclestage = '2207373534' OR lifecyclestage = 'marketingqualifiedlead' OR lifecyclestage = 'salesqualifiedlead' OR lifecyclestage = 'opportunity') AND email IS NOT NULL AND (hs_email_optout IS NULL OR hs_email_optout = 'false') AND (hs_email_bounce IS NULL OR hs_email_bounce = 0) GROUP BY lifecyclestage, job_role_standardised
-- name: x_src_n | kind: tsv | order: 4 | out: x_src_n.tsv
SELECT lifecyclestage, source_category, COUNT(*), AVG(hs_v2_time_in_current_stage) FROM CONTACT WHERE lifecyclestage = 'lead' OR lifecyclestage = '2207373534' OR lifecyclestage = 'marketingqualifiedlead' OR lifecyclestage = 'salesqualifiedlead' OR lifecyclestage = 'opportunity' GROUP BY lifecyclestage, source_category
-- name: x_src_nd | kind: tsv | order: 4 | out: x_src_nd.tsv
SELECT lifecyclestage, source_category, COUNT(*) FROM CONTACT WHERE (lifecyclestage = 'lead' OR lifecyclestage = '2207373534' OR lifecyclestage = 'marketingqualifiedlead' OR lifecyclestage = 'salesqualifiedlead' OR lifecyclestage = 'opportunity') AND email IS NOT NULL AND (hs_email_optout IS NULL OR hs_email_optout = 'false') AND (hs_email_bounce IS NULL OR hs_email_bounce = 0) GROUP BY lifecyclestage, source_category
-- name: x_nir_n | kind: tsv | order: 4 | out: x_nir_n.tsv
SELECT lifecyclestage, job_role_standardised, COUNT(*), AVG(hs_v2_time_in_current_stage) FROM CONTACT WHERE (lifecyclestage = 'lead' OR lifecyclestage = '2207373534' OR lifecyclestage = 'marketingqualifiedlead' OR lifecyclestage = 'salesqualifiedlead' OR lifecyclestage = 'opportunity') AND (source_category IS NULL OR source_category != 'Import') GROUP BY lifecyclestage, job_role_standardised
-- name: x_nir_nd | kind: tsv | order: 4 | out: x_nir_nd.tsv
SELECT lifecyclestage, job_role_standardised, COUNT(*) FROM CONTACT WHERE (lifecyclestage = 'lead' OR lifecyclestage = '2207373534' OR lifecyclestage = 'marketingqualifiedlead' OR lifecyclestage = 'salesqualifiedlead' OR lifecyclestage = 'opportunity') AND (source_category IS NULL OR source_category != 'Import') AND email IS NOT NULL AND (hs_email_optout IS NULL OR hs_email_optout = 'false') AND (hs_email_bounce IS NULL OR hs_email_bounce = 0) GROUP BY lifecyclestage, job_role_standardised

-- name: dq_cdate | kind: rows | order: 11 | out: dq_cdate.json | note: the contact-level latest disqualified lead date (what the Breeze workflow reads) for the SQL contacts with no deal; a contact on the drop-off table with no date here is invisible to the workflow
SELECT hs_object_id, hs_latest_disqualified_lead_date FROM CONTACT WHERE hs_v2_date_entered_salesqualifiedlead IS NOT NULL AND num_associated_deals IS NULL AND hs_latest_disqualified_lead_date IS NOT NULL ORDER BY hs_object_id ASC LIMIT 200

-- name: lead_attr | kind: rows | order: 12 | out: lead_attr.json | note: leads with a Marketing Lead Source recorded (manually created, marketing-sourced leads); stored on the MQL lead row as as, ad and fz (fz when the source says freemium conversion)
SELECT hs_object_id, hs_lead_name, hs_createdate, marketing_lead_source, marketing_lead_source_detail_1, marketing_lead_source_other, marketing_lead_source_detail_1_other FROM LEAD WHERE hs_pipeline = 'lead-pipeline-id' AND marketing_lead_source IS NOT NULL ORDER BY hs_createdate ASC LIMIT 300

-- name: ctl_pum_by_stage | kind: tsv | order: 10 | out: ctl_pum_by_stage.tsv | note: independent control for PuM by product; unfiltered, the rule (leave out Opportunity and Past Customer) is applied in sync.py, so it must agree with s_pum_models
SELECT current_subscription, lifecyclestage, COUNT(*), SUM(patient_list_size) FROM COMPANY WHERE current_subscription IS NOT NULL GROUP BY current_subscription, lifecyclestage
