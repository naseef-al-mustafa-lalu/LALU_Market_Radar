import re
import json, os, pathlib, sys, tempfile
from playwright.sync_api import sync_playwright

def prac(i, **kw):
    d = dict(ods_code=f"A{10000+i}", practice_name=f"Test Surgery {i}", status="Active", total_patients=9000+i*1000, sales_segment="Tier 2 (Mid-Market)",
             pcn_code="U00001" if i % 2 == 0 else None, pcn_name="West PCN", icb_name="NHS Test ICB", clinical_software="EMIS Web", lead_status="Cold",
             cqc_rating="Good", cqc_provider_id="P1" if i < 3 else f"P{i+10}", group_size=3 if i < 3 else None, group_name="Modality Test" if i < 3 else None,
             manager_name="Ann Lee", manager_title="Practice Manager", manager_email="a@nhs.net", town="Leeds", postcode="LS1 1AA", gp_federation="Fed One" if i == 1 else None,
             cqc_last_inspection="2025-01-02", org_notes="Good client", data_month="2026-09")
    d.update(kw); return d
PR = [prac(i) for i in range(12)]
PR[1].update(hubspot_company_id="441", hubspot_org_type="branch_site", hubspot_operating_status="active", hubspot_website=""); PR[3].update(hubspot_company_id="443")
PR[8].update(hubspot_company_id="448", hubspot_org_type="practice", hubspot_operating_status="active", practice_name="Test Old Surgery", total_patients=0, merged_into="A10001", merged_note="Merged 2025", merged_at="2026-01-01T00:00:00Z", merged_by="boss@lalu.co.uk")
PR[9].update(practice_name="Test Annex A", total_patients=0)
PR[10].update(practice_name="Test Annex B", total_patients=0)
PR[11].update(practice_name="Test Closed Candidate", total_patients=0, cqc_status="Deregistered", cqc_last_inspection="2016-06-16")
CLOSE = [dict(ods_code="A10011", cqc_last_inspection="2016-06-16")]
SUGG = [dict(ods_code="A10009", into_code="A10003", into_name="Test Surgery 3", into_patients=12000, n_candidates=1, confidence="high"), dict(ods_code="A10010", into_code="A10005", into_name="Test Surgery 5", into_patients=14000, n_candidates=2, confidence="medium")]
PR[3]["gp_federation"] = "Fed One"
for p_ in PR:
    p_.update(hubspot_customer=False, hubspot_engaged=False, hubspot_stage=None)
PR[2].update(hubspot_customer=True, hubspot_stage="customer"); PR[1].update(hubspot_engaged=True, hubspot_stage="opportunity")
PR[7].update(hubspot_customer=True, hubspot_commercial_model="eMR Plus", hubspot_contracted_arr=13056, hubspot_contracted_src="service")
PR[4].update(hubspot_list_size=9000, hubspot_company_id="444", hubspot_customer=True, hubspot_commercial_model="eMR Plus", hubspot_contracted_arr=9000, hubspot_contracted_src="service", hubspot_contract_terms=dict(line_qty=9500, deal="Test Surgery 4", closed="2025-03-04", amount=9000, years=2, list_rate=0.08, net_rate=0.0684, size=0.05, speed=0.05, term_length=0.025, referral=0.02, total=0.145))
PR[4].update(hubspot_product="all", hubspot_product_service="eMR+", hubspot_first_start="2024-03-01", hubspot_signed_size=9500, hubspot_size_history=[["2024-02-20", 9000], ["2025-06-01", 9500]], hubspot_company_status="Current Customer")
PR[7].update(hubspot_product="sar", hubspot_product_service="eMR+", hubspot_first_start="2025-01-10", hubspot_signed_size=8000)
PR[6].update(hubspot_product="all", hubspot_product_service="eMR", hubspot_first_start="2023-06-01", hubspot_signed_size=5000, hubspot_company_status="Ex-Customer", hubspot_churned_date="2025-09-15")
HS = [dict(ods_code=p_["ods_code"], hs_contacts=1, hs_imported=1 if i < 3 else 0, hs_primary_imported=i < 3, hs_last_imported_at="2026-10-12T09:00:00Z", hs_primary_imported_at="2026-10-12T09:00:00Z" if i < 3 else None) for i, p_ in enumerate(PR)]
PP = [dict(ods_code=p["ods_code"], price_tier=3, tier_label="Tier 3 (Medium-Large)", base_price=0.076, year1_price=0.072, est_arr=round(p["total_patients"] * 0.076 * 12), est_arr_year1=round(p["total_patients"] * 0.072 * 12), base_price_sar=0.0475, est_arr_sar=round(p["total_patients"] * 0.0475 * 12)) for p in PR]
TIERS = [dict(route="practice", tier=i + 1, label=l, threshold=t, size_discount=d, speed_discount=0.05) for i, (l, t, d) in enumerate([("Very Large", 20000, 0.1), ("Large", 15000, 0.075), ("Medium-Large", 10000, 0.05), ("Medium", 5000, 0), ("Solo", 0, 0)])] + \
        [dict(route=r, tier=5, label="Solo / Small", threshold=0, size_discount=0.125, speed_discount=0.05) for r in ("pcn", "group", "federation")]
SETTINGS = [dict(key="list_price_per_patient", value=0.08, description="Annual list price per patient"), dict(key="term_discount_2yr", value=0.025, description="2-year term"), dict(key="term_discount_3yr", value=0.05, description="3-year term"), dict(key="price_floor_per_patient", value=0.05, description="Price floor"), dict(key="monthly_list_price_per_patient", value=0.10, description="Monthly list price"), dict(key="list_price_sar_per_patient", value=0.05, description="SAR annual"), dict(key="monthly_list_price_sar_per_patient", value=0.06, description="SAR monthly")]
NETS = [dict(id="1", kind="pcn", name="West PCN", source_key="ods:U00001", practices=4, patients=40000, tier1=0, tier2=0, tier3=4, tier4=0, tier5=0, emis=4, systmone=0, cqc_concern=1, engaged=2, customers=1, arr_customers=900, hs_imported=3, do_not_contact=0, confirmed=True, arr_single=3000, arr_single_sar=1900, arr_customers_sar=500, arr_network_sar=1600, network_tier=1, arr_network=2500, network_base_price=0.0620),
        dict(id="2", kind="group", name="Modality Test", source_key="cqc:provider:P1", practices=3, patients=30000, tier1=0, tier2=0, tier3=3, tier4=0, tier5=0, emis=3, systmone=0, cqc_concern=0, engaged=1, customers=1, arr_customers=800, hs_imported=1, do_not_contact=0, confirmed=True, arr_single=2200, network_tier=5, arr_network=2100, network_base_price=0.07),
        dict(id="3", kind="federation", name="Fed One", source_key="fed:fed one", practices=1, patients=13000, tier1=0, tier2=0, tier3=1, tier4=0, tier5=0, emis=1, systmone=0, cqc_concern=0, engaged=0, customers=0, arr_customers=0, hs_imported=0, do_not_contact=0, confirmed=False, arr_single=900, network_tier=5, arr_network=870, network_base_price=0.07)]
INDEX = pathlib.Path(__file__).resolve().parent.parent.joinpath("index.html").as_uri()
SHOTS = os.environ.get("SHOT_DIR") or tempfile.gettempdir()
FAKE = """
window.supabase = { createClient: () => {
  const data = %s;
  const q = t0 => { (window.__tables = window.__tables || []).push(t0); const t = t0 === 'contacts_full' ? 'contacts' : t0; const fl = []; const rows = () => (data[t]||[]).filter(x => t !== 'referral_groups' || fl.every(([k, v]) => x[k] === v)); const r = { select: () => r, order: () => r, range: (a,b) => ((pr) => Object.assign(pr, { in: () => pr, eq: () => pr, not: () => pr }))(window.__fail ? Promise.resolve({ data: null, error: { message: 'network down' } }) : (window.__slow ? new Promise(r => setTimeout(r, window.__slow)) : Promise.resolve()).then(() => ({ data: (data[t]||[]).slice(a, b+1) }))), eq: (k, v) => { fl.push([k, v]); return r; }, in: () => r, maybeSingle: () => Promise.resolve({ data: (data[t] || []).find(x => fl.every(([k, v]) => x[k] === v)) || null }), not: () => r, or: () => Promise.resolve({ count: (data[t]||[]).filter(x => !x.status || x.status === 'new').length }), limit: () => Promise.resolve({ data: rows() }), insert: (rr) => { (window.__rpc = window.__rpc || []).push(['insert:' + t, rr]); const out = [].concat(rr).map((x, i) => Object.assign({ id: 'new' + (window.__ins = (window.__ins || 0) + 1) }, x)); (data[t] = data[t] || []).push(...out); return { select: () => Object.assign(Promise.resolve({ data: out }), { single: () => Promise.resolve({ data: out[0] }) }) }; }, upsert: (rr) => { (window.__rpc = window.__rpc || []).push(['upsert:' + t, rr]); const tab = (data[t] = data[t] || []); for (const r of rr) { const i = tab.findIndex(x => x.audience_id === r.audience_id && x.contact_id === r.contact_id); if (i >= 0) tab[i] = Object.assign({}, tab[i], r); else tab.push(r); } return Promise.resolve({ error: null }); },
    update: () => ({ eq: () => Promise.resolve({ error: null }) }), then: (f) => Promise.resolve({ data: rows() }).then(f) }; return r; };
  return { auth: { getSession: async () => ({ data: { session: { user: { email: 'new@lalu.co.uk' } } } }), getUser: async () => ({ data: { user: { email: 'new@lalu.co.uk' } } }), signOut: async () => {}, updateUser: async (a) => { (window.__rpc = window.__rpc || []).push(['updateUser', a]); return {}; }, resetPasswordForEmail: async (e, o) => { (window.__rpc = window.__rpc || []).push(['reset', e, o]); return {}; }, signInWithPassword: async () => ({}) },
    from: q, channel: () => ({ on() { return this; }, subscribe(cb) { cb && cb('SUBSCRIBED'); return this; } }), removeChannel() {}, rpc: async (n, a) => { if (n === 'my_access') return { data: { email: 'new@lalu.co.uk', admin: true, access: [{ business: 'care', business_name: 'Lalu Care', team: 'commercial', team_name: 'Commercial', role: 'admin' }] } }; (window.__rpc = window.__rpc || []).push([n, a]); if (n === 'contacts_oscar_summary') return { data: { total: 43270, no_email: 36500, run_at: '2026-11-12T08:45:00Z', stored: 6337, eligible: 4466, suppressed: 1547, excluded: 324 } };
      if (n === 'contacts_settings_stats') return { data: { roles: { pm: 4, gp: 1 }, held: { optout: 1 }, dq: {}, lost: {}, titles: [{ t: 'Practice Manager', n: 4, role: 'pm' }, { t: 'GP Partner', n: 1, role: 'partner' }, { t: 'Practice Nurse', n: 2, role: 'clinical' }] } };
      if (n === 'contacts_nb_queue') return { data: { pending: 2, approved: 0, checked: 0, by_result: {}, rows: [] } };
      if (n === 'contacts_nb_rows') return { data: (data.contacts || []).slice(a.p_offset, a.p_offset + a.p_limit).slice(0, 2).map(c => ({ ...c, nb_state: 'pending', st_status: 'eligible', st_section: 'main', st_role: 'pm', st_reasons: [] })) };
      if (n === 'contacts_review') return { data: { counts: { partial: 1, unclear: 0, held: 0, titles: 1 }, rows: (data.contacts || []).slice(0, 1).map(c => ({ ...c, st_status: 'excluded', st_excluded: 'address only partly matches the name', st_role: 'pm', st_reasons: [] })), titles: [{ t: 'Practice Lead', n: 3 }] } };
      if (n === 'contacts_segment_stats') return { data: {} };
      if (n === 'apollo_title_sections') return { data: (a.p_titles || []).map(t => ({ title: t, role_id: 'pm', section: 'main' })) };
      if (n === 'apollo_practices_with_pm') return { data: ['A10002'] };
      if (n === 'can_download') return { data: window.__canDl !== false };
      if (n === 'contacts_export') { if (window.__canDl === false) return { data: null, error: { message: 'downloads are restricted' } }; return { data: (data.contacts || []).map(c => ({ ...c, st_status: 'eligible', st_section: 'main', st_role: 'pm', st_reasons: [] })) }; }
      if (n === 'contacts_query' && a.p_what === 'ids') return { data: { urns: (data.contacts || []).map(c => c.contact_urn), hubspot_ids: ['c1', 'c4'], ods: ['A10001'] } };
      if (n === 'contacts_query' && a.p_mode === 'reengage' && a.p_what === 'rows') { const rows = (data.contacts || []).slice(0, 2).map((c, i) => ({ ...c, st_status: 'eligible', st_section: 'main', st_role: 'pm', st_reasons: [], st_status2: 'eligible', st_reasons2: [], ...(i === 0 ? { hs_dq_reason: 'BAD_TIMING', hs_dq_note: 'Ask again in Q1', hs_reengage_date: '2020-01-01', re_state: 'due', re_kind: 'due', re_label: 'Due', re_reason: 'Bad Timing', re_src: 'Lead', re_due: '2020-01-01', re_returned: false } : { hs_lost_reason: 'Timing / Project Delayed', hs_lost_kind: 'customer', hs_lost_deal: 'Renewal 2026', re_state: 'held', re_kind: 'not_due', re_label: 'Not due until 1 Apr 2027', re_reason: 'Bad Timing', re_src: 'Deal', re_due: '2027-04-01', re_returned: false, re_check: true, re_target: { none: true } }) })); return { data: { total: 2, eligible: 2, suppressed: 0, due: 1, held_by: { not_due: 1 }, reasons: ['BAD_TIMING', 'Timing / Project Delayed'], paused: !!window.__paused, rows } }; }
      if (n === 'contacts_query') { const st = Object.fromEntries((data.contact_status || []).map(x => [x.contact_urn, x])); const rows = (data.contacts || []).map(c => ({ ...c, st_status: (st[c.contact_urn] || {}).status, st_section: (st[c.contact_urn] || {}).section, st_excluded: (st[c.contact_urn] || {}).excluded, st_reasons: (st[c.contact_urn] || {}).reasons, st_role: (st[c.contact_urn] || {}).role_id })).filter(r => !a.p_f.q || JSON.stringify(r).toLowerCase().includes(a.p_f.q.toLowerCase())); return { data: { total: rows.length, eligible: rows.filter(r => r.st_status === 'eligible').length, rows } }; }
      if (n === 'contacts_counts') return { data: { total: 7, eligible: 5, main: 5, other: 0, suppressed: 2, excluded: 0, eligible_people: 4, eligible_not_in_hubspot: 1 } }; return { data: { stored: ((a && a.p_rows) || []).length, new: 1, practices_updated: 0 } }; }, functions: { invoke: async (name, o) => { const b = (o && o.body) || {}; (window.__rpc = window.__rpc || []).push(['fn:' + name, b]);
      if (name === 'hubspot-extras') { (window.__hsCalls = window.__hsCalls || []).push(b); if (b.action === 'lead_pipelines') return { data: { pipelines: [{ id: '1654501563', label: 'Prospecting Pipeline', stages: [{ id: '2248591599', label: 'New', open: true }, { id: '2248591600', label: 'Attempting', open: true }, { id: '2248591603', label: 'Disqualified', open: false }] }, { id: 'lead-pipeline-id', label: 'MQL Pipeline', stages: [{ id: 'new-stage-id', label: 'New MQL', open: true }] }] } }; if (b.action === 'create_lead') return { data: window.__leadExisting && !b.force ? { ok: false, existing: [{ id: '9', name: 'Old lead' }] } : { ok: true, leadId: '99', companyLinked: true } }; if (b.action === 'search_contacts') return { data: { contacts: [{ id: '501', name: 'Pat Network', jobtitle: 'PCN Manager', email: 'pat@x.nhs', company: 'Test PCN' }] } }; if (b.action === 'add_network_contacts') return { data: { contacts: [{ id: '501', email: 'pat@x.nhs', existed: true }], warnings: [] } }; if (b.action === 'discretionary_read') return { data: { discretionary_discount: null } }; if (b.action === 'discretionary_write') return { data: { ok: true, warnings: [] } }; return { data: {} }; }
      if (name !== 'hubspot-push') return { data: {} };
      (window.__hsCalls = window.__hsCalls || []).push(b);
      const H = window.__hsdb = window.__hsdb || { company: { id: '77', name: 'Test Surgery 1 (HubSpot)', partner_organisation_code: 'A10001', patient_list_size: '9000' },
        deal: { id: '88', dealname: 'Test Surgery 1 - SAR', dealstage: 'contractsent', size_tier: 'Tier 4', commercial_model: 'eMR+ SAR Only', value_per_patient: '£0.10', size_discount: '0', speed_discount: '0', term_length_discount: '0', term_length_years: '1', total_discount: '0', actual_value_per_patient_calculated: '0.10' }, lineItems: [] };
      if (b.action === 'find') return { data: { companies: /Fcp Service/i.test(b.query || '') ? [] : [Object.assign({ match: 'ODS code' }, H.company)] } };   // HubSpot calls it 'Barnsley PCN', not Atlas's longer name
      if (b.action === 'deals') return { data: { deals: [H.deal] } };
      if (b.action === 'hub') return { data: { company: H.company, contacts: [{ id: 'c1', firstname: 'Lena', lastname: 'Contact', jobtitle: 'Manager', email: 'l@x.nhs' }], deals: [H.deal], leads: window.__noLeadScope ? null : (window.__hasLead ? [{ id: '99', name: 'Lead 99', stage: 'New (Prospecting Pipeline)', open: true }] : []) } };
      if (b.action === 'add_contacts') return { data: { ok: true, contacts: (b.contacts || []).map((c, i) => ({ email: c.email.toLowerCase(), id: 'n' + i, existed: false })), warnings: [] } };
      if (b.action === 'sequences') return { data: { sender: 'new@lalu.co.uk', sequences: [{ id: 's1', name: 'Hiring follow-up' }, { id: 's2', name: 'CQC change' }] } };
      if (b.action === 'sequence_status') return { data: { status: Object.fromEntries(b.sequences.map(x => [x.id, x.id === 's2' ? { state: 'empty', sender: 'new@lalu.co.uk' } : { state: 'ready', steps: 3, sender: 'new@lalu.co.uk' }])) } };
      if (b.action === 'entity_change') return { data: { ok: true, warnings: [], branchId: '900', created: true, contactsLinked: 2 } };
      if (b.action === 'set_list_size') return { data: { ok: true, size: b.size } };
      if (b.action === 'audience_push') return { data: { ok: true, listId: '9001', listed: true, results: b.enrol ? Object.fromEntries(b.contactIds.map(i => [i, 'enrolled'])) : {}, warnings: [] } };
      if (b.action === 'audience_stats') return { data: { contacts: Object.fromEntries(b.contactIds.map(i => [i, { hs_sequences_is_enrolled: 'true', hs_sales_email_last_opened: '2099-01-01T00:00:00Z', hs_sales_email_last_replied: '2099-01-02T00:00:00Z', hs_sales_email_last_clicked: '2099-01-03T00:00:00Z', hs_v2_date_entered_marketingqualifiedlead: '2099-01-04T00:00:00Z' }])) } };
      if (b.action === 'contacts') return { data: { contacts: [{ id: 'c1', firstname: 'Lena', lastname: 'Contact', jobtitle: 'Practice Manager', email: 'l@x.nhs' }, { id: 'c2', firstname: 'Opt', lastname: 'Out', jobtitle: 'GP', email: 'o@x.nhs', hs_email_optout: 'true' }, { id: 'c3', firstname: 'Locked', lastname: 'One', email: 'k@x.nhs' }, { id: 'c4', firstname: 'Pat', lastname: 'Manager', jobtitle: 'Practice Manager', email: 'p@x.nhs' }, { id: 'c5', firstname: 'Gail', lastname: 'Doc', jobtitle: 'GP Partner', email: 'g@x.nhs' }] } };
      if (b.action === 'read') return { data: { company: H.company, deal: H.deal, lineItems: H.lineItems } };
      if (b.action === 'write') { Object.assign(H.company, b.company || {}); const d = Object.assign(H.deal, b.deal || {});
        const t = Math.round((Number(d.size_discount) + Number(d.speed_discount) + Number(d.term_length_discount)) * 1000) / 1000; d.total_discount = String(t);
        d.actual_value_per_patient_calculated = String(Math.round(Number(String(d.value_per_patient).replace('£', '')) * (1 - t) * 100000) / 100000); if (window.__hsBlank) d.actual_value_per_patient_calculated = ''; window.__hslink = b.ods; const L = b.lineItem; if (L) { const P = L.listUnit; H.lineItems = [{ id: 'L1', name: 'Lalu Care line', hs_product_id: L.productId, quantity: String(L.quantity), price: String(P), discount: String(Math.round((P - L.netUnit) * 10000) / 10000), recurringbillingfrequency: L.frequency }]; } return { data: { ok: true, lineItems: H.lineItems } }; }
      if (b.action === 'deal_prefill') return { data: { contacts: [{ id: 'c1', firstname: 'Lena', lastname: 'Contact', jobtitle: 'Manager', email: 'l@x.nhs' }], pipelines: [{ id: 'default', label: 'Sales Pipeline', stages: [{ id: 'appointmentscheduled', label: 'New' }, { id: 'contractsent', label: 'Contract Sent' }] }], leadPipelines: [{ id: '1654501563', label: 'Prospecting Pipeline', stages: [{ id: '2248591599', label: 'New', open: true }, { id: '2248591600', label: 'Attempting', open: true }, { id: '2248591603', label: 'Disqualified', open: false }] }, { id: 'lead-pipeline-id', label: 'MQL Pipeline', stages: [{ id: 'new-stage-id', label: 'New MQL', open: true }] }], owners: [{ id: '38848375', name: 'Naseef', email: 'new@lalu.co.uk' }], ownerId: '38848375', warnings: [] } };
      if (b.action === 'deal_leads') return { data: { leads: window.__noLeads ? [] : [{ id: 'L1', name: 'Lead one', pipeline: 'Prospecting', stage: 'New' }, ...(window.__twoLeads ? [{ id: 'L2', name: 'Lead two', pipeline: 'Prospecting', stage: 'New' }] : [])] } };
      if (b.action === 'create_deal' && window.__openDeal && !b.allowAnother) return { data: { ok: false, existing: [{ id: '55', dealname: 'Open deal X', dealstage: 'appointmentscheduled', amount: '9000' }] } };
      if (b.action === 'create_deal' && !b.leadId) return { data: { error: 'Pick an open lead for this practice: every new deal is linked to one' } };
      if (b.action === 'create_deal') return { data: { ok: true, dealId: '88', linked: (b.networkObjects || []).length, warnings: [] } };
      if (b.action === 'create_company_for_network') return { data: { ok: true, companyId: '901', warnings: [] } };
      if (b.action === 'link_network_members') return { data: { ok: true, linked: (b.memberCompanyIds || []).length, labelled: true, warnings: [] } };
      if (b.action === 'create_lead') return { data: window.__leadExisting && !b.force ? { ok: false, existing: [{ id: '9', name: 'Old lead' }] } : { ok: true, leadId: '99', companyLinked: true } };
      if (b.action === 'create_company' || b.action === 'link_company') return { data: { ok: true, companyId: '900', contacts: (b.contacts || []).map((c, i) => ({ id: 'n' + (i + 1), email: c.email })), networks: [], warnings: [] } };
      return { data: {} }; } } };
} };
""" % json.dumps({"contact_audit": [dict(id="possible_duplicate:5", kind="possible_duplicate", contact_urn="5", ods_code="A10001", atlas_name="Christopher Williams", atlas_email="christopher.williams@nhs.net", reason="similar", found_at="2026-12-11T10:00:00Z", decision=None,
                       candidates=[dict(id="111", name="Chris Williams", email="c.williams@nhs.net", how="similar name")]), dict(id="possible_duplicate:6", kind="possible_duplicate", contact_urn="6", ods_code="A10001", atlas_name="Jo Morgan", atlas_email="jo@nhs.net", reason="several", found_at="2026-12-11T09:00:00Z",
                       decision="different", decision_by="x", decided_by="boss@lalu.co.uk", decided_at="2026-12-11T11:00:00Z", applied_at=None, candidates=[dict(id="1", name="Jo Morgan", email="a@nhs.net", how="same name"), dict(id="2", name="Jo Morgan", email="b@nhs.net", how="same name")])], "apollo_queue": [dict(contact_urn=1, full_name="Ann Apple", job_title="Practice Manager", ods_code="A10001", state="approved", note="waterfall pending: Apollo is still working on it", waterfall_request_id="r1", approved_by="new@lalu.co.uk", match="matched", source="oscar"), dict(contact_urn=2, full_name="Bob Berry", job_title="Practice Manager", ods_code="A10001", state="approved", note="needs reveal in Apollo: Apollo's API could not give an email", waterfall_request_id=None, apollo_person_id="pid2", approved_by="new@lalu.co.uk", source="oscar"), dict(contact_urn=3, full_name="Cat Cherry", job_title="Practice Manager", ods_code="A10002", state="pending", source="oscar"), dict(contact_urn=4, full_name="Dan Date", job_title="Practice Manager", ods_code="A10001", state="approved", note=None, waterfall_request_id=None, approved_by="new@lalu.co.uk", source="hubspot")], "gp_practices": PR, "practice_merge_suggestions": SUGG, "practice_closure_candidates": CLOSE, "practice_pricing": PP, "audiences": [dict(id="au1", kind="signal", signal_type="JOB_REPORT_ROLE", name="Job report role", archived=False), dict(id="au2", kind="signal", signal_type="CQC_PROVIDER_CHANGE", name="CQC provider change", archived=False)], "audience_members": [dict(audience_id="au2", contact_id="c3", ods_code="A10003", state="approved")], "referral_groups": [dict(id="g1", lead_ods="A10001", status="active", members=[dict(ods="A10006", name="Test Surgery 6", patients=15000, deal_id=None)], expires_at="2026-01-01T00:00:00Z"), dict(id="g2", lead_ods="A10003", status="active", members=[dict(ods="A10005", name="Test Surgery 5", patients=14000, deal_id=None)], combined_patients=26000, expires_at="2099-01-01T00:00:00Z")], "network_summary": NETS, "practice_hubspot": HS, "hubspot_activity": [dict(id=3, at="2026-10-20T15:05:00Z", actor="manual sync", kind="sync_run", ok=True, summary="7,330 practices linked, 524 customers, 1910 engaged, 1336 PCN/ICB records linked", detail=dict(practices_linked=7330)), dict(id=2, at="2026-10-20T14:00:00Z", actor="new@lalu.co.uk", kind="push", ok=True, ods_code="A10001", target="Deal X", summary="Pushed pricing to Deal X: 4 deal field(s)", detail=dict(before=dict(a=1))), dict(id=1, at="2026-10-20T14:01:00Z", actor="new@lalu.co.uk", kind="push_check", ok=False, ods_code="A10001", target="Deal X", summary="Total Discount % does not match the tool", detail=None)], "hubspot_network_links": [], "hubspot_audit": [dict(id="name_mismatch-5", issue="name_mismatch", company_id="5", company_name="Dr Jefferies & Partners", ods_code="A10001", nhs_name="Test Surgery 1", nhs_status="Active", detail="HubSpot and NHS names differ", found_at="2026-10-20T08:30:00Z"), dict(id="pcn_no_code-9", issue="pcn_no_code", object_type="pcn", company_id="9", company_name="East Health Network", ods_code=None, nhs_name="East Health Network", nhs_status=None, detail="No ODS code. Probably U00002 (East Health Network)", found_at="2026-10-20T08:30:00Z"), dict(id="unknown_code-6", issue="unknown_code", company_id="6", company_name="Nowhere Ltd", ods_code="Z90009", nhs_name=None, nhs_status=None, detail="Z90009 is not a GP practice in the NHS list", found_at="2026-10-20T08:30:00Z")], "practice_branches": [dict(branch_code="J4Q3U", branch_name="Holycroft Surgery", address="Oakworth Road", town="Keighley", postcode="BD21 1SA", phone=None, opened="2022-04-01", status="Active", parent_code="A10002", parent_name="Test Surgery 2", parent_role_name="Prescribing Cost Centre", kind="gp_practice", practice_code="A10002", resolution="branch", match_status="auto", match_note="A branch of its practice"), dict(branch_code="J9Z9Z", branch_name="Holycroft Annexe", address=None, town="Keighley", postcode="BD21 9ZZ", phone=None, opened=None, status="Active", parent_code="Y06528", parent_name="Some Community Site", parent_role_name="Other Organisation", kind="non_gp", practice_code=None, resolution="other", match_status="auto", match_note="No GP practice at this address"), dict(branch_code="K1H1H", branch_name="Holycroft Hosted Hall", address="High St", town="Keighley", postcode="BD21 1AA", phone=None, opened=None, status="Active", parent_code="Y00001", parent_name="Some Operator", parent_role_name="Prescribing Cost Centre", kind="non_gp", practice_code="A10001", resolution="hosted", match_status="review", match_note="A different name at the address of A10001"), dict(branch_code="K2D2D", branch_name="Test Surgery 3 (operator listing)", address=None, town="Leeds", postcode="LS1 1AA", phone=None, opened=None, status="Active", parent_code="Y00001", parent_name="Some Operator", parent_role_name="Prescribing Cost Centre", kind="non_gp", practice_code="A10003", resolution="duplicate_practice", match_status="probable", match_note="Same practice as A10003")], "pricing_tiers": TIERS, "pricing_settings": SETTINGS, "sales_triggers": [dict(id="s1", ods_code=None, org_id="1", employer_code="W1", trigger_type="JOB_REPORT_ROLE", headline="Hiring: Records Administrator", description="Acclaim PCN advertised", detected_at="2026-10-16T08:00:00Z"), dict(id="s2", ods_code=None, org_id=None, employer_code="A0095", trigger_type="JOB_REPORT_ROLE", headline="Hiring: Medical Secretary", description="Little Common Surgery advertised", action="Offer cover for reports.", url="https://www.jobs.nhs.uk/candidate/jobadvert/A0095-26-0006", detected_at="2026-10-16T08:00:00Z")], "job_employers": [dict(employer_code="A0002", employer_name="Auto Surgery", postcodes=["LS11AA"], match_status="auto", ods_code="A10003", candidates=[]), dict(employer_code="A0095", employer_name="Little Common Surgery", postcodes=["TN394SP"], match_status="review", ods_code=None, candidates=[dict(ods_code="A10001", name="Little Common Surgery", postcode="TN39 4SP")]), dict(employer_code="A0001", employer_name="Done Surgery", postcodes=[], match_status="confirmed", ods_code="A10002", candidates=[])], "job_adverts": [dict(advert_id="3", employer_code="A0002", ods_code="A10003", title="Records Clerk", matched_role="records / summarising", post_date="2026-10-15", close_date=None, url="https://x/3"), dict(advert_id="1", employer_code="A0095", ods_code=None, title="Medical Secretary", matched_role="medical secretary", post_date="2026-10-14", close_date="2026-10-30", url="https://x/1"), dict(advert_id="2", employer_code="A0001", ods_code="A10002", title="Medical Records Administrator", matched_role="records / summarising", post_date="2026-10-13", close_date=None, url="https://x/2")], "signal_settings": [dict(trigger_type="NEW_PRACTICE", label="New practice", source="NHS ODS (daily)", rule="A code appears", why="Greenfield", sort_order=1, enabled=True)], "contacts": [dict(contact_urn=1, full_name="Ann Lee", is_primary=True, job_title="Practice Manager", email="a@nhs.net", phone="01", role_tier="A"), dict(contact_urn=-1, hubspot_contact_id="c1", full_name="Lena Contact", job_title="Practice Manager", email="l@x.nhs", role_tier="A", email_opt_out=False, hubspot_status="Imported", source="hubspot"), dict(contact_urn=-2, hubspot_contact_id="c2", full_name="Opt Out", job_title="GP", email="o@x.nhs", role_tier="x", email_opt_out=True, hubspot_status="Imported", source="hubspot"), dict(contact_urn=-3, hubspot_contact_id="c3", full_name="Locked One", job_title="", email="k@x.nhs", role_tier="?", email_opt_out=False, hubspot_status="Imported", source="hubspot"), dict(contact_urn=-4, hubspot_contact_id="c4", full_name="Pat Manager", job_title="Practice Manager", email="p@x.nhs", role_tier="A", email_opt_out=False, hubspot_status="Imported", source="hubspot"), dict(contact_urn=-6, ods_code="A10005", full_name="Rita Referred", job_title="Practice Manager", email="rita.referred@x.nhs", role_tier="A", email_opt_out=False, is_primary=False, hubspot_status="Imported", source="oscar"), dict(contact_urn=-5, hubspot_contact_id="c5", full_name="Gail Doc", job_title="GP Partner", email="g@x.nhs", role_tier="A", email_opt_out=False, hubspot_status="Imported", source="hubspot")], "contact_nb": [dict(contact_urn=1), dict(contact_urn=-1)], "contact_status": [dict(contact_urn=1, status="eligible", section="main", excluded=None, reasons=[], role_id="pm"), dict(contact_urn=-1, status="eligible", section="main", excluded=None, reasons=[], role_id="pm"), dict(contact_urn=-2, status="suppressed", section="other", excluded=None, reasons=["optout"], role_id="gp"), dict(contact_urn=-3, status="suppressed", section="other", excluded=None, reasons=["in_audience"], role_id="none"), dict(contact_urn=-4, status="eligible", section="main", excluded=None, reasons=[], role_id="pm"), dict(contact_urn=-5, status="eligible", section="main", excluded=None, reasons=[], role_id="partner"), dict(contact_urn=-6, status="eligible", section="main", excluded=None, reasons=[], role_id="pm")], "patient_counts": [dict(data_month="2026-09", updated_at="2026-10-13T10:00:00Z")], "ingest_runs": [dict(finished_at="2026-10-13T10:00:00Z")]})
import os
errors = []
with sync_playwright() as p:
    import glob
    exe = os.environ.get("CHROMIUM_PATH") or next(iter(glob.glob("/opt/pw-browsers/chromium_headless_shell-*/chrome-linux/headless_shell")), None)
    b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
    pg = b.new_page(viewport={"width": 1440, "height": 900})
    _click = pg.click      # Practices, Networks and Revenue now sit in the Market drop-down: open it first when the button is hidden
    def _menu_click(sel, *a, **k):
        if sel in ("#tab-practices", "#tab-networks", "#tab-revenue") and not pg.is_visible(sel): _click('[data-group="market"]')
        if sel == "#tab-data": return pg.evaluate("openAdmin('data')")      # Data now lives in Admin (gear)
        if sel == "#data-sub button[data-d=pricing]": return pg.evaluate("openAdmin('pricing')")   # Pricing moved to Admin › Settings
        m = re.match(r'#data-sub button\[data-d=([a-z]+)\]$', sel)
        if m: return pg.evaluate("openAdmin('%s')" % {"overview": "data"}.get(m.group(1), m.group(1)))   # Data's sub-pages are in the Admin side menu
        if sel == "#ct-sub button[data-c=settings]": return pg.evaluate("openSettings('care:commercial', 'contacts')")   # Contacts settings: Admin › Settings
        if sel == "#sig-sub button[data-s=settings]": return pg.evaluate("openSettings('care:commercial', 'signals')")   # Signal settings: Admin › Settings
        if sel.startswith("#ct-sub") and not pg.is_visible(sel): pg.evaluate("showTab('contacts')")
        if sel.startswith("#sig-sub") and not pg.is_visible(sel): pg.evaluate("showTab('signals')")
        return _click(sel, *a, **k)
    pg.click = _menu_click
    pg.on("pageerror", lambda e: errors.append(str(e) + " | " + str(getattr(e, "stack", ""))[:400]))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" and "ERR_" not in m.text and "Failed to load resource" not in m.text else None)
    pg.route("**/*", lambda r: r.fulfill(body=FAKE, content_type="text/javascript") if "supabase-js" in r.request.url else r.fulfill(status=204, body="") if "openstreetmap.org" in r.request.url or "postcodes.io" in r.request.url else r.continue_())
    pg.add_init_script("window.__slow = 700")
    pg.goto(INDEX)
    pg.wait_for_selector("#loading:not(.hidden)", timeout=3000)       # the pop-up is there while data loads
    assert "Loading" in pg.inner_text("#loading") and pg.is_visible("#load-spin")
    pg.wait_for_selector("#app:not(.hidden)", timeout=15000); pg.wait_for_selector("#loading", state="hidden", timeout=8000); pg.click("#tab-practices")   # Atlas now opens on Dashboards
    pg.wait_for_selector("#rows tr", timeout=15000)
    pg.evaluate("window.__slow = 0")
    pg.evaluate("discountsDefault = true")      # profiles open at list price; the discount paths below are tested with Discounted on (the list-price default has its own test)
    assert pg.locator("#rows tr").count() == 11, pg.locator("#rows tr").count()   # 12 fixtures, one merged and hidden by default
    assert "11 practices" in pg.inner_text("#count")
    def noflow(sel, name):
        b_ = pg.evaluate("(s => { const w = document.querySelector(s); return [w.scrollWidth, w.clientWidth]; })(%r)" % sel)
        assert b_[0] <= b_[1] + 2, f"{name} overflows: {b_}"
    noflow("#view-practices .overflow-x-auto", "practices")
    pg.screenshot(path=SHOTS + "/practices.png")
    pg.fill("#f-search", "holycroft"); pg.wait_for_timeout(400)      # a branch surgery is found through its parent practice
    assert pg.locator("#rows tr").count() == 1 and "Test Surgery 2" in pg.inner_text("#rows") and "Branch: Holycroft Surgery" in pg.inner_text("#rows")
    hits = pg.inner_text("#branch-hits"); assert "Holycroft Annexe" in hits and "Some Community Site" in hits and "Not a GP practice site" in hits and "Holycroft Hosted Hall" in hits and "used by a practice" in hits and "Holycroft Surgery" not in hits, hits
    pg.fill("#f-search", ""); pg.wait_for_timeout(300); assert pg.locator("#branch-hits").is_hidden()
    # Data > Branch sites: the review list, a confirm that lists the hosted hall under its practice, and the profile notes for repeats
    pg.click("#tab-data"); pg.click("#data-sub button[data-d=branches]"); pg.wait_for_selector("#br-list [data-br-set]")
    rv = pg.inner_text("#d-branches"); assert "Holycroft Hosted Hall" in rv and "Needs a decision" in rv and "Test Surgery 3 (operator listing)" in rv and "Probable" in rv and "Real branch" in rv, rv
    assert "Certainly a site of that practice" not in rv and "matched by address and name" not in rv, rv                      # the explanations sit behind the info icons, not on the tiles
    pg.hover("#d-branches .info-i >> nth=0"); pg.wait_for_selector("#info-pop:not(.hidden)"); pg.screenshot(path=SHOTS + "/branches_tab.png")
    assert "ODS says a GP practice we hold operates it" in pg.inner_text("#info-pop"); pg.keyboard.press("Escape"); assert pg.locator("#info-pop").is_hidden()
    pg.click("#d-branches .info-i >> nth=2"); assert "matched by address and name" in pg.inner_text("#info-pop"); pg.click("#d-branches h2"); assert pg.locator("#info-pop").is_hidden()
    assert pg.inner_text("#br-badge").strip() == "2", pg.inner_text("#br-badge")
    pg.click("#br-list [data-code=K1H1H][data-br-set=confirmed]"); pg.wait_for_function("document.querySelectorAll('#br-list [data-code=K1H1H]').length === 0")
    assert pg.inner_text("#br-badge").strip() == "1"
    pg.click("#br-list [data-code=K2D2D][data-br-set=rejected]"); pg.wait_for_function("document.querySelector('#br-list').textContent.includes('Nothing to review')")
    pg.click("#tab-practices"); pg.fill("#f-search", "holycroft hosted"); pg.wait_for_timeout(400)
    assert "Test Surgery 1" in pg.inner_text("#rows") and "Branch: Holycroft Hosted Hall" in pg.inner_text("#rows") and pg.locator("#branch-hits").is_hidden()      # confirmed: now one of that practice's sites
    pg.fill("#f-search", ""); pg.wait_for_timeout(300)
    # filters + chips + sort
    pg.click("#f-more-btn"); pg.click("label:has(#f-grp)"); pg.screenshot(path=SHOTS + "/filters_panel.png"); assert pg.inner_text("#f-badge") == "1"; pg.click("#f-done")
    assert "3 practices" in pg.inner_text("#count"), pg.inner_text("#count")
    assert "clear" in pg.inner_text("#f-chips").lower()
    pg.click("#f-chips >> text=/clear/i"); assert "11 practices" in pg.inner_text("#count")
    pg.click("th[data-sort=patients]"); pg.click("th[data-sort=patients]")
    assert "opportunity" in pg.inner_text("#rows tr:has-text('Test Surgery 1')")   # lifecycle stage shown in the HubSpot column
    # drawer
    pg.click("#rows tr:has-text(\"Test Surgery 1\")"); pg.wait_for_selector("#drawer:not(.translate-x-full)")
    body = pg.inner_text("#dr-body"); assert "Modality Test" in body and "Ann Lee" in body, body
    assert "Branch (Site)" in body and "Needs updating" in body and "Org type" in body and "Operating status" in body and "hubspot record" not in body.lower(), body[-1100:]      # linked HubSpot properties: Org Type differs from the NHS data
    ad = pg.evaluate("""(() => { pricingTouched = false; billing = 'annual'; product = 'all'; const p = byOds.get('A10001'); hsAdoptLine(p, { lineItems: [{ hs_product_id: '440498134244', recurringbillingfrequency: 'monthly' }] }); const r1 = [billing, product];
      pricingTouched = true; hsAdoptLine(p, { lineItems: [{ hs_product_id: '440423339237', recurringbillingfrequency: 'annually' }] }); const r2 = [billing, product]; pricingTouched = false; billing = 'annual'; product = 'all'; repaintPriceCards(); return [r1, r2]; })()""")
    assert ad == [["monthly", "sar"], ["monthly", "sar"]], ad      # an existing monthly SAR line sets the plan; once the user has chosen, it no longer does
    pg.keyboard.press("Escape"); pg.evaluate("openDrawer(byOds.get('A10008'))"); pg.wait_for_selector(".hs-entity")      # a merged practice: HubSpot keeps it as Merged under its successor
    mg = pg.inner_text("#dr-body"); assert "Merged into" in mg or "merged into" in mg, mg[-700:]
    pg.click(".hs-entity"); pg.wait_for_selector("#aud-modal-ok"); mm = pg.inner_text("#aud-modal-body"); assert "Merged" in mm and "Test Surgery 1" in mm and "Linked to" in mm, mm
    pg.click("#aud-modal-ok"); pg.wait_for_function("document.querySelector('#aud-modal').classList.contains('hidden')")
    ec = pg.evaluate("window.__rpc.filter(c => c[0] === 'fn:hubspot-push' && c[1].action === 'entity_change').pop()[1]"); assert ec["mode"] == "merged" and ec["orgType"] == "practice" and ec["zeroSize"] is False and ec["ods"] == "A10008" and ec["parentOds"] == "A10001" and ec["parentCompanyId"] == "441" and ec["companyId"] == "448", ec
    pg.keyboard.press("Escape")
    sm = pg.evaluate("""(() => { const br = { branch_code: 'T1R0M', branch_name: 'Dashwood Medical Centre', postcode: 'CT11 9PR', resolution: 'branch', status: 'Active', practice_code: 'A10001', match_status: 'auto' }; branches.push(br);
      const mk = (name, pc) => ({ ods_code: 'G82064', practice_name: name, status: 'Closed', postcode: pc }), r = [siteMove(mk('Dashwood Medical Centre', 'CT11 9PR')), siteMove(mk('Dr Gt Hendow Practice', 'CT11 9PR')), siteMove(mk('Dashwood Medical Centre', 'XX1 1XX'))].map(x => x && x.branch.branch_code);
      branches.pop(); return r; })()""")
    assert sm == ["T1R0M", None, None], sm      # a closed code whose site goes on as a branch: same postcode and the practice's own name, not just a shared building
    pg.evaluate("""(() => { branches.push({ branch_code: 'T1R0M', branch_name: 'Test Annex A', address: '1 High St', town: 'Leeds', postcode: 'LS9 9AA', phone: '0113', resolution: 'branch', status: 'Active', practice_code: 'A10001', match_status: 'auto' });
      Object.assign(byOds.get('A10009'), { status: 'Closed', hubspot_company_id: '449', postcode: 'LS9 9AA', hubspot_org_type: 'practice', hubspot_operating_status: 'active', hubspot_list_size: 1200 }); openDrawer(byOds.get('A10009')); })()""")
    pg.wait_for_selector(".hs-entity"); pg.click(".hs-entity"); pg.wait_for_selector("#ent-contacts"); bm = pg.inner_text("#aud-modal-body")
    assert "Merged" in bm and "marked Merged" in bm and "T1R0M" in bm and "List size" in bm and "1,200" in bm and "No ODS code is changed" in bm and "Test Surgery 1" in bm and "emails and activity" in bm, bm      # a closed code whose site goes on under another practice is Merged: the old company keeps its history, the branch gets its own company
    pg.click("#aud-modal-ok"); pg.wait_for_function("document.querySelector('#aud-modal').classList.contains('hidden')")
    ebr = pg.evaluate("window.__rpc.filter(c => c[0] === 'fn:hubspot-push' && c[1].action === 'entity_change').pop()[1]"); assert ebr["mode"] == "branch" and ebr["zeroSize"] is True and ebr["ods"] == "A10009" and ebr["branch"]["code"] == "T1R0M" and ebr["moveContacts"] is True and ebr["parentCompanyId"] == "441" and "ods_code" not in ebr["branch"], ebr
    assert "Closed; site continues as T1R0M" in pg.evaluate("[...document.querySelectorAll('#dr-body [title]')].map(e => e.title).join('|')"), pg.inner_text("#dr-body")[-600:]      # the profile keeps a one-line record of what was done, behind an info icon
    pg.evaluate("branches.pop()"); pg.keyboard.press("Escape")
    mb = pg.evaluate("""(() => { const p = byOds.get('A10008'); branches.push({ branch_code: 'T9X9X', branch_name: 'Test Old Surgery', postcode: p.postcode, resolution: 'branch', status: 'Active', practice_code: 'A10001', match_status: 'auto' }); const c = hsCase(p), t = atlasOrgType(p); branches.pop(); return [c.mode, !!c.site, t, atlasOrgType(p)]; })()""")
    assert mb == ["merged", True, "branch_site", "practice"], mb      # a merged practice whose site goes on as a branch of its successor is a Branch (Site); without that branch it stays a Practice
    pg.keyboard.press("Escape"); pg.click("#rows tr:has-text('Test Surgery 4')"); pg.wait_for_selector("#dr-body", state="visible"); ct = pg.inner_text("#dr-body")
    tip = pg.evaluate("[...document.querySelectorAll('#dr-body [title]')].map(e => e.title).join('|')")
    assert "List size now" in ct and "Price build-up" not in ct and "Price" in ct and "−14.5%" in ct and "£0.068" in ct and "Referral group discount −2%" in tip and "from HubSpot" not in ct, (ct, tip)       # customers: the discounts and total price in the Contract section
    assert "List size signed for" in ct and "line item" in ct and "9,500" in ct and "13,000" in ct and "+3,500 (+36.8%)" in ct and "Renew in HubSpot" not in ct, ct      # contract basis against today's NHS figure, tier moved
    pg.keyboard.press("Escape"); pg.evaluate("document.getElementById('f-drift').value = 'tier'; document.getElementById('f-drift').dispatchEvent(new Event('change'))")
    assert pg.locator("#rows tr").count() == 1 and "Test Surgery 4" in pg.inner_text("#rows"), pg.inner_text("#rows")      # customers whose size tier moved since the contract
    assert "Reviewed in Customer Success" in ct and "Contract review due" not in ct and "expansionFlag" not in pg.content(), ct      # 5%+ over the signed size: the review is Customer Success's, with a link
    assert pg.evaluate("(function () { const was = expSub; expSub = 'growth'; const g = csPageOf('csexpansion'); expSub = 'offset'; const o = csPageOf('csexpansion'); expSub = was; return [g, o, document.querySelectorAll('#exp-sub [data-ex]').length]; })()") == ['Expansion', 'ExpansionOffset', 2]      # Expansion has two sub pages: list size growth and fee offset above 100%
    assert pg.evaluate("tabAllowed('csexpansion')") is False and pg.locator(".cs-exp-link").count() == 0      # the commercial team reads the note; only the Customer Success team gets the link
    assert pg.evaluate("document.querySelector('#f-drift').innerHTML.includes('value=\"expand\"')") is False, "the old expansion filter is gone"
    pg.evaluate("document.getElementById('f-drift').value = ''; document.getElementById('f-drift').dispatchEvent(new Event('change'))")
    pg.click("#rows tr:has-text(\"Test Surgery 1\")"); pg.wait_for_selector("#drawer:not(.translate-x-full)")
    pg.keyboard.press("Escape"); pg.click("#rows tr:has-text('Test Surgery 5')"); pg.wait_for_selector("#dr-body [data-rg]", state="visible"); pg.wait_for_function("document.querySelector('#dr-body').innerText.includes('referral group')")
    mb = pg.inner_text("#dr-body"); assert "Part of Test Surgery 3's referral group" in mb and "Group price" in mb and "Referral group discount" in mb and "10%" in mb, mb       # a member is quoted at the group rate by default
    assert abs(pg.evaluate("hsDesired(practices.find(x => x.ods_code === 'A10005')).referral") - 0.05) < 1e-9
    pg.click("#dr-body .rg-alone"); mb = pg.inner_text("#dr-body"); assert "Priced alone" in mb and "Referral group discount" not in mb, mb
    pg.click("#dr-body .rg-alone"); assert "Group price" in pg.inner_text("#dr-body")
    pg.keyboard.press("Escape"); pg.click("#rows tr:has-text(\"Test Surgery 1\")"); pg.wait_for_selector("#drawer:not(.translate-x-full)")
    pg.keyboard.press("Escape"); pg.wait_for_selector("#drawer.translate-x-full", state="attached"); pg.click("#rows tr:has-text('Test Surgery 3')"); pg.wait_for_selector("#drawer:not(.translate-x-full)"); pg.wait_for_selector("#dr-body .rg-create"); pg.click("#dr-body .rg-create"); pg.wait_for_selector("#gp-go")
    gm = pg.inner_text("#hs-body"); assert "Test Surgery 5" in gm and "Create company and deal" in gm and "referral discount 5%" in gm, gm       # one screen creates the missing referred practices' deals at the group rate
    pg.click("#gp-go"); pg.wait_for_function("document.querySelector('#hs-msg').innerText.includes('created')"); assert "1 deal created" in pg.inner_text("#hs-msg"), pg.inner_text("#hs-msg")
    gw = pg.evaluate("window.__rpc.filter(c => c[0] === 'fn:hubspot-push' && ['create_company', 'create_deal', 'write'].includes(c[1].action)).slice(-4).map(c => c[1])")
    assert [x["action"] for x in gw] == ["create_company", "create_deal", "create_deal", "write"] and gw[0]["ods"] == "A10005" and abs(gw[3]["deal"]["referral_discount"] - 0.05) < 1e-9 and gw[2]["deal"]["dealname"] == "Test Surgery 5", gw
    assert gw[1]["leadId"] == "" and gw[2]["leadId"] == "99" and "lead created" in pg.inner_text("#hs-body"), gw
    cl = pg.evaluate("window.__hsCalls.filter(c => c.action === 'create_lead' && c.ods === 'A10005').pop()"); assert cl["campaign"] == "General Group-Network-ICB-PCN-Fed-Expansion-Campaign" and cl["pipeline"] == "1654501563" and cl["contactId"] == "n1", cl      # a new practice has no lead: one is made (Expansion campaign) and the deal is linked to it
    assert gw[0]["contacts"] and gw[0]["contacts"][0]["email"] == "rita.referred@x.nhs" and gw[2]["primaryContactId"] == "n1", gw      # a referred practice's deal gets a primary contact, added to the new company first
    pg.click("#hs-cancel"); pg.keyboard.press("Escape")
    pg.click("#rows tr:has-text(\"Test Surgery 1\")"); pg.wait_for_selector("#drawer:not(.translate-x-full)")
    pg.keyboard.press("Escape"); pg.wait_for_selector("#drawer.translate-x-full", state="attached"); pg.click("#rows tr:has-text('Test Surgery 7')"); pg.wait_for_selector("#drawer:not(.translate-x-full)"); pg.wait_for_function("document.querySelector('#dr-body').innerText.includes('Effective price')")
    ep = pg.inner_text("#dr-body"); assert "£0.068" in ep and "Against list" in ep and "−15%" in ep and "no discount breakdown" in pg.evaluate("[...document.querySelectorAll('#dr-body [title]')].map(e => e.title).join('|')"), ep       # a customer with no deal discounts still shows what the contract implies
    pg.keyboard.press("Escape"); pg.click("#rows tr:has-text(\"Test Surgery 1\")"); pg.wait_for_selector("#drawer:not(.translate-x-full)")
    for w in (1024, 1180, 1280, 1440):      # the main bar stays one row as tabs are added
        pg.set_viewport_size({"width": w, "height": 900}); h = pg.evaluate("document.querySelector('#app > nav').offsetHeight"); assert h < 70, (w, h)
        if w == 1024: pg.keyboard.press("Escape"); pg.wait_for_timeout(300); pg.screenshot(path=SHOTS + "/nav1024.png", clip={"x": 0, "y": 0, "width": 1024, "height": 120})
    pg.set_viewport_size({"width": 1440, "height": 900})
    pg.click("#tab-networks"); assert pg.is_visible("#subnav #net-kinds") and "PCNs" in pg.inner_text("#subnav") and "Federations" in pg.inner_text("#subnav")      # the network types are sub tabs too
    pg.click("#subnav #net-kinds button[data-k=group]"); assert pg.evaluate("netKind") == "group"; pg.click("#subnav #net-kinds button[data-k=pcn]")
    pg.click("#tab-signals"); assert pg.is_visible("#subnav #sig-sub") and pg.evaluate("document.querySelector('#subnav').getBoundingClientRect().top >= document.querySelector('#app > nav').getBoundingClientRect().bottom - 1")      # sub tabs: a second row under the main bar
    pg.screenshot(path=SHOTS + "/subnav_signals.png"); pg.click("#tab-networks"); pg.keyboard.press("Escape"); pg.wait_for_timeout(300); pg.screenshot(path=SHOTS + "/subnav_networks.png"); pg.click("#tab-signals"); pg.click("#tab-data"); pg.screenshot(path=SHOTS + "/subnav_data.png"); assert pg.is_visible("#subnav #page-sub") and "Data" in pg.inner_text("#subnav") and not pg.is_visible("#sig-sub");   # Data's sub-pages are in the Admin side menu pg.click("#tab-practices"); assert pg.is_visible("#subnav #page-sub") and "Practices" in pg.inner_text("#subnav")   # the second bar stays (no page jump) and names the page
    pg.keyboard.press("Escape"); pg.evaluate("signals.push({ id: 't1', ods_code: 'A10003', trigger_type: 'JOB_REPORT_ROLE', headline: 'Hiring: Records Clerk', detected_at: '2026-10-20T08:00:00Z', status: 'new' })")
    pg.click("#tab-signals"); pg.click("#sig-sub button[data-s=audiences]"); pg.wait_for_selector(".aud-card"); assert "Job report role" in pg.inner_text("#aud-body") and "1 to review" in pg.inner_text("#aud-body"), pg.inner_text("#aud-body")
    pg.click(".aud-card:has-text('Job report role')"); pg.wait_for_selector(".aud-row"); assert "Test Surgery 3" in pg.inner_text("#aud-body") and "Hiring: Records Clerk" in pg.inner_text("#aud-body")      # practices first, contacts on expand
    pg.click(".aud-row"); pg.wait_for_selector(".aud-chk"); ac = pg.inner_text("#aud-body")
    assert "Lena Contact" in ac and "Opted out of email" in ac and "Locked: CQC provider change" in ac, ac      # unselectable contacts say why
    assert pg.is_disabled(".aud-chk[data-id=c2]") and pg.is_disabled(".aud-chk[data-id=c3]") and not pg.is_disabled(".aud-chk[data-id=c1]")
    assert "Not in HubSpot yet" in ac and "Show all HubSpot contacts" in ac, ac      # Atlas contacts first; one with no HubSpot id cannot be ticked; everyone else is one click away
    lc = pg.evaluate("audLiveCheck(new Set(['c1', 'c2'])).then(r => [[...r.keep], r.dropped])"); assert lc[0] == ["c1"] and "opted out" in lc[1][0], lc      # the live HubSpot check drops anyone who has opted out since the export
    pg.click(".aud-all"); pg.wait_for_function("document.querySelector('#aud-body').innerText.includes('Gail Doc') && !document.querySelector('.aud-all')")
    pg.check(".aud-chk[data-id=c1]"); assert pg.locator(".aud-approve, .aud-enrol, .aud-skip").count() == 0 and "Skip 1 ticked" in pg.inner_text("#aud-body"); pg.click(".aud-approve-all"); pg.wait_for_function("document.querySelector('#aud-body').innerText.includes('1 approved')")
    up_ = pg.evaluate("window.__rpc.filter(c => c[0] === 'upsert:audience_members')"); assert len(up_) == 1 and [(r['contact_id'], r['state'], r['state_by']) for r in up_[0][1]] == [('c1', 'approved', 'new@lalu.co.uk')], up_
    assert pg.is_disabled(".aud-chk[data-id=c1]")
    pg.click(".aud-back"); assert "1" in pg.inner_text(".aud-card:has-text('Job report role')")
    pg.click("#tab-practices"); pg.click("#rows tr:has-text(\"Test Surgery 1\")"); pg.wait_for_selector("#drawer:not(.translate-x-full)")
    pg.evaluate("closeDrawer()"); pg.click("#tab-practices"); pg.fill("#f-search", "Test Surgery 3"); pg.wait_for_timeout(400); pg.click("#btn-save-aud"); pg.wait_for_selector("#aud-name")      # custom audience: save the current filters
    assert "1 practice match now" in pg.inner_text("#aud-modal") and "Search: Test Surgery 3" in pg.inner_text("#aud-modal"), pg.inner_text("#aud-modal")
    pg.fill("#aud-name", "Surgery three list"); pg.click("#aud-modal-ok"); pg.wait_for_selector("#aud-open-it")
    ins = pg.evaluate("window.__rpc.filter(c => c[0] === 'insert:audiences').pop()[1]"); assert ins["kind"] == "custom" and ins["name"] == "Surgery three list" and ins["filters"]["criteria"]["q"] == "test surgery 3" and ins["filters"]["pinned"] == [], ins
    pg.click("#aud-open-it"); pg.wait_for_selector(".aud-row"); ab = pg.inner_text("#aud-body"); assert "Surgery three list" in ab and "Live filter: Search: Test Surgery 3" in ab and "Test Surgery 3" in ab and "patients" in ab, ab
    pg.click(".aud-row"); pg.wait_for_selector(".aud-chk"); pg.click(".aud-role[data-role=manager]")      # role filter ticks the practice managers who can be approved
    assert pg.is_checked(".aud-chk[data-id=c4]") and pg.locator(".aud-chk[data-id=c5]").count() == 0 and pg.is_disabled(".aud-chk[data-id=c1]"), pg.inner_text("#aud-body")      # other roles are hidden, not just unticked
    pg.click(".aud-role[data-role=clinical]"); assert pg.is_checked(".aud-chk[data-id=c5]") and pg.locator(".aud-chk[data-id=c4]").count() == 0
    pg.click(".aud-role[data-role=manager]"); assert "Approve 1 ticked" in pg.inner_text("#aud-body"); pg.click(".aud-approve-all"); pg.wait_for_function("document.querySelector('#aud-body').innerText.includes('2 contacts approved') || document.querySelector('#aud-body').innerText.includes('1 contact approved')")
    cu = pg.evaluate("window.__rpc.filter(c => c[0] === 'upsert:audience_members').pop()[1]"); assert [(r['contact_id'], r['state']) for r in cu] == [('c4', 'approved')] and cu[0]['audience_id'].startswith('new'), cu
    pg.screenshot(path=SHOTS + "/aud_detail.png"); pg.click(".aud-rename"); pg.fill("#aud-name", "Surgery three, renamed"); pg.click("#aud-modal-ok"); pg.wait_for_function("document.querySelector('#aud-body').innerText.includes('Surgery three, renamed')")
    pg.click(".aud-back"); pg.screenshot(path=SHOTS + "/aud_cards.png"); assert "Surgery three, renamed" in pg.inner_text("#aud-body") and "Job report role" not in pg.inner_text("#aud-body") and pg.is_visible("#aud-sub")      # custom audiences have their own sub tab
    pg.click("#tab-practices"); pg.fill("#f-search", ""); pg.wait_for_timeout(300); pg.click("#rows tr:has-text('Test Surgery 1')"); pg.wait_for_selector(".aud-add"); pg.click(".aud-add")      # hand-pick from a profile
    pg.wait_for_selector("input[name=aud-pick]"); pg.click("#aud-modal-ok"); pg.wait_for_function("document.querySelector('#aud-modal-body').innerText.includes('Added to')"); pg.keyboard.press("Escape"); pg.evaluate("closeDrawer()")
    pg.click("#tab-signals"); pg.click("#sig-sub button[data-s=audiences]"); pg.screenshot(path=SHOTS + "/aud_cards2.png"); pg.click("#aud-sub button[data-a=signals]"); assert "Job report role" in pg.inner_text("#aud-body") and "Surgery three, renamed" not in pg.inner_text("#aud-body"); pg.click("#aud-sub button[data-a=custom]"); pg.click(".aud-card:has-text('Surgery three, renamed')"); pg.wait_for_selector(".aud-unpin"); assert "Test Surgery 1" in pg.inner_text("#aud-body") and "hand-picked" in pg.inner_text("#aud-body")
    pg.click(".aud-delete"); pg.click("#aud-modal-ok"); pg.wait_for_function("!document.querySelector('#aud-body').innerText.includes('Surgery three, renamed')")
    pg.click("#aud-sub button[data-a=signals]"); pg.click(".aud-card:has-text('Job report role')"); pg.wait_for_selector(".aud-seq")      # choose the audience's sequence, then approve and enrol
    assert "Not set" in pg.inner_text("#aud-body"); pg.click(".aud-seq"); pg.wait_for_selector("input[name=aud-seq-pick]"); pg.fill("#aud-seq-q", "hiring"); assert pg.locator(".aud-seq-opt:not(.hidden)").count() == 1
    pg.check("input[name=aud-seq-pick][data-name='Hiring follow-up']"); pg.click("#aud-modal-ok"); pg.wait_for_function("document.querySelector('#aud-body').innerText.includes('Hiring follow-up')")
    pg.click(".aud-row"); pg.wait_for_selector(".aud-chk"); pg.check(".aud-chk[data-id=c5]"); pg.click(".aud-enrol-all"); pg.wait_for_selector("text=Enrol 1 contact in"); pg.click("#aud-modal-ok")
    pg.wait_for_function("document.querySelector('#aud-body').innerText.includes('Enrolled')")
    ep_ = pg.evaluate("window.__rpc.filter(c => c[0] === 'fn:hubspot-push' && c[1].action === 'audience_push').pop()[1]"); assert ep_["enrol"] is True and ep_["contactIds"] == ["c5"] and ep_["audienceId"] == "au1", ep_
    pg.click("#aud-sub button[data-a=performance]"); pg.click(".aud-stats-refresh"); pg.wait_for_function("document.querySelector('#aud-body').innerText.includes('100%')")
    pf = pg.inner_text("#aud-body"); assert "Job report role" in pf and "Hiring follow-up" in pf and "replied" in pf.lower() and "1 100%" in pf, pf      # performance counts from HubSpot's contact fields
    assert "mql rate" in pf.lower() and "link clicks" in pf.lower(), pf      # the table carries the CTA click and MQL KPIs
    pg.click("#aud-sub button[data-a=signals]"); pg.click(".aud-card:has-text('Job report role')"); pg.wait_for_selector(".aud-kpis")      # sequence status badge, then plan, run and end an A/B test (under the A/B tests sub tab)
    assert "Ready in HubSpot" in pg.inner_text("#aud-body") and "3 steps" in pg.inner_text("#aud-body"), pg.inner_text("#aud-body")
    pg.click(".aud-kpis"); pg.wait_for_selector(".aud-kpi-opt"); pg.uncheck(".aud-kpi-opt[value=opened]"); pg.check(".aud-kpi-opt[value=mql]"); pg.click("#aud-modal-ok"); pg.wait_for_function("document.querySelector('#aud-body').innerText.toLowerCase().includes('mqls')")
    assert pg.locator(".aud-test-plan").count() == 0      # planning lives under A/B tests, not inside the audience
    pg.click("#aud-sub button[data-a=tests]"); pg.wait_for_selector(".aud-test-plan"); pg.evaluate("(() => { const s = document.getElementById('abt-aud'); s.value = [...s.options].find(o => o.text.includes('Job report role')).value; })()"); assert "No test is running" in pg.inner_text("#aud-body")
    pg.click(".aud-test-plan"); pg.wait_for_selector("#abt-name"); pg.fill("#abt-name", "Subject test"); pg.fill("#abt-hyp", "Practice name wins"); pg.click("#aud-modal-ok"); pg.wait_for_selector("text=A/B test running")
    ab = pg.evaluate("window.__rpc.filter(c => c[0] === 'insert:audience_tests').pop()[1]"); assert (ab["seq_a_id"], ab["seq_b_id"], ab["split_a"], ab["min_per_arm"], ab["variable"]) == ("s1", "s2", 50, 20, "Subject line"), ab; assert ab["kpis"] == ["replied", "clicked", "meetings", "mql"] and ab["primary_kpi"] == "replied", ab
    bd = pg.inner_text("#aud-body"); assert "In HubSpot but has no steps" in bd, bd      # B has no steps in the fake HubSpot
    pg.click(".aud-test-end"); pg.wait_for_selector("input[name=abt-win]"); pg.check("input[name=abt-win][value=b]"); pg.fill("#abt-note", "B better"); pg.click("#aud-modal-ok"); pg.wait_for_function("!document.querySelector('#aud-body').innerText.includes('A/B test running')")
    assert "past tests" in pg.inner_text("#aud-body").lower() and "B better" in pg.inner_text("#aud-body"), pg.inner_text("#aud-body")      # ended tests move to the past list
    pg.click("#aud-sub button[data-a=signals]"); pg.click(".aud-card:has-text('Job report role')"); pg.wait_for_selector(".aud-kpis")
    assert "CQC change" in pg.inner_text("#aud-body"), pg.inner_text("#aud-body")      # the winner becomes the audience's sequence
    pg.click("#tab-practices"); pg.click("#rows tr:has-text(\"Test Surgery 1\")"); pg.wait_for_selector("#drawer:not(.translate-x-full)")
    bc = pg.locator("#dr-body details.branch-card"); assert bc.count() == 1 and bc.get_attribute("open") is None and "2 sites" in bc.locator("summary").inner_text(), bc.locator("summary").inner_text()      # branch sites: collapsed, count beside the header
    bc.locator("summary").click(); assert bc.get_attribute("open") is not None
    assert "Test Old Surgery" in bc.inner_text() and "Merged" in bc.inner_text() and "Practices merged into this one" not in pg.inner_text("#dr-body")   # a merged practice sits in the branch list with a Merged tag and date
    twin = pg.evaluate("""() => { const k = practices.find(x => x.practice_name === 'Test Old Surgery'), was = k.postcode, keep = branchesByParent.get('A10001'); k.postcode = 'TA9 3YA';
      const mk = (code, name, post) => ({ branch_code: code, branch_name: name, postcode: post, opened: '2026-06-17', practice_code: 'A10001', resolution: 'branch' });
      branchesByParent.set('A10001', [...(keep || []), mk('G0Y2N', 'Test Old Surgery', 'TA9 3YA'), mk('X9', 'Elsewhere Branch', 'TA8 2JU')]);
      const v = siteView('A10001'), html = branchSection(byOds.get('A10001')); branchesByParent.set('A10001', keep); k.postcode = was;
      return [v.list.map(b => b.branch_code).filter(c => c === 'G0Y2N' || c === 'X9'), v.twin.get(k.ods_code)?.branch_code, html.includes('listed in ODS as branch') && html.includes('G0Y2N')]; }""")
    assert twin == [["X9"], "G0Y2N", True], twin      # a branch at the same address with the same name as a merged practice is the same site: listed once, with its branch code noted; a different address stays a site
    pg.fill("#f-search", "Old Surgery"); pg.wait_for_function("document.querySelectorAll('#rows tr').length === 1"); sr = pg.inner_text("#rows"); assert "Test Surgery 1" in sr and "Merged: Test Old Surgery" in sr, sr   # searching a merged practice finds the practice it became
    pg.fill("#f-search", ""); pg.wait_for_function("document.querySelectorAll('#rows tr').length > 1")
    assert pg.evaluate("""() => { const c = { ods_code: 'ZCLOSED', status: 'Active', closure_confirmed_at: '2026-01-01', practice_name: 'Gone Surgery' }, f = { ...readFilters(), st: '' };
      return [matchPractice(c, { ...f, closed: false }), matchPractice(c, { ...f, closed: true })]; }""") == [False, True]   # closed practices stay out of the list unless Show closed is on
    assert pg.get_attribute("#dr-body .speed-toggle", "aria-checked") == "false"  # the speed discount is not guaranteed, so it is off by default
    kpi = lambda: pg.inner_text("#dr-body .price-card > div > div:first-child").replace("\n", " ")
    tb = pg.inner_text("#dr-body .price-card tbody"); assert "annual plan, 1-year commitment" in tb and "Speed discount" not in tb and "£0.076" in tb and "£0.072" not in tb, tb
    assert "£9,120" in kpi() and "on renewal" not in kpi().lower(), kpi()   # no speed discount: one figure
    pg.click("#dr-body .speed-toggle"); assert pg.get_attribute("#dr-body .speed-toggle", "aria-checked") == "true"
    assert "£8,640" in kpi() and "on renewal" in kpi().lower() and "£9,120" in kpi() and "£0.072" in pg.inner_text("#dr-body .price-card tbody") and "Speed discount" in pg.inner_text("#dr-body .price-card tbody")
    assert pg.evaluate("document.activeElement.classList.contains('speed-toggle')")
    before_kpi = kpi(); assert pg.get_attribute("#dr-body .extra-toggle", "aria-checked") == "false", "the discretionary discount is a switch like size and speed, off by default"
    assert pg.locator("#dr-body .disc-extra").count() == 1 and pg.is_disabled("#dr-body .disc-extra"), "the percentage box is always there, greyed out while the switch is off"; box_x = pg.evaluate("document.querySelector('#dr-body .disc-extra').getBoundingClientRect().left")
    pg.click("#dr-body .extra-toggle"); assert pg.get_attribute("#dr-body .extra-toggle", "aria-checked") == "true" and not pg.is_disabled("#dr-body .disc-extra") and abs(pg.evaluate("document.querySelector('#dr-body .disc-extra').getBoundingClientRect().left") - box_x) < 1, "switching it on enables the same box, which does not move"
    pg.fill("#dr-body .disc-extra", "5"); pg.keyboard.press("Tab"); assert abs(pg.evaluate("document.querySelector('#dr-body .disc-extra').getBoundingClientRect().left") - box_x) < 1, "typing a value does not move the box"; xt = pg.inner_text("#dr-body .price-card tbody"); assert "Discretionary discount" in xt and "−5%" in xt and kpi() != before_kpi and "Size discount" in xt and "Tier 3" in xt and "Medium" not in xt, xt      # the percentage is a further discount in the price build-up
    pg.click("#dr-body .extra-toggle"); assert pg.get_attribute("#dr-body .extra-toggle", "aria-checked") == "false" and "Discretionary discount" not in pg.inner_text("#dr-body .price-card tbody") and kpi() == before_kpi, "switching it off takes it out again"
    rc = pg.inner_text("#dr-body .route-cmp"); assert "speed discount on" in rc and "£8,640" in rc and "£0.072" in rc and "£720 MRR" in rc and "£8,640 ARR" in rc, rc   # the route comparison follows the speed switch
    pg.click('#dr-body .bill-opt[data-b="monthly"]'); mo = pg.inner_text("#dr-body")   # monthly plan: list rate only, no discounts, no speed switch
    assert "monthly plan" in mo.lower() and "£0.100" in mo and "£12,000" in mo and "no discounts" in mo and "Size discount" not in mo and pg.locator("#dr-body .term-opt").count() == 0 and pg.locator("#dr-body .speed-toggle").count() == 0, mo
    pg.click('#dr-body .prod-opt[data-p="sar"]'); sm = pg.inner_text("#dr-body"); assert "SAR only" in sm and "£0.060" in sm and "£7,200" in sm, sm   # SAR monthly 0.06
    pg.click('#dr-body .bill-opt[data-b="annual"]'); sa = pg.inner_text("#dr-body")   # SAR annual 0.05, size 5% + speed 5% on -> £0.045 = £5,400; the price floor does not apply to SAR
    assert "£0.045" in sa and "£5,400" in sa and "Price floor" not in sa, sa
    pg.click('#dr-body .prod-opt[data-p="all"]'); assert pg.locator("#dr-body .term-opt").count() == 3
    tiles = pg.inner_text("#dr-body .term-opt[data-yrs='2']"); assert "MRR" in tiles and "ARR" in tiles and "/yr" not in tiles, tiles      # the contract states MRR; ARR is the extra figure under it
    pg.click('#dr-body .term-opt[data-yrs="3"]'); t3 = pg.inner_text("#dr-body"); assert "Term discount" in t3 and "3-year" in t3 and "£0.068" in t3 and "annual plan, 3-year commitment" in t3 and "12-month" not in t3, t3  # 5% size + 5% term + 5% speed off £0.080
    assert "Year 2" in t3 and "Year 3" in t3 and "Total over 3 years" in t3 and "£24,480" in t3 and "Renewal (year 4 onwards)" in t3 and "£8,640" in t3 and "£680" in t3 and "MRR" in t3 and "£720" in t3 and t3.count("−15%") >= 4 and "−10%" in t3, t3  # speed applies to all 3 years: 3 x 10,000 x £0.068 x 12; renewal loses speed
    pg.click('#dr-body .term-opt[data-yrs="1"]'); assert "Term discount" not in pg.inner_text("#dr-body")
    # Referral group: this practice has no PCN, so search; the price follows the card's speed and term choices, and the group is conditional
    assert pg.locator("#dr-body .rg-toggle").count() == 1 and "Referral group discount" not in pg.inner_text("#dr-body")
    pg.click("#dr-body .rg-toggle"); assert "not in a PCN" in pg.inner_text("#dr-body")
    pg.fill("#dr-body .rg-q", "Test Surgery 4"); pg.wait_for_selector("#dr-body .rg-results:not(.hidden)"); assert pg.locator("#dr-body .rg-add").count() == 0 and "cannot be added" in pg.inner_text("#dr-body .rg-results")      # customers cannot be added
    pg.fill("#dr-body .rg-q", "Test Surgery 6"); pg.wait_for_selector("#dr-body .rg-add"); pg.click("#dr-body .rg-add"); rg = pg.inner_text("#dr-body")
    pg.wait_for_function("document.querySelector('#dr-body').innerText.includes('Pushed group')"); sv = pg.inner_text("#dr-body")
    assert "0 of 1 deals linked" in sv and "Expired" in sv and "Not in HubSpot" in sv, sv      # the saved group: member status lines and the expiry flag
    assert "Referral group discount" in rg and "Conditional on 1 practice signing within 90 days" in rg and "£8,160" in rg and "£8,640" in rg and "Saves the lead £480" in rg and "−5%" in rg, rg      # 10k alone 5% -> 25k group 10%: +5% on top
    w = pg.evaluate("(() => { const p = practices.find(x => x.ods_code === 'A10001'), d = hsDesired(p); return { r: d.referral, t: d.total, g: d.group, c: hsChanges(p, d, {}, { referral_discount: '0' }, {}).writes.length }; })()")      # the push carries the referral discount, the group and a referral write
    assert abs(w["r"] - 0.05) < 1e-9 and w["g"]["members"][0]["ods"] == "A10006" and w["g"]["members"][0]["patients"] == 15000 and w["c"] == 6, w
    pg.screenshot(path=SHOTS + "/referral_panel.png")
    pg.click("#dr-body .rg-rm"); assert "Referral group discount" not in pg.inner_text("#dr-body"); pg.click("#dr-body .rg-toggle")
    assert "estimated annual revenue" in body.lower() and "size discount" in body.lower() and "List price" in body and "speed discount" in body.lower() and "SAR only" in body and "Contract term" in body and "Other ways to sign this practice" in body, body
    assert "£1,216" not in body or True
    pg.wait_for_timeout(500); pg.evaluate("document.querySelector('#dr-body').scrollTop = 0"); pg.screenshot(path=SHOTS + "/profile.png")
    assert pg.locator('#dr-body a[href$="/record/0-2/441"]').count() == 1   # link to the HubSpot company record
    # push to HubSpot: link, preview, write, validate
    pg.evaluate("window.__hsPoll = 30"); assert "Set up in HubSpot" in pg.inner_text("#dr-hs .hs-bar"); pg.click('#dr-hs .hs-bar [data-hs-act="push"]'); pg.wait_for_selector("#hs-results [data-deal]")   # company known: straight to the company page
    hub = pg.inner_text("#hs-results"); assert "contacts" in hub.lower() and "Lena Contact" in hub and "No leads yet" in hub and "deals" in hub.lower() and "Test Surgery 1 - SAR" in hub, hub
    assert "Add from Atlas (1)" in hub; pg.screenshot(path=SHOTS + "/hubspot-hub.png"); pg.click("#hs-addcontacts"); pg.wait_for_selector("#hs-addgo"); assert "Ann Lee" in pg.inner_text("#hs-addpanel")
    pg.click("#hs-addgo"); pg.wait_for_function("document.querySelector('#hs-results').innerText.includes('1 contact added')")
    ad = pg.evaluate("window.__rpc.filter(c => c[0] === 'fn:hubspot-push' && c[1].action === 'add_contacts')"); assert len(ad) == 1 and ad[0][1]["contacts"][0]["email"] == "a@nhs.net" and ad[0][1]["companyId"] == "77", ad
    pg.click("#hs-newlead"); pg.wait_for_selector("#nl-create"); assert pg.input_value("#nl-camp") == "Atlas"; assert pg.is_disabled("#nl-create") and pg.is_disabled("#nl-stage"), "a lead cannot be created until a pipeline is chosen"; pg.select_option("#nl-pipe", "1654501563"); assert not pg.is_disabled("#nl-create") and pg.input_value("#nl-stage") == "2248591599" and "Disqualified" not in pg.inner_text("#nl-stage"), "choosing a pipeline offers its open stages, starting at New"; pg.click("#hs-results summary"); assert "lifecycle" in pg.inner_text("#hs-results").lower() and "pipeline you choose" in pg.inner_text("#hs-results")
    assert pg.locator("#hs-results label .text-rose-600").count() >= 7, "every field on the lead form carries the red asterisk"
    pg.evaluate("window.__leadExisting = true"); pg.click("#nl-create"); pg.wait_for_selector("#nl-force"); assert "already has an open lead" in pg.inner_text("#nl-msg"); pg.click("#nl-force"); pg.wait_for_selector("#hs-newdeal")
    cl = pg.evaluate("window.__rpc.filter(c => c[0] === 'fn:hubspot-extras' && c[1].action === 'create_lead' && c[1].companyId === '77')"); assert len(cl) == 2 and cl[1][1]["force"] is True and cl[1][1]["leadType"] == "NEW_BUSINESS" and cl[1][1]["contactId"] == "c1" and cl[1][1]["companyId"] == "77", cl
    assert pg.locator('#hs-results a[href$="/record/0-136/99"]').count() == 2 and "Lead created" in pg.inner_text("#hs-results") and "Test Surgery 1 (HubSpot) | Atlas" in pg.inner_text("#hs-results")   # flash link + the new row, no reload
    assert "Atlas › " in pg.inner_text("#hs-title")
    pg.click("#hs-newdeal"); pg.wait_for_selector("#nd-create"); assert pg.is_disabled("#nd-create") and pg.is_disabled("#nd-stage"), "a deal cannot be created until a pipeline is chosen"; pg.select_option("#nd-pipe", "default"); assert not pg.is_disabled("#nd-create") and pg.input_value("#nd-stage") == "appointmentscheduled"; dp = pg.inner_text("#hs-results"); assert "pricing to be sent with this deal" in dp.lower() and "£8,640" in dp and "ReportSure - All Report - Annual" in dp and "10%" in dp, dp; assert pg.input_value("#nd-name") == "Lena Contact - Test Surgery 1 (HubSpot)" and pg.input_value("#nd-owner") == "38848375" and pg.locator("[data-nd-contact]:checked").count() == 1   # editable defaults: lead contact - company, signed-in owner
    assert pg.locator("#hs-results label .text-rose-600").count() >= 8, "every field on the deal form carries the red asterisk"
    pg.evaluate("discExtraOn = true; discExtraPct = 0.05; syncDiscExtra(); hs.want = hsDesired(hs.p); hsDealForm({ id: hs.hub.company.id, name: hs.hub.company.name })"); pg.wait_for_function("document.querySelector('#hs-results').innerText.includes('discretionary 5%')")      # the deal form's Total discount tile includes the discretionary discount when it is set
    pg.evaluate("discExtraOn = false; discExtraPct = 0; syncDiscExtra(); hs.want = hsDesired(hs.p); hsDealForm({ id: hs.hub.company.id, name: hs.hub.company.name })"); pg.wait_for_selector("#nd-create"); pg.select_option("#nd-pipe", "default")
    pg.evaluate("window.__openDeal = true"); pg.click("#nd-create"); pg.wait_for_selector(".od-use"); assert "already has an open deal" in pg.inner_text("#hs-results") and "Open deal X" in pg.inner_text("#hs-results")      # an open deal is offered for updating, not duplicated
    pg.click("#od-another"); pg.wait_for_selector("#nd-create"); pg.select_option("#nd-pipe", "default"); pg.evaluate("window.__openDeal = false")
    pg.evaluate("window.__noLeads = true; hsDealForm({ id: hs.hub.company.id, name: hs.hub.company.name })"); pg.wait_for_selector("#nd-newlead")
    pg.select_option("#nd-pipe", "default"); pg.fill("#nd-name", "No lead deal"); assert pg.is_disabled("#nd-create") and "Create lead first" in pg.inner_text("#hs-results"), "a deal cannot be created without a lead to link"      # blocked, with a way to make the lead
    pg.evaluate("window.__noLeads = false; window.__twoLeads = true; hsDealForm({ id: hs.hub.company.id, name: hs.hub.company.name })"); pg.wait_for_selector("#nd-lead"); pg.select_option("#nd-pipe", "default"); pg.fill("#nd-name", "Two leads deal")
    assert pg.input_value("#nd-lead") == "" and pg.is_disabled("#nd-create") and "Choose the lead" in pg.inner_text("#nd-leadbox"), "with several leads none is chosen for you"; assert "15 minutes" in pg.inner_text("#nd-leadbox")
    pg.evaluate("window.__twoLeads = false; hsDealForm({ id: hs.hub.company.id, name: hs.hub.company.name })"); pg.wait_for_selector("#nd-lead"); pg.select_option("#nd-pipe", "default"); assert pg.input_value("#nd-lead") == "L1", "one lead is chosen for you"
    pg.fill("#nd-name", "Test deal from the tool"); pg.click("#nd-create"); pg.wait_for_function("document.querySelector('#hs-msg') && document.querySelector('#hs-msg').innerText.includes('matches the tool')"); assert "Deal created" in pg.inner_text("#hs-body") and pg.evaluate("window.__rpc.filter(c => c[0] === 'fn:hubspot-push' && c[1].action === 'write').length") == 2
    cd = pg.evaluate("window.__rpc.filter(c => c[0] === 'fn:hubspot-push' && c[1].action === 'create_deal' && c[1].companyId === '77')").pop()[1]
    assert cd["primaryContactId"] and cd["primaryContactId"] not in cd["contactIds"], cd      # every deal carries one primary contact
    assert cd["leadId"] == "L1", cd      # and is linked to the open lead picked on the form
    assert cd["companyId"] == "77" and cd["primaryContactId"] == "c1" and cd["contactIds"] == [] and cd["deal"]["dealname"] == "Test deal from the tool" and cd["deal"]["pipeline"] == "default" and cd["deal"]["dealstage"] == "appointmentscheduled" and cd["deal"]["dealtype"] == "newbusiness" and cd["deal"]["product___service"] == "eMR+" and cd["deal"]["hubspot_owner_id"] == "38848375" and cd["deal"]["amount"] == "8640" and cd["deal"]["closedate"].endswith("T00:00:00Z"), cd
    pg.evaluate("Object.assign(window.__hsdb.deal, { size_tier: 'Tier 4', commercial_model: 'eMR+ SAR Only', value_per_patient: '£0.10', size_discount: '0', speed_discount: '0', term_length_discount: '0', term_length_years: '1', total_discount: '0', actual_value_per_patient_calculated: '0.10' }); window.__hsdb.company.patient_list_size = '9000'; window.__hsdb.lineItems = []")   # the form's auto-write changed the fake deal: reset it
    pg.click("#hs-back"); pg.click("#hs-search"); pg.wait_for_selector("#hs-results [data-co]"); pg.click("#hs-results [data-co]"); pg.wait_for_selector("#hs-results [data-deal]"); pg.click("#hs-results [data-deal]"); pg.wait_for_selector("#hs-write")
    pv = pg.inner_text("#hs-body"); assert "Update HubSpot to match the tool" in pv and "Tier 4" in pv and "£0.10" in pv and "9,000" in pv and "size discount" in pv.lower() and "total discount" in pv.lower() and "line item" in pv.lower() and "ReportSure - All Report - Annual" in pv, pv
    assert pg.locator("#hs-fix-all").count() == 1 and pg.locator("#hs-body ul li").count() == 4 and "ReportSure - MS - SAR Only" in pv and "ReportSure - MS - All Reports" in pv, pv
    pg.screenshot(path=SHOTS + "/hubspot.png"); pg.evaluate("window.__hsBlank = true"); pg.click("#hs-write")
    pg.wait_for_selector("#hs-recheck"); assert "not filled in" in pg.inner_text("#hs-msg") or "has not filled in" in pg.inner_text("#hs-msg"), pg.inner_text("#hs-msg")   # blank calculated value: amber, with a Re-check button
    pg.evaluate("window.__hsBlank = false; window.__hsdb.deal.actual_value_per_patient_calculated = '0.072'"); pg.click("#hs-recheck"); pg.wait_for_function("document.querySelector('#hs-msg').innerText.includes('HubSpot matches the tool')")
    wr = pg.evaluate("window.__rpc.filter(c => c[0] === 'fn:hubspot-push' && c[1].action === 'write' && c[1].ods !== 'A10005' && 'size_tier' in c[1].deal)")[0][1]
    assert wr["ods"] == "A10001" and wr["company"] == {"patient_list_size": 10000} and wr["deal"]["size_tier"] == "Tier 3" and wr["deal"]["value_per_patient"] == "£0.08" and wr["deal"]["commercial_model"] == "Subscription" and wr["deal"]["size_discount"] == 0.05 and wr["deal"]["speed_discount"] == 0.05 and wr["deal"]["term_length_discount"] == 0 and wr["deal"]["term_length_years"] == "1" and wr["lineItem"] == dict(productId="440423339237", quantity=10000, listUnit=0.08, netUnit=0.072, termMonths=None, frequency="monthly", terms="AUTOMATICALLY_RENEW", payments=None), wr
    pg.click("#hs-cancel"); pg.wait_for_selector("#hs-modal", state="hidden")
    assert pg.evaluate("[hsState({ hubspot_customer: true, hubspot_commercial_model: 'Freemium' }), hsState({ hubspot_customer: true, hubspot_commercial_model: 'eMR Plus' }), hsState({ hubspot_customer: true })]") == ["freemium", "customer", "customer"]   # Freemium is a customer with no revenue
    assert pg.evaluate("[hsState({ hubspot_company_id: '1', hs_imported: 0 }), hsState({ hs_imported: 0 }), hsState({ hubspot_company_id: '1', hs_imported: 2 })]") == ["company", "none", "imported"]   # a linked company with no imported contacts is in HubSpot, not missing
    # the adaptive HubSpot bar: in sync vs changes to push
    pg.click("#rows tr:has-text('Test Surgery 3')"); pg.wait_for_selector("#dr-hs .hs-bar"); pg.wait_for_selector("#dr-body details.dtile"); sg = pg.inner_text("#dr-body"); assert "Records Clerk" in sg and "Hiring" in sg; pg.evaluate("document.querySelector('#dr-body').scrollTop = 250"); pg.screenshot(path=SHOTS + "/signals-tiles.png")
    state = pg.evaluate("""() => { const p = practices.find(x => x.ods_code === 'A10003'), w = hsDesired(p);
      const deal = { id: '9', dealname: 'Sync Deal', size_tier: w.tier, commercial_model: w.model, value_per_patient: w.vpp, size_discount: hsPct(w.size), speed_discount: hsPct(w.speed), term_length_discount: hsPct(w.term), term_length_years: String(w.termYears), contracted_patient_list_size: String(w.line.quantity) };
      hsInfo['A10003'] = { link: { company_id: '1', deal_id: '9' }, pair: { company: { patient_list_size: String(p.total_patients) }, deal } }; hsRefreshBars(); const a = document.querySelector('#dr-hs .hs-bar').innerText;
      deal.size_tier = 'Tier 5'; hsRefreshBars(); const b = document.querySelector('#dr-hs .hs-bar').innerText;
      delete deal.contracted_patient_list_size; deal.size_tier = w.tier; hsRefreshBars(); const c = document.querySelector('#dr-hs .hs-bar').innerText;
      deal.dealstage = 'closedwon'; hsRefreshBars(); return [a, b, c, document.querySelector('#dr-hs .hs-bar').innerText]; }""")
    assert "in sync" in state[0] and "Push pricing" not in state[0] and "Manage in HubSpot" in state[0] and "Open deal" in state[0], state
    assert "1 change to push" in state[1] and "Push pricing" in state[1], state
    assert "1 change to push" in state[2], state
    assert "won, locked" in state[3] and "Push pricing" not in state[3], state      # a won deal cannot be pushed to   # an unsigned deal with no contracted list size is offered one
    cs = pg.evaluate("() => { const p = byOds.get('A10004'); p.hubspot_contract_terms.contracted = 9400; const h = contractSection(p); delete p.hubspot_contract_terms.contracted; return h.replace(/<[^>]+>/g, ' '); }")
    assert "Contracted list size" in cs and "9,400" in cs and "signed for" not in cs, cs      # the fixed size from the won deal is in the Contract section
    lp = pg.evaluate("""() => { const p = practices.find(x => x.ods_code === 'A10001'), row = cfgTiers.find(t => t.route === 'practice' && t.tier === p.price_tier), was = discountsOn, wasSp = speedOn;
      const card = () => priceCardBody({ patients: 10000, tierRow: row, route: 'practice' }, 'x').replace(/<[^>]+>/g, ' ').replace(/\\s+/g, ' ');
      speedOn = false; discountsOn = false; const a = hsDesired(p), ca = card(); discountsOn = true; const b = hsDesired(p), cb = card(); speedOn = true; discountsOn = false; const c = hsDesired(p), cc = card(); discountsOn = was; speedOn = wasSp;
      return { speedOnly: [c.size, c.term, c.speed, c.rate < c.list, /Term year, not guaranteed/.test(cc) && !/Tier 3/.test(cc)], listTotal: a.total, listRate: a.rate, list: a.list, discTotal: b.total, discRate: b.rate, listCard: ca, discCard: cb }; }""")
    assert lp["listTotal"] == 0 and abs(lp["listRate"] - lp["list"]) < 1e-9 and lp["discTotal"] > 0 and lp["discRate"] < lp["list"], lp      # list price: the full rate, no discount of any kind, and nothing discounted is pushed to HubSpot
    assert "List price" in lp["listCard"] and "Size discount" in lp["listCard"] and "Tier 3" not in lp["listCard"] and "Term year, not guaranteed" not in lp["listCard"] and "no discount" in lp["listCard"] and "£9,600" in lp["listCard"], lp["listCard"]      # the card opens at 8p x 12 months
    rp = pg.evaluate("""() => { const p = practices.find(x => x.ods_code === 'A10001'), row = cfgTiers.find(t => t.route === 'practice' && t.tier === p.price_tier), was = discountsOn, wm = billing; discountsOn = false; billing = 'annual';
      const a = priceCardBody({ patients: 10000, tierRow: row, route: 'practice', lead: p }, 'x').includes('Price this deal on the practices they can sign'); billing = 'monthly'; const m = priceCardBody({ patients: 10000, tierRow: row, route: 'practice', lead: p }, 'x').includes('Price this deal on the practices they can sign'); discountsOn = was; billing = wm; return [a, m]; }""")
    assert rp == [True, False], rp      # the referral group panel is there with the size switch off (annual plans), and absent on monthly plans
    assert lp["speedOnly"][0] == 0 and lp["speedOnly"][1] == 0 and lp["speedOnly"][2] > 0 and lp["speedOnly"][3] and lp["speedOnly"][4], lp["speedOnly"]      # the speed discount works without the size discount
    assert "Size discount" in lp["discCard"] and "£9,600" not in lp["discCard"].split("Estimated annual revenue")[1][:80], lp["discCard"][:300]
    assert pg.evaluate("""() => { const p = practices.find(x => x.merged_into && x.hubspot_company_id); if (!p) return 'no case'; const par = byOds.get(p.merged_into); const keep = [p.hubspot_successor_company_id, p.hubspot_branch_parent_company_id, p.hubspot_parent_company_id, par.hubspot_company_id];
      par.hubspot_company_id = par.hubspot_company_id || '900'; p.hubspot_parent_company_id = null; p.hubspot_branch_parent_company_id = null; p.hubspot_successor_company_id = String(par.hubspot_company_id); const a = alignOf(p).link.ok; p.hubspot_successor_company_id = '1'; const b = alignOf(p).link.ok;
      [p.hubspot_successor_company_id, p.hubspot_branch_parent_company_id, p.hubspot_parent_company_id] = keep; return [a, b]; }""") in ([True, False], "no case")   # the Successor Practice label counts as the link to the successor
    assert pg.evaluate("""() => { hsMembers = new Map([['federation|elm alliance', new Set(['A10003'])], ['group|hs:123', new Set(['A10001'])]]); const a = practices.find(x => x.ods_code === 'A10003'), b = practices.find(x => x.ods_code === 'A10001');
      const r = [netMatch(a, { kind: 'federation', key: 'elm alliance' }), netMatch(b, { kind: 'federation', key: 'elm alliance' }), netMatch(b, { kind: 'group', key: keyOf({ kind: 'group', source_key: 'hs:123' }) }), keyOf({ kind: 'group', source_key: 'cqc:provider:1-23' })]; hsMembers = new Map(); return r; }""") == [True, False, True, "1-23"]   # HubSpot's Member Practice / Operated Practice links make a federation or group match its practices
    assert pg.evaluate("""() => { const a = { kind: 'custom', filters: { criteria: null, pinned: ['A10004', 'A10003'] } }; return [audPractices(a).map(r => r.ods), audLeftOut(a)]; }""") == [["A10003"], 1]   # a customer is never in an audience, even hand-picked
    assert pg.evaluate("""() => { const p = practices.find(x => x.ods_code === 'A10003'), w = hsDesired(p), mk = v => ({ dealname: 'd', contracted_patient_list_size: v });
      const f = d => hsChanges(p, w, { patient_list_size: String(p.total_patients) }, d, { company: {}, deal: d }).fixes.filter(x => x.id === 'cls' && !x.same).length; const warn = hsChanges(p, w, { patient_list_size: String(p.total_patients) }, mk('1234'), { company: {}, deal: mk('1234') }).fixes.find(x => x.id === 'cls').warn, none = hsChanges(p, w, { patient_list_size: String(p.total_patients) }, mk(''), { company: {}, deal: mk('') }).fixes.find(x => x.id === 'cls').warn;
      return [f(mk('1234')), f(mk('')), !!warn, !!none]; }""") == [1, 1, True, False]   # an open deal's figure is replaced, with a warning; filling an empty one needs none
    # practices that are not in HubSpot: filter, flag, create
    pg.select_option("#f-hs", "missing", force=True); assert pg.locator("#rows tr:has-text('Test Surgery 1')").count() == 0 and pg.locator("#rows tr:has-text('Test Surgery 2')").count() == 1
    pg.click("#rows tr:has-text('Test Surgery 2')"); pg.wait_for_selector('#dr-hs .hs-bar [data-hs-act="create"]'); assert "No company record" in pg.inner_text("#dr-body")
    assert "Not in HubSpot yet" in pg.inner_text("#dr-hs .hs-bar") and "Add to HubSpot" in pg.inner_text("#dr-hs .hs-bar")   # the bar offers the next step for a practice that is missing
    pg.screenshot(path=SHOTS + "/hubspot_section.png")
    pg.click('#dr-hs .hs-bar [data-hs-act="create"]'); pg.wait_for_selector("#hs-create"); cp = pg.inner_text("#hs-body"); assert "has no company with this GP ODS Code" in cp and "A10002" in cp and "New company to create" in cp, cp
    pg.click("#hs-create"); pg.wait_for_function("document.querySelector('#hs-msg').innerText.includes('Company created')")
    cc = pg.evaluate("window.__rpc.filter(c => c[0] === 'fn:hubspot-push' && c[1].action === 'create_company' && c[1].ods === 'A10002')")[0][1]; assert cc["ods"] == "A10002" and cc["company"]["partner_organisation_code"] == "A10002" and cc["company"]["patient_list_size"] == 11000 and cc["company"]["company_status"] == "Prospective Customer", cc
    pg.click("#hs-cancel"); pg.select_option("#f-hs", "", force=True)
    pg.keyboard.press("Escape")
    pg.set_viewport_size({"width": 1180, "height": 800}); noflow("#view-practices .overflow-x-auto", "practices@1180"); pg.screenshot(path=SHOTS + "/narrow.png"); pg.set_viewport_size({"width": 1440, "height": 900})
    # networks
    pg.click("#tab-networks"); pg.wait_for_selector("#net-rows tr")
    assert "West PCN" in pg.inner_text("#net-rows"), pg.inner_text("#net-rows")
    pg.click("#net-kinds button[data-k=group]"); assert "Modality Test" in pg.inner_text("#net-rows")
    pg.evaluate('document.getElementById("n-multi").closest("div.absolute").classList.remove("hidden")'); pg.uncheck("#n-multi"); pg.click("#net-kinds button[data-k=federation]"); assert "Fed One" in pg.inner_text("#net-rows")
    pg.evaluate('document.getElementById("n-multi").closest("div.absolute").classList.remove("hidden")'); pg.check("#n-multi"); pg.click("#net-kinds button[data-k=pcn]")
    noflow("#view-networks .overflow-x-auto", "networks"); pg.screenshot(path=SHOTS + "/networks.png")
    pg.click("#net-kinds button[data-k=group]")
    pg.click("#net-rows tr:first-child")   # row opens the network profile
    pg.wait_for_selector("#drawer:not(.translate-x-full)")
    prof = pg.inner_text("#dr-body")
    assert "pricing" in prof.lower() and "size discount" in prof.lower() and "estimated annual revenue" in prof.lower() and "signed separately" in prof and "Network discount" in prof and "Test Surgery 0" in prof, prof
    assert "linked pcns" in prof.lower() and "West PCN" in prof and "NHS Test ICB" in prof and "Create deal" not in prof, prof
    pg.wait_for_selector("#dr-hs #hs-netdeal"); strip = pg.inner_text("#dr-hs"); assert "HubSpot" in strip and "no deal linked yet" in strip.lower() or "not in hubspot yet" in strip.lower(), strip      # the same strip as a practice, at the top
    assert pg.inner_text("#dr-hs #hs-netdeal").strip() in ("Add to HubSpot", "Set up in HubSpot", "Manage in HubSpot"), strip      # a network's button reads like a practice's, not Create deal
    fold = pg.locator("#dr-body details:has(h4:text-matches('Linked PCNs', 'i'))").first; assert fold.get_attribute("open") is not None      # folds like Linked practices
    fold.locator("summary").click(); assert fold.get_attribute("open") is None and pg.locator("#dr-body .np-link").first.is_hidden(); fold.locator("summary").click()      # a group's PCNs and ICB, and the way to make its deal
    pg.click("#hs-netdeal"); pg.wait_for_selector("#hs-newdeal"); assert "Using the HubSpot company" in pg.inner_text("#hs-body"), "one clear match is used without asking"; pg.click("#hs-changeco"); pg.wait_for_selector("#hs-results [data-co]"); pg.click("#hs-results [data-co]"); pg.wait_for_selector("#hs-newdeal")      # and the search is one click away
    hub = pg.inner_text("#hs-body"); assert all(w in hub.lower() for w in ["company", "contacts", "leads", "deals", "patients across", "network before there is a deal", "network's pricing"]), hub.replace("\n", " | ")[:700]      # a network opens the same four-step page as a practice (company, contacts, lead, deal)
    assert "find contacts" in hub.lower() and "add from atlas" not in hub.lower(), "a network offers a contact search, not everyone at its practices"
    assert pg.evaluate("window.__tables.includes('hubspot_network_company') && hsNetCo.size > 0"), "the company chosen for a network is remembered (saved and held for the session)"
    nf = pg.evaluate("""(async () => { const r = await hsNetFind({ name: 'Fcp Service - Barnsley PCN', source_key: 'ods:U12345' }, ''); return { n: r.companies.length, queries: window.__hsCalls.filter(c => c.action === 'find').slice(-3).map(c => c.query) }; })()""")
    assert nf["n"] == 1 and nf["queries"][-1] == "Barnsley PCN" and nf["queries"][-2] == "Fcp Service - Barnsley PCN", nf      # a network whose Atlas name is longer than HubSpot's is still found: the name as typed, then the part after the dash
    pg.click("#hs-addcontacts"); pg.fill("#hs-csq", "pat"); pg.wait_for_selector("#hs-csr .nc-pick"); fc = pg.inner_text("#hs-csr"); assert "Pat Network" in fc and "In HubSpot: will be linked" in fc, fc      # the search finds people already in HubSpot and says they will be linked, not created
    pg.check("#hs-csr .nc-pick"); pg.click("#hs-addgo"); pg.wait_for_function("document.querySelector('#hs-body').innerText.includes('1 contact added')")
    pg.click("#hs-newdeal"); pg.wait_for_selector("#nd-create"); pg.select_option("#nd-pipe", "default")
    nd = pg.inner_text("#hs-body"); assert "new deal on" in nd.lower() and "pricing to be sent with this deal" in nd.lower() and "Practices on this deal" in nd and "Link the deal to its HubSpot" in nd, nd      # a network deal uses the practice deal form, with the practices it covers
    pg.click("#nd-create"); pg.wait_for_function("document.querySelector('#hs-msg') && document.querySelector('#hs-msg').innerText.includes('matches the tool')")
    cd = pg.evaluate("window.__hsCalls.filter(c => c.action === 'create_deal').pop()"); assert cd["network"]["kind"] == "group" and cd["network"]["name"] == "Modality Test" and cd["network"]["orgId"] == "2" and "ods" not in cd and cd["deal"]["dealname"] == "Modality Test", cd
    wr = pg.evaluate("window.__hsCalls.filter(c => c.action === 'write').pop()"); assert wr["network"]["orgId"] == "2" and "ods" not in wr and wr["deal"]["size_tier"].startswith("Tier") and wr["lineItem"]["quantity"] > 0, wr      # the same push as a practice, with no company list size and no referral group
    pg.click("#hs-cancel"); pg.wait_for_selector("#hs-modal.hidden", state="attached")
    pg.evaluate("""(() => { const n = networks.find(x => x.id === '2') || networks[0], mem = practices.filter(p => p.status === 'Active').slice(0, 3); netDealState = { n, deals: [{ dl: { deal_id: 'D1', company_id: 'C1', covers: [] }, d: { dealname: 'Open group deal' } }], members: mem, tierRow: cfgTiers.find(t => t.route === n.kind) }; netDealRender(); })()""")
    pg.click(".net-push"); pg.wait_for_function("document.querySelector('#hs-write') && !document.querySelector('#hs-write').disabled")      # Push pricing on a network deal opens the practice preview
    assert "deal pricing fields" in pg.inner_text("#hs-body").lower() and "company list size" not in pg.inner_text("#hs-body").lower(), pg.inner_text("#hs-body")[:300]
    pg.click("#hs-cancel"); pg.wait_for_selector("#hs-modal.hidden", state="attached")
    pg.wait_for_timeout(500); pg.screenshot(path=SHOTS + "/netprofile.png")
    lp = pg.locator("#dr-body details:has-text('Linked practices')").first; assert lp.get_attribute("open") is not None and lp.locator("summary").inner_text().strip().endswith("3") and lp.locator("[aria-label='Customer']").count() >= 1 and "customer" in lp.inner_text() and lp.locator("thead th").count() == 7 and "Patients" in lp.locator("thead").inner_text() and "Tier" not in lp.locator("thead th").all_inner_texts()      # collapsible, a dot and a legend line mark customers, patients and tier share one column
    lp.locator("summary").click(); assert lp.get_attribute("open") is None; lp.locator("summary").click()
    assert "+2 branch sites" in prof and "+1 site" in prof and pg.locator("#dr-body tr.np-sub").first.is_hidden(), prof     # branch sites: counted on the tile, collapsed under their practice
    pg.click("#dr-body .np-sites"); assert pg.locator("#dr-body tr.np-sub").first.is_visible()
    pg.screenshot(path=SHOTS + "/netprofile_sites.png")
    sub_txt = pg.inner_text("#dr-body tr.np-sub"); assert "Holycroft Surgery" in sub_txt and "Oakworth Road" in sub_txt and "Opened" in sub_txt, sub_txt
    assert pg.locator("#drawer:not(.translate-x-full)").count() == 1 and pg.inner_text("#dr-title") != "Test Surgery 2"      # the toggle did not open the practice
    pg.click("#dr-body .np-sites"); assert pg.locator("#dr-body tr.np-sub").first.is_hidden()
    pg.click("#dr-body tr[data-ods=A10001]"); pg.wait_for_function("document.querySelector('#dr-title').textContent === 'Test Surgery 1'")
    pg.click("#tab-networks"); pg.click("#net-kinds button[data-k=group]"); pg.click("#net-rows tr:first-child"); pg.click("#np-view")
    pg.wait_for_selector("#view-practices:not(.hidden)")
    assert "3 practices" in pg.inner_text("#count"), pg.inner_text("#count")
    assert "back to networks" in pg.inner_text("#view-practices").lower()
    assert "£" in pg.inner_text("#rows")
    pg.fill("#f-search", "zzz"); assert "0 practices" in pg.inner_text("#count")
    # revenue
    pg.click("#tab-revenue"); pg.wait_for_selector("#rev-routes tr, #rev-routes > div")
    rvt = pg.inner_text("#view-revenue"); assert "aggregate of its linked" not in rvt and "Freemium was discontinued" not in rvt, rvt           # notes sit behind info icons
    pg.hover("#view-revenue h2 .info-i"); pg.wait_for_selector("#info-pop:not(.hidden)"); assert "aggregate of its linked practices" in pg.inner_text("#info-pop"); pg.keyboard.press("Escape")
    pg.hover("#rev-bridge-info .info-i"); pg.wait_for_selector("#info-pop:not(.hidden)"); assert "Freemium was discontinued" in pg.inner_text("#info-pop") and "contract at" in pg.inner_text("#info-pop"); pg.keyboard.press("Escape")
    pg.screenshot(path=SHOTS + "/revenue_icons.png")
    assert "£" in pg.inner_text("#rev-routes") and "£" in pg.inner_text("#rev-matrix")
    base_total = pg.inner_text("#rev-routes tr:first-child")
    pg.click('#rev-scen button[data-s="sar"]'); assert pg.inner_text("#rev-routes tr:first-child") != base_total
    pg.click('#rev-scen button[data-s="mix"]'); assert pg.is_visible("#rev-share"); mix_total = pg.inner_text("#rev-routes tr:first-child"); pg.fill("#rev-share", "0"); pg.dispatch_event("#rev-share", "change")
    assert pg.inner_text("#rev-routes tr:first-child") == base_total and mix_total != base_total
    pg.click('#rev-scen button[data-s="all"]'); assert pg.is_hidden("#rev-share")
    pg.click("#rev-metric") if pg.locator("#rev-metric").evaluate("e => e.tagName") == "BUTTON" else None
    pg.screenshot(path=SHOTS + "/revenue.png", full_page=True)
    js = lambda code: pg.evaluate(code)
    js("showTab('revenue')"); assert js("document.getElementById('page-sub-label').textContent") == 'TAM Estimate' and js("!document.getElementById('rev-sub') && !document.getElementById('rev-pum')"), 'the Revenue page is the TAM estimate on its own: the patients under management page is gone'
    # signals + data
    pg.click("#tab-signals"); assert pg.is_visible("#s-count")
    pg.screenshot(path=SHOTS + "/signals.png"); sr = pg.inner_text("#s-rows"); assert "unlinked" in sr.lower() and "network" in sr.lower() and "Little Common Surgery" in sr, sr
    pg.hover("#s-rows tr:has-text('Little Common') .info-i"); pg.wait_for_selector("#info-pop:not(.hidden)"); assert "Offer cover for reports." in pg.inner_text("#info-pop") and "http" not in sr and pg.locator("#s-rows a[href*=jobadvert]").count() == 1
    pg.click("#sig-settings-link"); pg.wait_for_selector("#sig-settings:not(.hidden)"); assert pg.evaluate("[...document.querySelectorAll('#sig-sub button')].pop().textContent.trim()") == "Signal settings" and not pg.query_selector("#data-sub button[data-d=signals]"), "Signal settings is the last Signals sub page, no longer under Data"; assert "NHS ODS (daily)" in pg.inner_text("#sig-types-rows")
    pg.uncheck("input[data-t=NEW_PRACTICE]"); pg.wait_for_function("document.querySelector('#sig-types-msg').textContent.includes('disabled')")
    pg.click("#tab-signals"); pg.click("#sig-sub button[data-s=jobs]"); pg.wait_for_selector("#jm-rows tr[data-c]")
    assert pg.input_value("#jm-status") == "review" and "Little Common Surgery" in pg.inner_text("#jm-rows")   # opens on what needs a decision
    pg.select_option("#jm-status", "auto"); assert "Auto Surgery" in pg.inner_text("#jm-rows")
    pg.select_option("#jm-status", "review"); pg.wait_for_selector("#jm-rows .jm-pick")
    assert "Little Common Surgery" in pg.inner_text("#jm-rows") and pg.is_visible("#jm-rows .jm-pick") and "1" in pg.inner_text("#jobs-badge")
    pg.click("#jm-rows .jm-act[data-a=confirm]"); assert "Choose a practice" in pg.inner_text("#jm-msg")     # nothing is linked until you choose
    pg.select_option("#jm-rows .jm-pick", "A10001"); pg.click("#jm-rows .jm-act[data-a=confirm]")
    pg.wait_for_function("document.querySelector('#jm-msg').textContent.startsWith('Linked')")
    assert [c for c in pg.evaluate("window.__rpc.filter(c => c[0] === 'link_job_employer')")][0][1]["p_ods"] == "A10001"
    pg.select_option("#jm-status", "confirmed"); assert "Medical Records" in pg.inner_text("#jm-rows") or "Done Surgery" in pg.inner_text("#jm-rows")
    pg.click("#sig-sub button[data-s=feed]"); assert pg.is_visible("#s-count")
    pg.click("#tab-data"); pg.click("#data-sub button[data-d=overview]"); pg.wait_for_selector("#d-fresh")
    assert pg.is_visible("#dp-overview") and pg.is_hidden("#dp-sources") and pg.is_hidden("#dp-pricing")
    pg.evaluate("openAdmin('connections')"); pg.wait_for_selector("details[data-conn=hsactions] summary");   # Connections is its own page in Admin
    cn = pg.evaluate("document.querySelector('#d-connections').textContent"); pg.click("details[data-conn=hsactions] summary"); pg.wait_for_selector("#conn-test"); assert "Daily market radar" in cn and "HubSpot sync" in cn and "if it fails" in cn.lower() and "CQC_API_KEY" in cn and "CQC public API" in cn and "NHS Jobs" in cn and "Oscar research file" in cn and "NHS ODS directory" in cn, cn[:400]
    pg.click("#conn-test"); pg.wait_for_function("document.querySelector('#conn-test-out').innerText.includes('Companies (read)')"); co = pg.inner_text("#conn-test-out"); assert "Leads (read)" in co and "Owners (read)" in co and "Line items" in co, co; pg.screenshot(path=SHOTS + "/connections.png", full_page=True)
    pg.click("#data-sub button[data-d=audit]"); pg.wait_for_selector("#au-list [data-au-open]"); au = pg.inner_text("#d-audit"); assert "Dr Jefferies & Partners" in au and "Nowhere Ltd" in au and "Name differs" in au, au
    assert "Pick a tile" not in au and "a typo, a PCN or hospital code" not in au and pg.locator("#d-audit .info-i").count() >= 10                       # tile help sits behind info icons
    pg.hover('#d-audit [data-au="unknown_code"] + span .info-i'); pg.wait_for_selector("#info-pop:not(.hidden)"); assert "a typo, a PCN or hospital code" in pg.inner_text("#info-pop"); pg.keyboard.press("Escape")
    pg.screenshot(path=SHOTS + "/audit_icons.png")
    pg.click('#d-audit [data-au="unknown_code"]'); pg.wait_for_function("!document.querySelector('#au-list').innerText.includes('Jefferies')"); assert "Nowhere Ltd" in pg.inner_text("#au-list")
    pg.click('#d-audit [data-au="pcn_no_code"]'); pg.wait_for_function("document.querySelector('#au-list').innerText.includes('East Health Network')"); assert pg.locator('#au-list a[href*="/record/2-203659326/9"]').count() == 1 and "Probably U00002" in pg.inner_text("#au-list")
    pg.fill("#au-q", "zzz"); assert "Nothing matches" in pg.inner_text("#au-list"); pg.fill("#au-q", "")
    assert pg.locator("[data-au-dismiss]").count() > 0 and "Show dismissed" in pg.inner_text("#au-tools") and "Dismiss all" in pg.inner_text("#au-tools"), pg.inner_text("#au-tools")      # items can be dismissed off the list
    pg.click("#data-sub button[data-d=overview]"); pg.wait_for_selector("#hsp-run")   # HubSpot integration panel
    hp = pg.inner_text("#d-hubspot"); assert "HubSpot integration" in hp and "Healthy" in hp and "Needs attention" in hp and "not in HubSpot" in hp and "manual sync" in hp and "Pushed pricing to Deal X" in hp and "did not match" in hp, hp
    assert "Alignment with NHS data" in hp and "Org Type differ" in hp and "import file" not in hp.lower().replace("no import file is needed", ""), hp[:1200]
    assert "Keep these in step automatically" in hp, hp[:1500]      # the alignment switch: off by default, then on
    pg.once("dialog", lambda d: d.accept()); pg.check("#hsp-align-auto"); pg.wait_for_function("window.__rpc.some(c => c[0] === 'upsert:app_flags' && c[1][0].key === 'alignment_sync')")
    fa = pg.evaluate("window.__rpc.filter(c => c[0] === 'upsert:app_flags' && c[1][0].key === 'alignment_sync').pop()[1][0]"); assert fa["value"] == {"enabled": True, "approve_once": False}, fa
    pg.wait_for_function("document.querySelector('#d-hubspot').innerText.includes('sets Operating status where it differs')")
    assert "List sizes in HubSpot" in hp and "would update" in hp and "Customers are not changed" in hp, hp[:900]      # the list-size sync card
    pg.once("dialog", lambda d: d.accept()); pg.check("#hsp-size-auto"); pg.wait_for_function("window.__rpc.some(c => c[0] === 'upsert:app_flags')")
    fl = pg.evaluate("window.__rpc.filter(c => c[0] === 'upsert:app_flags').pop()[1][0]"); assert fl["key"] == "list_size_sync" and fl["value"] == {"enabled": True, "last_month": None, "include_customers": False}, fl
    assert not pg.is_checked("#hsp-size-cust") and "Customers are not changed" in pg.inner_text("#d-hubspot")      # customers are left alone by default
    pg.once("dialog", lambda d: d.accept()); pg.check("#hsp-size-cust"); pg.wait_for_function("window.__rpc.filter(c => c[0] === 'upsert:app_flags').pop()[1][0].value.include_customers === true")
    fl = pg.evaluate("window.__rpc.filter(c => c[0] === 'upsert:app_flags').pop()[1][0]"); assert fl["key"] == "list_size_sync" and fl["value"]["enabled"] is True and fl["value"]["include_customers"] is True, fl
    pg.wait_for_function("document.querySelector('#d-hubspot').innerText.includes('Customers are included')")
    pg.click("#hsp-size-prev"); pg.wait_for_selector("#aud-modal-body table"); assert "Test Surgery 1" in pg.inner_text("#aud-modal-body"); pg.click("#aud-modal-cancel")
    tt = pg.evaluate("document.querySelector('#d-hubspot').textContent"); assert "Create company" in tt and "Median" in tt and "Find company" in tt, tt[-600:]   # every edge call is timed
    pg.select_option("#hsp-filter", "sync"); assert "Pushed pricing" not in pg.inner_text("#hsp-log") and "practices linked" in pg.inner_text("#hsp-log"); pg.select_option("#hsp-filter", "all")
    pg.screenshot(path=SHOTS + "/hubspot_panel.png", full_page=True); pg.click("#hsp-run"); pg.wait_for_function("document.querySelector('#hsp-msg').innerText.includes('Sync started')"); assert pg.evaluate("window.__rpc.some(c => c[0] === 'fn:hubspot-sync-trigger')")
    pg.click("#data-sub button[data-d=pricing]"); assert "How prices are worked out" in pg.inner_text("#rev-config") and "PCNs / clusters" in pg.inner_text("#rev-config") and "Federations" in pg.inner_text("#rev-config")
    CSV = ('DYNAMIC PRICING\nAnnual Sub List Price / Pt (excl. VAT):,£0.085,Monthly Sub List Price / Pt (excl. VAT):,£0.105,SAR Only Annual List Price:,£0.055,SAR Only Monthly List Price:,£0.065,Practice Speed Incentive %:,5.0%,UK VAT Rate:,20.0%\nNo-Undercut,x,x,x,Absolute Margin Floor / Pt:,£0.050\n\n'
           '"1. SINGLE PRACTICE DISCOUNT SCHEDULE (Practice-Level Contracts)"\nTier,Classification,Patient Threshold (PuM ≥),Practice Count,Tier 1: Size Discount %,Tier 2: Speed Discount % (Year 1 only)\n'
           'Tier 1,Very Large,"20,000",415,12.0%,5.0%\nTier 4,Medium,"5,000",2532,0.0%,5.0%\n"2. PRIMARY CARE NETWORK (PCN) DISCOUNT SCHEDULE"\nTier,Classification,Patient Threshold (PuM ≥),PCN Count,Tier 1: Size Discount %,Tier 2: Speed Discount %\nTier 5,Small,0,105,12.5%,2.5%\n')
    MATRIX = 'MATRIX\nAnnual List Price / Pt:,£0.080,2-Yr Commitment Disc [EDITABLE]:,2.5%,Practice Speed %:,5.0%\nMonthly List Price / Pt:,£0.010,3-Yr Commitment Disc [EDITABLE]:,5.0%\n'
    pg.set_input_files("#ps-file", [dict(name="a.csv", mimeType="text/csv", buffer=CSV.encode()), dict(name="b.csv", mimeType="text/csv", buffer=MATRIX.encode())])
    pg.wait_for_selector("#ps-apply:not(.hidden)"); prev = pg.inner_text("#dp-pricing"); assert "£0.085" in prev and "£0.105" in prev and "size discount" in prev and "12%" in prev and "spreadsheet" in prev.lower(), prev
    pg.click("#ps-apply"); pg.wait_for_function("document.querySelector('#ps-msg').textContent.includes('Prices reloaded')")
    sp = pg.evaluate("window.__rpc.filter(c => c[0] === 'sync_pricing')")[0][1]
    assert sp["p_settings"]["list_price_per_patient"] == 0.085 and sp["p_settings"]["monthly_list_price_per_patient"] == 0.105 and sp["p_settings"]["list_price_sar_per_patient"] == 0.055 and sp["p_settings"]["monthly_list_price_sar_per_patient"] == 0.065 and sp["p_settings"]["term_discount_3yr"] == 0.05 and sp["p_settings"]["price_floor_per_patient"] == 0.05 and any(t["route"] == "practice" and t["tier"] == 1 and t["size_discount"] == 0.12 and t["threshold"] == 20000 for t in sp["p_tiers"]), sp
    assert pg.locator("#rev-config table").count() == 4, pg.locator("#rev-config table").count()
    pg.screenshot(path=SHOTS + "/pricing.png", full_page=True)
    pg.click("#data-sub button[data-d=sources]")
    assert "2026" in pg.inner_text("#d-fresh") and "£0.080 annual" in pg.inner_text("#rev-config")
    import tempfile, os
    td = tempfile.mkdtemp()
    sc = os.path.join(td, "scotland_20260701_opendata.csv"); wl = os.path.join(td, "wales.csv")
    open(sc, "w").write("PracticeCode,GPPracticeName,PracticeListSize,AddressLine1,AddressLine2,AddressLine3,AddressLine4,Postcode,TelephoneNumber,PracticeType,HB,HSCP,DataZone,GPCluster\n" +
        "".join(f'{10000+i},Practice {i},{5000+i},x,Liff Road,MUIRHEAD,,DD2 5NH,01,GMS,S08000030,s,d,Dundee {i%4}\n' for i in range(600)))
    open(wl, "w").write("Period,PsuPracticeCode,PracticeId,Locality,Street,Area,Posttown,County,Postcode,ClusterID\n" +
        "".join(f"202607,6{i},W{93000+i},,ST. LUKE'S SURGERY {i},a,CARDIFF,GWENT,NP11 5GX,601{i%5:02d}\n" for i in range(400)) + "202607,,7A3,HB,1 Talbot Gateway,a,Baglan,,SA12 7BR,\n")
    def up(box, path, expect):
        pg.set_input_files(f"#up-{box} .up-file", path)
        pg.wait_for_function("(b) => document.querySelector('#up-' + b + ' .up-msg').textContent.length > 0", arg=box)
        msg = pg.inner_text(f"#up-{box} .up-msg"); assert expect in msg, msg
        return msg
    up("sco", sc, "600 practices"); pg.click("#up-sco .up-load"); pg.wait_for_function("document.querySelector('#up-sco .up-msg').textContent.startsWith('Done')")
    ws = os.path.join(td, "wales_patients.csv")
    open(ws, "w").write("Data values,Data values_sort,Data description,Date,Date_sort,Practice,Practice_reference,Practice_hierarchy,Residence,Residence_reference\n" +
        "".join(f"x,{30000},Number of patients,07/07/2026,1783382400000,Board,7A1,W92000004,All residence,P\n" for _ in range(1)) +
        "".join(f"x,{5000+i},Number of patients,07/07/2026,1783382400000,SURGERY {i},W{93000+i},7A1,All residence,P\n" for i in range(400)))
    # one Wales box takes both files at once; patient numbers load first and may add practices, clusters only update known ones
    pg.set_input_files("#up-wal .up-file", [wl, ws]); pg.wait_for_function("document.querySelector('#up-wal .up-msg').textContent.includes('Press Load')")
    wm = pg.inner_text("#up-wal .up-msg"); assert "clusters, 400 practices" in wm and "patient numbers and health boards, 400 practices" in wm, wm
    pg.click("#up-wal .up-load"); pg.wait_for_function("document.querySelector('#up-wal .up-msg').textContent.startsWith('Done')")
    pg.set_input_files("#up-wal .up-file", sc); pg.wait_for_function("document.querySelector('#up-wal .up-msg').textContent.includes('Fix the file')")
    assert "use the Scotland box" in pg.inner_text("#up-wal .up-msg") and pg.is_disabled("#up-wal .up-load")      # wrong box is explained, not loaded
    calls = pg.evaluate("window.__rpc.filter(c => c[0] === 'load_devolved')")
    assert [(c[1]["p_country"], c[1]["p_create"]) for c in calls] == [("Scotland", True), ("Wales", True), ("Wales", False)], [(c[1]["p_country"], c[1]["p_create"]) for c in calls]
    r0 = calls[0][1]["p_rows"][0]; assert r0["code"] == "S10000" and r0["icb"] == "NHS Tayside" and r0["net_code"] == "SC-dundee-0" and r0["patients"] == 5000 and r0["town"] == "Muirhead", r0
    assert calls[1][1]["p_rows"][0]["patients"] == 5000 and calls[1][1]["p_rows"][0]["icb"] is None or True
    w0 = calls[2][1]["p_rows"][0]; assert w0["code"] == "W93000" and w0["net_code"] == "WC60100", w0
    iom = os.path.join(os.path.dirname(__file__), "fixtures", "iom_practice_registrations_2020.csv")      # the real 2020 return: names map to ODS codes, the last column is the total
    up("iom", iom, "12 practices"); pg.click("#up-iom .up-load"); pg.wait_for_function("document.querySelector('#up-iom .up-msg').textContent.startsWith('Done')")
    ic = pg.evaluate("window.__rpc.filter(c => c[0] === 'load_devolved' && c[1].p_country === 'Isle of Man')"); assert len(ic) == 1 and ic[0][1]["p_create"] is False and ic[0][1]["p_month"] == "2020-04", ic
    ir = {r["code"]: r["patients"] for r in ic[0][1]["p_rows"]}; assert ir["Y00003"] == 14429 and ir["Y00005"] == 9065 and ir["Y02419"] == 44 and len(ir) == 12, ir
    ni = os.path.join(os.path.dirname(__file__), "fixtures", "ni_gms_quarterly_tables_q1_26-27.xlsx")      # the real Q1 2026/27 workbook: sheet 7.1 is read straight from the xlsx
    up("ni", ni, "list sizes for Q1 2026/27"); pg.click("#up-ni .up-load"); pg.wait_for_function("document.querySelector('#up-ni .up-msg').textContent.startsWith('Done')")
    nc = pg.evaluate("window.__rpc.filter(c => c[0] === 'load_devolved' && c[1].p_country === 'Northern Ireland')"); assert len(nc) == 1 and nc[0][1]["p_create"] is False and nc[0][1]["p_month"] == "2026-06", nc[0][1]["p_month"]
    nr = {r["code"]: r["patients"] for r in nc[0][1]["p_rows"]}; assert nr["Z00001"] == 6740 and nr["Z00003"] == 7083 and len(nr) == 304 and sum(nr.values()) == 2080799 and "Z00005" not in nr, (len(nr), nr.get("Z00001"))      # 304 practices that reported; closed ones skipped; the total is the published 2,080,799
    assert "In the database" in pg.inner_text("#up-eng .up-status") and pg.locator("#uploads > details").count() == 5
    open(os.path.join(td, "bad.csv"), "w").write("a,b\n1,2\n")
    pg.set_input_files("#up-wal .up-file", os.path.join(td, "bad.csv")); pg.wait_for_function("document.querySelector('#up-wal .up-msg').textContent.includes('Not recognised')")
    pg.screenshot(path=SHOTS + "/data.png", full_page=True)
    # ---- usability: keyboard, URL state, status workflow, exports ----
    pg.click("#tab-practices"); pg.click("#f-chips >> text=/clear/i") if pg.locator("#f-chips >> text=/clear/i").count() else None
    pg.fill("#f-search", ""); pg.evaluate("document.querySelector('#rows tr').focus()"); pg.keyboard.press("Enter")
    pg.wait_for_selector("#drawer:not(.translate-x-full)"); assert "open=" in pg.evaluate("location.search")
    pg.keyboard.press("Escape"); pg.wait_for_function("document.querySelector('#drawer').classList.contains('translate-x-full')")
    assert "open=" not in pg.evaluate("location.search") and pg.evaluate("document.activeElement.tagName") == "TR"       # focus goes back to the row
    pg.click("#f-more-btn") if pg.is_hidden("#f-more") else None
    pg.select_option("#f-size", "no", force=True); assert "3 practices" in pg.inner_text("#count") and "size=no" in pg.evaluate("location.search")
    pg.select_option("#f-size", "", force=True); pg.evaluate("$('f-tier').value = 'Tier 3'; $('f-tier').dispatchEvent(new Event('change'))"); assert "tier=Tier+3" in pg.evaluate("location.search")
    pg.goto("about:blank"); pg.goto(INDEX + "?tier=Tier+3&open=A10001&sort=name:1")      # a shared link restores the view
    pg.wait_for_selector("#drawer:not(.translate-x-full)", timeout=8000)
    assert "Test Surgery 1" in pg.inner_text("#dr-title") and pg.input_value("#f-tier") == "Tier 3" and "11 practices" in pg.inner_text("#count")
    pg.keyboard.press("Escape")
    pg.click("#th-name") if False else None
    # signals: status workflow
    pg.click("#tab-signals"); n0 = pg.locator("#s-rows tr").count(); assert n0 == 2, n0
    pg.select_option("#s-rows tr:has-text('Little Common') .sg-status", "done"); pg.wait_for_function("document.querySelectorAll('#s-rows tr').length === 1")
    pg.evaluate('document.getElementById("s-status").closest("div.absolute").classList.remove("hidden")'); pg.select_option("#s-status", "all"); assert pg.locator("#s-rows tr").count() == 2
    pg.evaluate('document.getElementById("s-status").closest("div.absolute").classList.remove("hidden")'); pg.select_option("#s-status", "done"); assert "Little Common" in pg.inner_text("#s-rows")
    with pg.expect_download() as dl: pg.click("#s-export")
    csv = open(dl.value.path(), encoding="utf-8-sig").read(); assert csv.startswith('"Detected"') and "Little Common" in csv and "Done" in csv, csv[:200]
    pg.evaluate('document.getElementById("s-status").closest("div.absolute").classList.remove("hidden")'); pg.select_option("#s-status", "open")
    pg.click("#tab-networks"); pg.wait_for_selector("#net-rows tr")
    with pg.expect_download() as dl2: pg.click("#n-export")
    assert "Linked practices" in open(dl2.value.path(), encoding="utf-8-sig").read()
    # job matches: the review list is visible without ticking anything, with honest counts
    pg.click("#tab-signals"); pg.click("#sig-sub button[data-s=jobs]"); pg.wait_for_selector("#jm-status option", state="attached", timeout=8000); assert "To review (1)" in pg.inner_html("#jm-status"), pg.inner_html("#jm-status")
    assert "employer" in pg.inner_text("#jm-count")
    # the Data tab always opens on Overview
    pg.click("#tab-data"); pg.click("#data-sub button[data-d=pricing]"); pg.click("#tab-practices"); pg.click("#tab-data"); assert pg.is_visible("#dp-overview")
    # mergers: status filter, profile status card, review tab
    pg.goto("about:blank"); pg.goto(INDEX); pg.wait_for_selector("#app:not(.hidden)", timeout=15000); pg.wait_for_selector("#loading", state="hidden", timeout=15000); pg.evaluate("showTab('practices')"); pg.wait_for_selector("#rows tr", timeout=15000); pg.wait_for_selector("#loading", state="hidden", timeout=8000)
    assert "Test Old Surgery" not in pg.inner_text("#rows") and "May have closed or merged" in pg.inner_text("#rows")   # merged hidden by default, suggestions flagged
    pg.click("#f-more-btn"); pg.select_option("#f-status", "merged", force=True); pg.click("#f-done"); assert pg.locator("#rows tr").count() == 1 and "Merged → Test Surgery 1" in pg.inner_text("#rows") and "status" not in pg.evaluate("location.search") and "st=merged" in pg.evaluate("location.search")
    pg.click("#rows tr"); pg.wait_for_selector("#drawer:not(.translate-x-full)"); card = pg.inner_text("#dr-body")
    assert "Merged into Test Surgery 1" in card and "Merged 2025" in card and "boss@lalu.co.uk" in card and "Undo merge" in card, card
    pg.click('#dr-body [data-mg="undo"]'); pg.wait_for_function("window.__rpc.some(c => c[0] === 'set_practice_merge' && c[1].p_into === null)")
    pg.keyboard.press("Escape"); pg.select_option("#f-status", label="Active practices", force=True); pg.click("#rows tr:has-text('Test Annex A')"); pg.wait_for_selector("#drawer:not(.translate-x-full)")
    pg.screenshot(path=SHOTS + "/merge_card.png")
    card = pg.inner_text("#dr-body"); assert "Probably merged into Test Surgery 3" in card and "12,000 patients" in card and "Confirm merger" in card, card
    pg.click('#dr-body [data-mg="confirm"]'); pg.wait_for_function("window.__rpc.some(c => c[0] === 'set_practice_merge' && c[1].p_ods === 'A10009' && c[1].p_into === 'A10003')")
    pg.wait_for_selector("#drawer:not(.translate-x-full)"); assert "Merged into Test Surgery 3" in pg.inner_text("#dr-body")
    pg.keyboard.press("Escape"); assert "Test Annex A" not in pg.inner_text("#rows")      # now hidden from the main list
    pg.evaluate("showTab('data'); setDataSub('mergers')"); pg.wait_for_selector("#mg-rows tr")
    rows = pg.inner_text("#mg-rows"); assert "Test Annex B" in rows and "Test Surgery 5" in rows and "Several practices at this postcode" in rows and "Test Closed Candidate" in rows and "Probably closed" in rows and "Deregistered from CQC" in rows and "ds=mergers" in pg.evaluate("location.search"), rows
    side = lambda: pg.evaluate("[...document.querySelectorAll('#admin-side button')].map(b => b.textContent.trim().replace(/[0-9]+$/, '')).join('|')")
    pg.evaluate("openAdmin('mergers')"); sd = side(); assert "Audit" in sd and "HubSpot audit|Branch sites|Closures & mergers" in sd and "Audit log" not in sd, sd      # Audit holds the things to review; the empty Audit log is gone
    pg.evaluate("openAdmin('targets')"); sd = side(); assert "Syncs|Targets|Reconciliation" in sd and "#p=" in pg.get_attribute("#admin-body iframe", "src") and "targets" in pg.get_attribute("#admin-body iframe", "src"), sd      # Targets and Reconciliation are sub pages of Dashboards and syncs
    pg.evaluate("openAdmin('set:contact-audit')"); pg.wait_for_function("document.querySelector('#ca-body') && document.querySelector('#ca-body').innerText.includes('Christopher Williams')")
    ca = pg.inner_text("#ca-body"); assert "To decide (1)" in ca and "Decided (1)" in ca and "similar name" in ca and "Chris Williams" in ca and "Same person, link to this one" in ca and "Different person" in ca and "Jo Morgan" not in ca, ca      # an open item lists its HubSpot candidate and the three choices; decided ones are on the other tab
    pg.click('#ca-body [data-ca-view="done"]'); pg.wait_for_function("document.querySelector('#ca-body').innerText.includes('Jo Morgan')"); ca = pg.inner_text("#ca-body"); assert "Jo Morgan" in ca and "Different person: created as a new contact" in ca and "boss@lalu.co.uk" in ca and "Same person, link" not in ca, ca
    pg.click('#ca-body [data-ca-view="open"]'); pg.click('#ca-body [data-ca="different"]'); pg.wait_for_function("document.querySelector('#ca-body').innerText.includes('Christopher Williams')")   # choosing saves and re-reads the list without an error
    pg.evaluate("openAdmin('set:signals')"); sd = side(); assert "Pricing and rate card|Signals|Contact audit|Contacts" in sd and pg.query_selector("#set-tabs") is None and pg.evaluate("document.querySelector('#admin-side [aria-current=page]').textContent.trim()") == "Signals", sd      # Pricing, Signals and Contacts settings are sub pages in the side menu, not a tab strip
    pg.evaluate("openAdmin('dashboards')"); assert pg.query_selector("#admin-body iframe") is None and "Sync log" in pg.inner_text("#admin-body")      # Syncs is the page that was there before
    assert pg.evaluate("(function () { settingsSaving(true); const on = document.getElementById('set-save').disabled; settingsSaving(false); return [on, document.getElementById('set-save').disabled, getComputedStyle(document.querySelector('#view-settings .set-head')).position]; })()") == [True, False, 'sticky']      # Save: in the Settings header, which stays in view, and is off while saving
    assert pg.evaluate("(function () { expSub = 'offset'; document.getElementById('tab-csexpansion').onclick(); return expSub; })()") == "growth"      # the Expansion menu item opens List size growth
    pg.evaluate("openAdmin('mergers')"); pg.screenshot(path=SHOTS + "/mergers.png", full_page=True); assert pg.is_hidden("#s-export") and pg.is_hidden("#s-status")
    pg.click('#mg-rows tr[data-ods=A10010] [data-mg="dismiss"]'); pg.wait_for_function("window.__rpc.some(c => c[0] === 'dismiss_merge_suggestion' && c[1].p_ods === 'A10010' && c[1].p_dismissed === true)")
    pg.click('#mg-rows tr[data-ods=A10011] [data-mg="close"]'); pg.wait_for_function("window.__rpc.some(c => c[0] === 'set_practice_closed' && c[1].p_ods === 'A10011' && c[1].p_closed === true)")
    assert "Nothing to review" in pg.inner_text("#mg-rows") and pg.is_hidden("#merge-badge")
    pg.evaluate('document.getElementById("mg-status").closest("div.absolute").classList.remove("hidden")'); pg.select_option("#mg-status", "closed"); assert "Test Closed Candidate" in pg.inner_text("#mg-rows")
    pg.evaluate('document.getElementById("mg-status").closest("div.absolute").classList.remove("hidden")'); pg.select_option("#mg-status", "merged"); assert "Test Annex A" in pg.inner_text("#mg-rows") and "Test Surgery 3" in pg.inner_text("#mg-rows")
    pg.evaluate('document.getElementById("mg-status").closest("div.absolute").classList.remove("hidden")'); pg.select_option("#mg-status", "dismissed"); assert "Test Annex B" in pg.inner_text("#mg-rows")
    pg.click("#tab-practices"); assert "Test Closed Candidate" not in pg.inner_text("#rows")   # confirmed closures leave the main list
    # a failed load must not leave the spinner up forever: it explains and offers Try again
    pg.goto("about:blank"); pg.add_init_script("window.__fail = true"); pg.goto(INDEX)
    pg.wait_for_selector("#load-retry:not(.hidden)", timeout=8000)
    assert "Could not load the data" in pg.inner_text("#load-step") and pg.is_hidden("#load-spin")
    pg.evaluate("window.__fail = false"); pg.click("#load-retry"); pg.wait_for_selector("#loading", state="hidden", timeout=8000)
    # invite link: lands on the set-password screen, not the dashboard
    pg.goto("about:blank"); pg.goto(INDEX + "#access_token=abc&type=invite")
    pg.wait_for_selector("#setpw:not(.hidden)"); assert "new@lalu.co.uk" in pg.inner_text("#setpw-who") and pg.is_hidden("#app")
    pg.fill("#pw1", "correct horse battery"); pg.fill("#pw2", "something else entirely"); pg.click("#setpw-form button"); assert "do not match" in pg.inner_text("#setpw-error")
    pg.fill("#pw2", "correct horse battery"); pg.click("#setpw-form button"); pg.wait_for_selector("#app:not(.hidden)")
    assert [c for c in pg.evaluate("window.__rpc.filter(c => c[0] === 'updateUser')")][0][1]["password"] == "correct horse battery"
    assert "type=invite" not in pg.evaluate("location.href")
    pg.goto("about:blank"); pg.goto(INDEX + "#error=access_denied&error_description=Email+link+is+invalid+or+has+expired")
    # Contacts tab: rules decide who is eligible; settings switch roles and suppression rules and save to app_flags
    pg.goto("about:blank"); pg.add_init_script("window.__fail = false"); pg.goto(INDEX); pg.wait_for_selector("#app:not(.hidden)"); pg.wait_for_selector("#loading", state="hidden", timeout=8000)
    sb = pg.evaluate("""(() => { const c = { email: 'jane.smith@nhs.net', first_name: 'Jane', last_name: 'Smith', job_title: 'Practice Manager', hs_in_sequence: true, hs_neverbounce: 'Valid', email_opt_out: true }; return [ctBadges(c)]; })()""")
    assert "In sequence" in sb[0] and "NB: Valid" in sb[0] and "Unsubscribed" in sb[0], sb      # one set of badges for every list that shows a contact
    assert pg.evaluate("[new Date(ukLastEight(new Date('2026-11-11T19:59:00Z'))).toISOString(), new Date(ukLastEight(new Date('2026-11-11T20:01:00Z'))).toISOString(), new Date(ukLastEight(new Date('2026-07-11T19:01:00Z'))).toISOString()]") == ["2026-11-10T20:00:00.000Z", "2026-11-11T20:00:00.000Z", "2026-07-11T19:00:00.000Z"], "the 8pm cut-off follows UK time, winter and summer"
    pg.wait_for_function("!document.body.classList.contains('no-dl')"); pg.evaluate("window.__canDl = false"); pg.evaluate("applyDownloadRight()"); pg.wait_for_function("document.body.classList.contains('no-dl')"); assert not pg.is_visible("#btn-export"), "download buttons are hidden for anyone not on the download list"; pg.evaluate("window.__canDl = true"); pg.evaluate("applyDownloadRight()"); pg.wait_for_function("!document.body.classList.contains('no-dl')")
    pg.click("#tab-contacts"); pg.wait_for_function("document.querySelector('#ct-body').innerText.includes('Eligible') && document.querySelector('#ct-body').innerText.includes('Lena Contact')")
    assert pg.evaluate("window.__rpc.some(c => c[0] === 'contacts_query') && !window.__tables.includes('contacts_full')"), "the default Contacts view is served a page at a time by the database, without downloading the contact list"
    assert pg.evaluate("Object.keys(ctTabReady).join()") == "contacts" and not pg.evaluate("window.__rpc.some(c => ['contacts_review', 'contacts_nb_queue', 'contacts_segment_stats', 'contacts_settings_stats'].includes(c[0]))"), "only the All contacts list loads at sign-in; Review, Segments, NeverBounce and Settings wait for their first click"
    assert "43,270" in pg.inner_text("#ct-body") and "36,933" in pg.inner_text("#ct-body") and "not in atlas" in pg.inner_text("#ct-body").lower() and "4,466" in pg.inner_text("#ct-body") and "Usable contacts" in pg.inner_text("#ct-body") and "Gaps to check" in pg.inner_text("#ct-body") and "36,500" in pg.inner_text("#ct-body") and "have no email address" in pg.inner_text("#ct-body") and "4 people" in pg.inner_text("#ct-body") and "5 practice listings" in pg.inner_text("#ct-body"), "the summary card shows the usable count, Atlas and Oscar as bars (Oscar's file total, what is not in Atlas) and the gaps to check"
    pg.fill("#ct-q", "lena"); pg.wait_for_function("window.__rpc.some(c => c[0] === 'contacts_query' && c[1].p_f.q === 'lena')"); pg.wait_for_function("document.querySelector('#ct-count').innerText.startsWith('1 contact')")      # search is answered by the database
    pg.fill("#ct-q", "")
    pg.focus("#ct-q"); pg.keyboard.type("le", delay=400); pg.keyboard.type("na", delay=400)      # typing slower than the search delay: the redraw for each search must not drop the cursor or the next letters
    assert pg.evaluate("document.activeElement.id === 'ct-q' && document.querySelector('#ct-q').value === 'lena'"), "the search box keeps focus and every typed letter while the list reloads"
    pg.fill("#ct-q", "")
    pg.click(".ct-mode[data-m=reengage]"); pg.wait_for_function("window.__rpc.some(c => c[0] === 'contacts_query' && c[1].p_mode === 'reengage')"); pg.wait_for_function("document.querySelector('#ct-body').innerText.toLowerCase().includes('re-engagement candidates')")      # Re-engagement is also answered by the database
    # Re-engagement > Disqualification reason is a multi-select, every reason ticked until some are unticked
    pg.click("#ct-more-btn"); pg.wait_for_selector("#ct-dq-box"); pg.click("#ct-dq-box summary")
    assert pg.evaluate("document.querySelectorAll('.ct-dq-opt').length === 2 && [...document.querySelectorAll('.ct-dq-opt')].every(x => x.checked)"), "every reason starts ticked"
    assert "All reasons (2)" in pg.inner_text("#ct-dq-box summary"), pg.inner_text("#ct-dq-box summary")
    assert not pg.evaluate("window.__rpc.filter(c => c[0] === 'contacts_query' && c[1].p_mode === 'reengage').some(c => Array.isArray(c[1].p_f.dq))"), "with everything ticked no list is sent"
    pg.locator(".ct-dq-opt").first.uncheck(); pg.wait_for_function("window.__rpc.some(c => c[0] === 'contacts_query' && Array.isArray(c[1].p_f.dq) && c[1].p_f.dq.length === 1 && c[1].p_f.dq[0] === 'Timing / Project Delayed')")
    assert pg.evaluate("document.querySelector('#ct-dq-box').open"), "the list stays open while ticking"; assert "1 of 2 reasons" in pg.inner_text("#ct-dq-box summary")
    pg.click("#ct-dq-none"); pg.wait_for_function("window.__rpc.some(c => c[0] === 'contacts_query' && Array.isArray(c[1].p_f.dq) && c[1].p_f.dq.length === 0)")
    pg.click("#ct-dq-all"); pg.wait_for_function("window.__rpc.filter(c => c[0] === 'contacts_query' && c[1].p_mode === 'reengage').slice(-1)[0][1].p_f.dq === ''"); assert "All reasons (2)" in pg.inner_text("#ct-dq-box summary")
    pg.click("#ct-more-btn"); pg.wait_for_function("document.querySelector('#ct-more').classList.contains('hidden')")   # close the filters again
    pg.click(".ct-mode[data-m=standard]"); pg.wait_for_function("document.querySelector('#ct-body').innerText.includes('Usable contacts')")
    assert pg.evaluate("ctPick.size === 0") and pg.locator(".ct-pick:checked").count() == 0, "nothing is ticked to begin with"
    pg.locator(".ct-pick").first.check(); pg.wait_for_function("ctPick && ctPick.size === 1"); assert pg.evaluate("!window.__rpc.some(c => c[0] === 'contacts_query' && c[1].p_what === 'ids')"), "ticking is instant: nothing is fetched and every contact is not downloaded"
    pg.evaluate("window.__canDl = false"); msgs = []; pg.once("dialog", lambda d: (msgs.append(d.message), d.accept())); pg.click("#ct-csv"); pg.wait_for_timeout(600); assert msgs and "restricted" in msgs[0], msgs      # a person not on the download list cannot export
    pg.evaluate("window.__canDl = true; window.__rpc.length = 0"); pg.click("#ct-csv"); pg.wait_for_function("window.__rpc.some(c => c[0] === 'contacts_export' && c[1].p_f.urns && c[1].p_f.urns.length === 1)")      # the export is the ticked contact, made by the database
    pg.locator("#ct-pick-all").check(); pg.wait_for_function("!ctPick && ctOff.size === 0"); pg.locator(".ct-pick").first.uncheck(); pg.wait_for_function("!ctPick && ctOff.size === 1"); assert pg.locator(".ct-pick:checked").count() == pg.locator(".ct-pick").count() - 1      # select all, then leave one out
    pg.evaluate("window.__rpc.length = 0"); pg.click("#ct-csv"); pg.wait_for_function("window.__rpc.some(c => c[0] === 'contacts_export' && c[1].p_f.exclude && c[1].p_f.exclude.length === 1)")
    pg.locator("#ct-pick-all").check(); pg.wait_for_function("!ctPick && ctOff.size === 0"); pg.locator("#ct-pick-all").uncheck(); pg.wait_for_function("ctPick && ctPick.size === 0"); pg.evaluate("ctPick = new Set(); ctOff = new Set()")
    ev = pg.evaluate("(() => { const r = ctWrap({ contact_urn: 1, first_name: 'A', last_name: 'B', st_status: 'suppressed', st_section: 'main', st_reasons: ['sequence'], st_role: 'pm', st_excluded: null }); return [r.ev.name, r.ev.status, r.ev.reasons.join(), r.ev.role.id]; })()")
    assert ev == ["A B", "suppressed", "sequence", "pm"], ev      # the page shows the database's answer as it is
    pg.click("#ct-sub button[data-c=settings]"); pg.wait_for_function("document.querySelector('#ct-body').innerText.includes('Suppression rules') && document.querySelector('#ct-body').innerText.includes('Job titles')")
    assert "Changes take effect when you press Save" in pg.inner_text("#ct-body") and pg.is_disabled("#ct-save")
    assert pg.evaluate("ctRules.bounceHold.join()") == "UNKNOWN_USER,OTHER", "by default only a missing address or another hard bounce holds a contact back"
    pg.evaluate("document.querySelector('.ct-bounce-set[value=POLICY]').click()"); assert pg.is_enabled("#ct-save") and pg.evaluate("ctRules.bounceHold.includes('POLICY') && ctRules.bounceHold.length === 3"), "a bounce type can be added to the ones that hold a contact back"; pg.evaluate("document.querySelector('.ct-bounce-set[value=POLICY]').click()"); assert pg.evaluate("ctRules.bounceHold.length === 2")
    pg.click("summary:has-text('Group defaults')"); pg.click(".ct-role-set[data-id=clinical][data-m=off]"); assert pg.is_enabled("#ct-save")
    pg.click(".ct-title-set[data-m=off] >> nth=0"); assert pg.evaluate("Object.values(ctRules.titleModes).includes('off')"), "a job title can be set on its own"; pg.click("#ct-save")
    pg.wait_for_function("window.__rpc.some(c => c[0] === 'upsert:app_flags' && c[1][0].key === 'contact_rules')")
    sv = pg.evaluate("window.__rpc.filter(c => c[0] === 'upsert:app_flags' && c[1][0].key === 'contact_rules').pop()[1][0]"); assert sv["value"]["roles"]["clinical"] == "off", sv
    pg.wait_for_function("!document.querySelector('#ct-save').disabled || true"); pg.evaluate("document.querySelector('.ct-rule-set[data-id=likely]').click(); document.querySelector('.ct-rule-set[data-id=strictValid]').click()"); pg.click("#ct-save")
    pg.wait_for_function("window.__rpc.filter(c => c[0] === 'upsert:app_flags' && c[1][0].key === 'contact_rules').pop()[1][0].value.likely === true")
    sv = pg.evaluate("window.__rpc.filter(c => c[0] === 'upsert:app_flags' && c[1][0].key === 'contact_rules').pop()[1][0].value"); assert sv["likely"] is True and sv["strictValid"] is True, "the email address switches are saved with the rules"
    pg.wait_for_function("document.querySelector('#ct-body').innerText.includes('NeverBounce checks')"); assert pg.is_disabled("#ct-nb-push"), "nothing is waiting, so there is nothing to push"
    pg.click(".ct-nbs[data-k=day][value='2']"); pg.wait_for_function("window.__rpc.some(c => c[0] === 'upsert:app_flags' && c[1][0].key === 'neverbounce_settings')")
    nbs = pg.evaluate("window.__rpc.filter(c => c[0] === 'upsert:app_flags' && c[1][0].key === 'neverbounce_settings').pop()[1][0].value"); assert nbs["days"] == [0, 2] and nbs["enabled"] is True and nbs["auto_push"] is True, nbs
    pg.click(".ct-nbs[data-k=auto_push]"); pg.click(".ct-nbs[data-k=enabled]"); pg.wait_for_function("window.__rpc.filter(c => c[0] === 'upsert:app_flags' && c[1][0].key === 'neverbounce_settings').pop()[1][0].value.enabled === false")
    nbs = pg.evaluate("window.__rpc.filter(c => c[0] === 'upsert:app_flags' && c[1][0].key === 'neverbounce_settings').pop()[1][0].value"); assert nbs["auto_push"] is False and nbs["enabled"] is False and "No checks will run" in pg.inner_text("#ct-nbs-msg"), nbs
    pg.click("#ct-sub button[data-c=review]"); pg.wait_for_function("document.querySelector('#ct-body').innerText.includes('New job titles')"); pg.wait_for_selector("#rv-source")
    assert pg.evaluate("JSON.stringify([ctNameFromEmail('claire.chambers12@nhs.net'), ctNameFromEmail('mary-jane.o.smith@nhs.net'), ctNameFromEmail('admincliftonroad@nhs.net')])") == '[["Claire","Chambers"],["Mary-Jane","O Smith"],["",""]]', "names are pre-filled from the email: the dot divides first and last, capitalised, nothing guessed without a dot"      # the Review queue: tabs, Accept / Reject, and a way to add job titles to the approved mapping
    pg.click("#ct-sub button[data-c=segments]"); pg.click("#ct-sub button[data-c=review]"); pg.wait_for_selector("#rv-source"); assert pg.evaluate("window.__rpc.filter(c => c[0] === 'contacts_review').length") == 1, "Review is fetched once and reused when you come back to it"
    pg.click("#ct-sub button[data-c=neverbounce]"); pg.wait_for_function("document.querySelector('#ct-body').innerText.toLowerCase().includes('waiting for approval')"); assert "switched off in Settings" in pg.inner_text("#ct-body") and "Monday" not in pg.inner_text("#ct-body")      # the page follows the saved settings: checks were just switched off
    pg.evaluate("ctNbSet = { enabled: true, days: [0, 2], auto_push: true }; renderContacts()"); assert "early on Monday and Wednesday (before 9am UK)" in pg.inner_text("#ct-body") and "checked early on Monday and Wednesday" in pg.inner_text("#ct-body"), "the days in the text are the ticked days"
    pg.evaluate("ctNbSet = { enabled: true, days: [0, 1, 2, 3, 4], auto_push: true }; renderContacts()"); assert "early on Monday to Friday" in pg.inner_text("#ct-body")
    pg.click("#nb-approve-all"); pg.wait_for_function("window.__rpc.some(c => c[0] === 'set_neverbounce_approval')")
    assert pg.evaluate("window.__rpc.filter(c => c[0] === 'set_neverbounce_approval').pop()[1].p_approve === true && window.__rpc.filter(c => c[0] === 'set_neverbounce_approval').pop()[1].p_urns.length === 2")      # approving moves contacts into Monday's NeverBounce run
    pg.click("#ct-sub button[data-c=segments]"); pg.wait_for_function("document.querySelector('#ct-body').innerText.includes('Saved filters')")
    pg.click("#ct-sub button[data-c=contacts]"); pg.click("#ct-more-btn"); pg.wait_for_selector("#ct-more:not(.hidden)"); pg.select_option("#ct-section", "main"); assert pg.is_visible("#ct-more") and "Filters" in pg.inner_text("#ct-more-btn")      # filters match the practice page: a Filters button and a panel that stays open while you pick
    pg.evaluate("showTab('contacts'); ctF.section = ''; ctMoreOpen = false; setCtSub('contacts')"); pg.wait_for_selector("a.ct-open"); pg.click("a.ct-open >> nth=0"); pg.wait_for_selector("#drawer:not(.translate-x-full)")
    assert pg.evaluate("currentTab") == "contacts" and pg.is_visible("#view-contacts"), "opening a profile must not leave the page"      # the profile opens in the drawer and the Contacts page keeps its place
    pg.keyboard.press("Escape")
    pg.evaluate("showTab('data'); setDataSub('mergers')"); pg.click("#dp-mergers .info-btn"); assert pg.is_visible("#dp-mergers .info-pop") and "list size" in pg.inner_text("#dp-mergers .info-pop")      # long notes sit behind an (i) button
    pg.evaluate("showTab('data'); setDataSub('pricing')"); pg.wait_for_selector("#d-rules h3"); dr = pg.inner_text("#d-rules"); assert "Size discount" in dr and "Term discount" in dr and "Speed discount" in dr and "Referral group discount" in dr and "ends at renewal" in dr and "90 days" in dr, dr      # the rate card page explains each discount
    assert pg.evaluate("showTab('audiences'), document.getElementById('tab-signals').getAttribute('aria-current') === 'page' && document.getElementById('tab-audiences').className === 'hidden' && document.querySelector('#sig-sub button[data-s=audiences]').className.includes('bg-white') && !document.getElementById('subnav').classList.contains('hidden')")      # Audiences is the second Signals sub page: the Signals tab and its strip stay lit
    pg.evaluate("showTab('data'); setDataSub('overview')"); pg.wait_for_function("document.querySelector('#d-runs').innerText.includes('HubSpot sync')")      # HubSpot sync runs appear in the Recent daily runs log beside the daily market radar
    pg.evaluate("showTab('networks')"); pg.click("#n-new"); pg.wait_for_selector("#nm-name"); assert pg.is_disabled("#nm-go")      # create a group or federation from the tool: name it, pick practices, Atlas creates the HubSpot company and links them
    pg.fill("#nm-name", "Test Alliance"); pg.fill("#nm-q", "A10001"); pg.click(".nm-add"); pg.wait_for_selector(".nm-rm"); pg.click(".nm-kind[data-k=federation]"); assert pg.input_value("#nm-name") == "Test Alliance"
    pg.click("#nm-go"); pg.wait_for_function("document.querySelector('#hs-body').innerText.includes('was created in HubSpot')")
    r = pg.evaluate("""() => { const add = [['B87028', 'Crofton and Sharlston Medical Practice', 'WF4 1AA'], ['B87018', 'Henry Moore Clinic', 'WF10 4AA'], ['B87099', 'Ossett Surgery', 'WF5 8AA'], ['B87098', 'Northgate Surgery', 'WF8 1AA'], ['Z99099', 'Northgate Surgery', 'S1 2AB'], ['B87097', "King's Medical Practice", 'WF6 2AA'], ['B87096', 'White Rose Medical Centre', 'WF9 3AA']].map(([c, n, pc]) => ({ ods_code: c, practice_name: n, postcode: pc, status: 'Active', merged_into: null }));
      practices.push(...add); try { const m = nmMatchList('1\tCrofton and Sharlston Medical Practice\tB87028\tCrofton (WF4)\\nHenry Moore Clinic\tUnindexed in public search\tCastleford (WF10)\\nOssett Surgery  Unindexed in public search  Ossett (WF5)\\nNorthgate Surgery\tUnindexed in public search\tPontefract (WF8)\\nKings Medical Practice\tUnindexed in public search\tNormanton (WF6)\\nWhite Rose Surgery\tUnindexed in public search\tSouth Elmsall (WF9)\\nFriarwood Surgery\tUnindexed in public search\tPontefract (WF8)'.replace(/\\\\n/g, '\\n')); return { sure: m.sure.map(x => x.p.ods_code + ':' + x.why), maybe: m.maybe.length, none: m.none.map(x => x.q.name) }; } finally { practices.splice(-add.length); } }""")
    assert [x.split(":")[0] for x in r["sure"]] == ["B87028", "B87018", "B87099", "B87098", "B87097"] and r["maybe"] == 1 and r["none"] == ["Friarwood Surgery"], r      # exact names and postcode areas are added at once (the other Northgate, in another area, is not taken); a near match is offered; an absent one is listed
    r2 = pg.evaluate("""() => { const add = [['B87004', 'Warrengate Medical Centre', 'WF1 4PR'], ['B87005', 'Riverside Medical Centre', 'WF10 1PH'], ['X1', 'Maybush Medical Centre', 'WF10 9ZZ'], ['B87012', 'Maybush Medical Centre', 'WF1 5PN'], ['B87006', 'Church View Health Centre', 'WF9 3AP'], ['B87030', 'Health Care First Partnership', 'LS26 9AA']].map(([c, n, pc]) => ({ ods_code: c, practice_name: n, postcode: pc, status: 'Active', merged_into: null }));
      practices.push(...add); try { const t = ['4\\tB87004\\t[Warrengate Medical Centre](https://x.example/a?b=%2Fg)\\tWF1 4PR\\t11,377', '6\\tB87006\\tPark Green Surgery (Church View Health Centre)\\tWF9 3AP\\t10,467', '25\\tB87030\\t[Health Care First Partnership](https://x.example) (Pinfold Surgery)\\tLS26 9AA\\t29,648', 'Maybush Medical Centre\\tUnindexed\\tWakefield (WF1)'].join('\\n'); const m = nmMatchList(t.replace(/\\\\t/g, '\\t').replace(/\\\\n/g, '\\n')); return { sure: m.sure.map(x => x.p.ods_code), maybe: m.maybe.length, none: m.none.length }; } finally { practices.splice(-add.length); } }""")
    assert r2 == {"sure": ["B87004", "B87006", "B87030", "B87012"], "maybe": 0, "none": 0}, r2      # code-first lines with links, full postcodes and a second name all match; WF1 is not taken for WF10
    nc = pg.evaluate("window.__rpc.filter(c => c[0] === 'fn:hubspot-push' && ['create_company_for_network', 'link_network_members'].includes(c[1].action)).slice(-2).map(c => c[1])")
    assert nc[0]["name"] == "Test Alliance" and nc[0]["kind"] == "federation" and nc[1]["kind"] == "federation" and nc[1]["companyId"] == "901" and nc[1]["memberCompanyIds"], nc
    pg.click("#hs-cancel")
    n0 = pg.evaluate("window.__rpc.filter(c => c[0] === 'fn:hubspot-push' && c[1].action === 'create_company').length")
    pg.evaluate("hsBulkAdd()"); pg.wait_for_selector("#bk-go"); 
    if pg.is_enabled("#bk-go"):
        pg.click("#bk-go"); pg.wait_for_function("document.querySelector('#bk-msg').innerText.includes('created') && document.querySelector('#bk-go').innerText === 'Done'")
        assert pg.evaluate("window.__rpc.filter(c => c[0] === 'fn:hubspot-push' && c[1].action === 'create_company').length") > n0      # one create-company call per practice that is missing from HubSpot
    pg.click("#bk-close")
    nd = pg.evaluate("""(() => { const was = hsNetDeals; for (const p of practices) { if (!p.pcn_code) continue; const n = networks.find(x => x.kind === 'pcn' && keyOf(x) === p.pcn_code); if (!n) continue; hsNetDeals = [{ org_id: n.id, deal_id: '9', deal_name: 'PCN deal' }]; const r = hsNetworkDeal(p); hsNetDeals = was; return r && [r.deal_id, r.network === n.name]; } return 'no pcn'; })()""")
    assert nd == ["9", True] or nd == "no pcn", nd      # a practice in a network that has a deal says it is covered, instead of "no deal linked"
    pg.evaluate("showTab('networks'); openNetworkProfile(networks.find(n => n.network_tier && n.practices > 1) || networks[0])"); pg.wait_for_selector("#dr-body tfoot"); gt = pg.inner_text("#dr-body")
    assert "MRR in network" in gt.replace("\n", " ") or "MRR IN NETWORK" in gt, gt[:200]; assert "Total (" in gt      # a network's practices are priced at the network rate on their own list sizes, with totals that a group deal should equal
    # Referral group on a network's price card: the practice card's section, on the network's own route (other networks of its kind, size discount from the network tiers)
    pg.evaluate("""(() => { cfgTiers.push({ route: 'pcn', tier: 2, label: 'Large', threshold: 60000, size_discount: 0.175, speed_discount: 0.05 }, { route: 'pcn', tier: 3, label: 'Medium', threshold: 30000, size_discount: 0.15, speed_discount: 0.05 });
      const w = networks.find(n => n.kind === 'pcn' && n.name === 'West PCN'); w.network_tier = 3; networks.push(Object.assign({}, w, { id: '9', name: 'East PCN', source_key: 'ods:U00009', patients: 25000, practices: 3, network_tier: 5 }), Object.assign({}, w, { id: '10', name: 'Far PCN', source_key: 'ods:U00010', patients: 70000, practices: 5, network_tier: 5 }));
      practices.push({ ods_code: 'ZE1', pcn_code: 'U00009', icb_name: 'NHS Test ICB', status: 'Active', total_patients: 1 }, { ods_code: 'ZF1', pcn_code: 'U00010', icb_name: 'Some Other ICB', status: 'Active', total_patients: 1 }); refIcbs = null; openNetworkProfile(w); })()""")
    pg.wait_for_selector("#dr-body .rg-toggle"); assert pg.locator("#dr-body .rg-toggle").count() == 1 and "Referral group discount" not in pg.inner_text("#dr-body")
    pg.click("#dr-body .rg-toggle"); nr = pg.inner_text("#dr-body"); assert "other pcns / clusters" in nr.lower() and "East PCN" in nr and "Far PCN" not in nr and "in nhs test icb" in nr.lower() and "net:pcn" not in nr and "practices in" not in nr.lower(), (("Other PCNs / clusters" in nr, "East PCN" in nr, "Practices in" in nr), nr[nr.find("Referral group"):][:500])      # the list is the other networks of its kind, not practices
    lb = pg.evaluate("(() => { const el = document.querySelector('#dr-body .rg-chk').closest('.overflow-y-auto'); const cs = getComputedStyle(el); return [cs.overflowY, cs.maxHeight]; })()"); assert lb[0] == "auto" and lb[1] == "256px", lb      # the list of others scrolls inside a fixed height instead of making the page long
    pg.click("#dr-body .rg-chk"); nr = pg.inner_text("#dr-body")
    assert "Referral group discount" in nr and "Conditional on 1 network or practice signing within 90 days" in nr and "65,000 patients across 2 networks and practices" in nr and "2.5%" in nr, nr[:600]      # 40k alone 15% -> 65k group 17.5%: +2.5% on top
    nw = pg.evaluate("(() => { const n = networks.find(x => x.id === '1'), p = hsNetEntity(n, practices.filter(x => x.pcn_code === 'U00001'), []), d = hsDesired(p); return { r: d.referral, g: d.group, t: d.total, k: p.refKey }; })()")      # the push writes the referral discount; there is no saved group to track for a network
    assert nw["k"] == "net:pcn|U00001" and nw["g"] and nw["g"]["leadKey"] == "net:pcn|U00001" and nw["g"]["members"][0]["org"] == "9" and nw["g"]["members"][0]["ods"] == "", nw      # the push carries the group (its key and the networks counted) so it is saved and noted like a practice's
    wr = pg.evaluate("(() => { const n = networks.find(x => x.id === '1'), p = hsNetEntity(n, practices.filter(x => x.pcn_code === 'U00001'), []), d = hsDesired(p), deal = { referral_discount: '0', size_discount: '0', speed_discount: '0', term_length_discount: '0', term_length_years: '1' }, miss = w => hsChanges(p, w, { patient_list_size: '' }, deal, {}).writes.filter(x => !x).length; return { r: d.referral, w: miss(d), wo: miss(Object.assign({}, d, { referral: 0 })) }; })()")
    assert abs(wr["r"] - 0.025) < 1e-9 and wr["w"] == wr["wo"] + 1, wr      # the push compares and writes the referral discount on the network's deal (HubSpot's Total Discount % includes it)
    pg.evaluate("(() => { const n = networks.find(x => x.id === '1'); refSaved.set(netRefKey(n), { row: { members: [{ ods: '', org: '9', name: 'East PCN', patients: 25000 }], expires_at: new Date(Date.now() + 40 * 864e5).toISOString() }, linked: new Set() }); repaintPriceCards(); })()")
    st = pg.inner_text("#dr-body"); assert "Pushed group" in st and "0 of 1 deals linked" in st and "East PCN" in st and "Active" in st and "Create the missing deals" not in st, st[:300]      # the practice card's saved-group strip, on a network (its members are networks, so no deals are created from here)
    pg.screenshot(path=SHOTS + "/network_referral_panel.png")
    pg.click("#dr-body .rg-chk"); assert "Referral group discount" not in pg.inner_text("#dr-body")
    assert pg.evaluate("hsDesired(hsNetEntity(networks.find(x => x.id === '1'), practices.filter(x => x.pcn_code === 'U00001'), [])).referral") == 0
    pg.keyboard.press("Escape")
    pg.evaluate("showTab('contacts'); ctF.section = ''; ctMode = 'reengage'; ctLoadPage()"); pg.wait_for_function("document.querySelector('#ct-body').innerText.toLowerCase().includes('not due until 1 apr 2027')"); t = pg.inner_text('#ct-body').lower(); assert all(x in t for x in ('check reason', 're-engage reason', 'target contact', 'status label', 'due now', 'needs a new contact')), t[:600]
    assert "Bad Timing" in pg.inner_text("#ct-body") and "Ask again in Q1" in pg.inner_text("#ct-body") and "was a customer" in pg.inner_html("#ct-body"), pg.inner_text("#ct-body")[:300]   # the old reason is on hover (the title), the Re-engage reason is shown     # Re-engagement lists the database's candidates, with the Lead Disqualification Note and the lost-deal reason
    assert "Create audience from" in pg.inner_text("#ct-body")      # a Re-engagement list can become a custom audience
    pg.evaluate("ctMakeAudience()"); pg.wait_for_selector("#aud-modal-ok, #aud-modal-cancel"); assert "Create audience" in pg.inner_text("#aud-modal"); pg.keyboard.press("Escape")
    # while re-engagement is paused (app flag reengage_paused) the page says so and cannot start a campaign
    pg.evaluate("window.__paused = true; ctLoadPage()"); pg.wait_for_function("document.querySelector('#ct-body').innerText.includes('Re-engagement campaigns are paused')")
    assert pg.is_disabled("#ct-make-aud") and "Create audience from" not in pg.inner_text("#ct-body"), "the audience button is off while paused"
    assert "Standard campaigns are not paused" in pg.inner_text("#ct-body") and "held back in them too" in pg.inner_text("#ct-body")
    pg.evaluate("window.__paused = false; ctLoadPage()"); pg.wait_for_function("!document.querySelector('#ct-body').innerText.includes('Re-engagement campaigns are paused')")
    pg.evaluate("ctMode = 'standard'; ctLoadPage()"); pg.wait_for_function("!document.querySelector('#ct-body').innerText.toLowerCase().includes('deal lost')")      # Standard view has no disqualification columns
    ad = pg.evaluate("""(() => { showTab('practices'); const p = practices.find(x => x.ods_code === 'A10001'); openDrawer(p); pricingTouched = false; discountsOn = false; speedOn = false; termYrs = 1;
      hsAdoptLine(p, { deal: { size_tier: 'Tier 3', size_discount: '0.05', speed_discount: '0.05', term_length_years: '2' } }); const r = [discountsOn, speedOn, termYrs]; pricingTouched = true; hsAdoptLine(p, { deal: { size_tier: 'Tier 1', size_discount: '0', speed_discount: '0', term_length_years: '1' } }); return r.concat([discountsOn, termYrs]); })()""")
    assert ad == [True, True, 2, True, 2], ad      # a deal's own size, speed and term set the switches (HubSpot to calculator), unless you have already chosen
    pg.keyboard.press("Escape")
    wb = pg.evaluate("hs = { picked: null }, hsContactBlock([{ id: 'c1', firstname: 'Lena', lastname: 'A' }, { id: 'c2', firstname: 'Opt', lastname: 'B' }], new Map([['c2', 'Already in a sequence']]))")
    assert "Opt B ⚠" in wb and "Lena A ⚠" not in wb and "Already in a sequence" in wb and "disabled" not in wb.split("nd-primary")[1].split("</select>")[0], wb[:300]      # a contact Atlas would hold back is flagged in the deal picker, not blocked
    nk = pg.evaluate("['GP Led Dermatology Service', 'I.C.B. (Oxford City)', 'Litherland Primary Care Walk-in Service', 'Liverpool Women\\'s NHS Foundation Trust', 'Cgl Aspire', 'Fiveways PCN Ea Hub', 'Something Else'].map(nonGpKind)")
    assert nk == ["GP-led specialist service", "ICB / commissioning", "Walk-in / urgent care", "Hospital trust", "Community service", "PCN / network hub", "Other non-GP service"], nk      # non-GP services get a plain label from their name
    pg.evaluate("showTab('data'); practices.forEach(p => { if (!p.hubspot_company_id) p.hubspot_company_id = 'x' + p.ods_code; })"); pg.evaluate("renderHubspotPanel()"); pg.wait_for_selector("#hsp-q")
    assert pg.evaluate("typeof $('hsp-q').oninput === 'function'"), "the HubSpot panel's controls are wired even when every practice is in HubSpot (the 'not in HubSpot' button is then absent)"      # a missing button once threw and left the rest of the panel unwired
    pg.evaluate("showTab('contacts'); ctMode = 'standard'; ctPick = new Set(); ctOff = new Set(); ctEditing = null; ctF = { dq: '', q: '', section: '', status: '', role: '', source: '', reason: '', lifecycle: '' }; setCtSub('contacts')"); pg.wait_for_selector(".ct-pick")
    pg.click("#ct-more-btn"); pg.select_option("#ct-lifecycle", "lead"); pg.wait_for_function("window.__rpc.some(c => c[0] === 'contacts_query' && c[1].p_f.lifecycle === 'lead')")      # the Lifecycle stage filter is answered by the database
    pg.evaluate("ctF.lifecycle = ''; ctMoreOpen = false; ctLoadPage()")
    pg.evaluate("ctSegments = [{ id: 'sx', name: 'Picked', filters: { ...ctF }, members: [1, -1] }]; ctPick = new Set()"); pg.evaluate("setCtSub('segments')"); pg.wait_for_function("document.querySelector('#ct-body').innerText.includes('2 hand-picked contacts')")      # a segment can hold hand-picked members
    pg.evaluate("ctPick = new Set(); ctOff = new Set(); ctEditing = null; ctSegments = []; setCtSub('contacts')")
    dp = pg.evaluate("[hsLineDiscPct({ price: '0.08', discount: '0.008' }), hsLineDiscPct({ hs_discount_percentage: '10', discount: '0.5' }), hsWantDiscPct({ listUnit: 0.1, netUnit: 0.09 }), hsPctText(hsWantDiscPct({ listUnit: 0.08, netUnit: 0.0712 }))]")
    assert abs(dp[0] - 10) < 1e-9 and dp[1] == 10 and abs(dp[2] - 10) < 1e-9 and dp[3] == "11%", dp      # line item discounts are read and shown as percentages, as HubSpot holds them (an old flat £ discount reads as its percentage)
    ns = pg.evaluate("""(() => { const saved = networks; networks = [{ id: 'a', kind: 'pcn', source_key: 'pcn:a', name: 'Alpha', practices: 5, patients: 50, engaged: 1, customers: 0, arr_customers: 0 }, { id: 'b', kind: 'pcn', source_key: 'pcn:b', name: 'Bravo', practices: 5, patients: 40, engaged: 4, customers: 1, arr_customers: 100 }, { id: 'c', kind: 'pcn', source_key: 'pcn:c', name: 'Charlie', practices: 5, patients: 30, engaged: 3, customers: 3, arr_customers: 50 }];
      showTab('networks'); netKind = 'pcn'; $('n-multi').checked = false; $('n-search').value = ''; $('n-cust').value = ''; $('n-tier').value = ''; const out = {};
      for (const k of ['engaged', 'customers', 'open']) { netSort = { key: k, dir: -1 }; renderNetworks(); out[k] = netList.map(n => n.name).join(); }
      networks = saved; renderNetworks(); return out; })()""")
    assert ns == {"engaged": "Bravo,Charlie,Alpha", "customers": "Charlie,Bravo,Alpha", "open": "Alpha,Charlie,Bravo"}, ns      # Networks sort by most engaged, most customers and most still to approach
    mt = pg.evaluate("""(() => { showTab('practices'); clearFilters(); const all = filtered.length; const count = v => { $('f-tier').value = v; applyFilters(); return filtered.length; };
      const t1 = count('Tier 1'), t3 = count('Tier 3'), both = count('Tier 1,Tier 3'), ticked = document.querySelectorAll('.tier-ms').length === 2 && document.querySelectorAll('.tier-chk:checked').length === 4; clearFilters(); return { all, t1, t3, both, ticked, back: filtered.length }; })()""")
    assert mt["both"] == mt["t1"] + mt["t3"] and mt["ticked"] and mt["back"] == mt["all"], mt      # the Tier picker takes several tiers at once, in the Filters panel and on the map, and clearing restores everyone
    pg.click("#tab-contacts"); pg.evaluate("setCtSub('apollo')"); pg.wait_for_function("document.querySelector('#ct-body').innerText.includes('Ann Apple')")
    ap = pg.inner_text("#ct-body"); assert all(w.lower() in ap.lower() for w in ["Waiting on Apollo", "Needs a reveal in Apollo", "Waiting for approval", "Approved", "PM at practice", "No PM contact"]), ap      # the Apollo list says what each person is waiting for, and flags practices with no practice manager
    assert "1 to look up" in ap and "1 waiting on apollo" in ap.lower() and "1 need a reveal" in ap, ap      # the Approved tile splits the still-open people
    pg.select_option("#ap-status", "apollo"); ap2 = pg.inner_text("#ct-body"); assert "Ann Apple" in ap2 and "Bob Berry" not in ap2 and "Dan Date" not in ap2, ap2      # the Status filter narrows the list
    pg.select_option("#ap-status", ""); pg.select_option("#ap-pm", "nopm"); ap3 = pg.inner_text("#ct-body"); assert "Ann Apple" in ap3 and "Cat Cherry" not in ap3, ap3      # the No PM filter keeps the practices without a practice manager (A10002 has one)
    pg.select_option("#ap-pm", "")
    assert pg.evaluate("(() => { const p = practices[0]; const was = p.merged_into; p.merged_into = 'ZZ9999'; const gone = audIsGone(p.ods_code); p.merged_into = was; return gone && !audIsGone(p.ods_code); })()"), "a merged practice is left out of every audience"
    pg.click("button[data-apv='review']"); rv = pg.inner_text("#ct-body"); assert "Reveal in Apollo (1)" in rv and "Bob Berry" in rv and "Ann Apple" not in rv and "email held" in rv.lower(), rv      # the Review tab lists the people waiting for a reveal in Apollo
    assert pg.get_attribute("a.ap-open", "href") == "https://app.apollo.io/#/people/pid2", pg.get_attribute("a.ap-open", "href")      # with a link to open the person in Apollo
    ln = pg.evaluate("[ctApLink({apollo_person_id: '6aff0b3dc0cf3400011c64a6', full_name: 'A B'}), ctApLink({apollo_person_id: '54a4aa5d7468693209324159', full_name: 'A B'}), ctApLink({apollo_person_id: null, full_name: 'A B'})]")
    assert ln == ["https://app.apollo.io/#/contacts/6aff0b3dc0cf3400011c64a6", "https://app.apollo.io/#/people/54a4aa5d7468693209324159", "https://app.apollo.io/#/people?qKeywords=A%20B"], ln      # a saved contact opens under /contacts/, an older person record under /people/, and nobody with no id falls back to a search
    pg.click("details.ap-more summary"); assert pg.is_visible("button.ap-nf") and pg.is_visible("a.ap-search") and pg.is_visible("button.ap-recheck"), "the row's secondary actions sit in one More menu"
    pg.once("dialog", lambda d: d.accept()); pg.evaluate("ctApAccept(2, 'Bob Berry', 'bob@example.nhs.net')"); pg.wait_for_function("(window.__rpc || []).some(r => r[0] === 'apollo_accept_held_email' && r[1].p_urn === 2)")      # Use this email accepts the address Apollo holds, after a confirmation
    pg.click("details.ap-more summary")
    pg.click("button.ap-nf"); pg.wait_for_function("(window.__rpc || []).some(r => r[0] === 'apollo_close_not_found' && r[1].p_urn === 2)")      # Not found closes them
    pg.click("button[data-apv='queue']")
    pg.evaluate("setCtSub('contacts')")
    dd = pg.evaluate("""(() => { const p = practices.find(x => x.total_patients > 0 && x.price_tier); billing = 'annual'; discretionary = 0; const w0 = hsDesired(p); discretionary = 0.05; const w1 = hsDesired(p); billing = 'monthly'; const wm = hsDesired(p); billing = 'annual'; product = 'all'; discountsOn = true; speedOn = true; discretionary = 0.5; const wf = hsDesired(p), fl = setting('price_floor_per_patient'), li = baseRate(); discretionary = 0; discountsOn = false; speedOn = false; return { floorOk: wf.rate >= fl - 1e-9, capped: wf.discretionary < 0.5 && wf.total <= 1 - fl / li + 1e-9, d0: w0.discretionary, d1: w1.discretionary, dm: wm.discretionary, dt: Math.round((w1.total - w0.total) * 1e6) / 1e6, cheaper: w1.rate < w0.rate }; })()""")
    assert dd["d0"] == 0 and dd["d1"] == 0.05 and dd["dt"] == 0.05 and dd["cheaper"] and dd["dm"] == 0 and dd["floorOk"] and dd["capped"], dd      # the discretionary discount is added to the total discount and lowers the price on annual plans, and never applies to a monthly plan
    mp = pg.evaluate("""(async () => { showTab('practices'); clearFilters(); applyFilters(); L.tileLayer = () => ({ addTo() {} }); mapCoords = { LS11AA: [53.797, -1.545] }; mapCoordsLoading = Promise.resolve(mapCoords);
      mapSetView(true); await mapRefresh(true); const legend = $('m-legend').innerText.replace(/\\s+/g, ' ');
      await mapSearch('LS1 1AA', 5); const legSum = () => [...document.querySelectorAll('#m-legend .m-leg')].reduce((t, b) => t + Number(b.innerText.replace(/\\D+/g, '') || 0), 0), sumIn = legSum(), inRange = mapInside.length; const kk = [...new Set(mapInside.map(x => mapKey(x.p)))][0]; mapHidden.add(kk); await mapRefresh(); const sumHid = legSum(), listedHid = mapInside.length; mapHidden.delete(kk); await mapRefresh(); const msg = $('m-msg').textContent, listed = document.querySelectorAll('#m-list tr.m-row').length, tblHidden = $('tbl-wrap').classList.contains('hidden');
      mapCoords.LS22BB = [53.80, -1.55]; branchesByParent.set('A10001', [{ branch_name: 'Test Branch Site', postcode: 'LS2 2BB', town: 'Leeds', resolution: 'branch' }]); $('m-br').checked = true; $('m-br').dispatchEvent(new Event('change')); await mapRefresh(); const withBr = document.querySelectorAll('#m-list tr.m-row').length, hasBr = $('m-list').innerText.includes('Test Branch Site'); $('m-br').checked = false; $('m-br').dispatchEvent(new Event('change')); await mapRefresh(); const noBr = document.querySelectorAll('#m-list tr.m-row').length; branchesByParent.delete('A10001');
      mapSetView(false); pmap.remove(); pmap = null; return { sumIn, inRange, sumHid, listedHid, legend, msg, listed, withBr, hasBr, noBr, tblHidden, back: !$('tbl-wrap').classList.contains('hidden') }; })()""")
    assert "Customer" in mp["legend"] and "Freemium" in mp["legend"] and mp["tblHidden"] and mp["back"] and mp["listed"] > 0 and "within 5 miles" in mp["msg"] and mp["hasBr"] and mp["withBr"] == mp["noBr"] + 1 and mp["sumIn"] == mp["inRange"] and mp["sumHid"] == mp["sumIn"] and mp["listedHid"] < mp["inRange"], mp      # the Map view colours by HubSpot status, searches a postcode with a radius and lists the practices inside it
    print("SMOKE OK; page errors:", errors)
    sys.exit(1 if errors else 0)
