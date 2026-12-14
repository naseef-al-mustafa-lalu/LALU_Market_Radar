// Runs the real hubspot-push and hubspot-extras edge function source under node with a fake HubSpot and a fake Supabase client, and prints what they did as JSON.
// node tests/edge_harness.mjs   (needs node 22.13+ for stripTypeScriptTypes)
import { stripTypeScriptTypes } from "node:module";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";

const calls = [];
let leadStage = { 1: "s1", 3: "a", 5: "s1" };   // current stage of the leads we may move
const PIPES = [{ id: "1654501563", label: "Prospecting Pipeline", stages: [{ id: "s1", label: "New" }, { id: "s2", label: "Qualified" }] }, { id: "p2", label: "Strategic Business Development", stages: [{ id: "a", label: "Awaiting Outreach" }, { id: "b", label: "Progressed to Sales" }] }];
const LEADS = {
  1: { hs_lead_name: "Open lead", hs_pipeline: "1654501563", hs_pipeline_stage: "s1", hs_lead_is_open_v2: "true", hs_createdate: "2026-12-01" },
  2: { hs_lead_name: "Lead with a deal", hs_pipeline: "1654501563", hs_pipeline_stage: "s1", hs_lead_is_open_v2: "true", hs_createdate: "2026-12-02" },
  3: { hs_lead_name: "SBD lead", hs_pipeline: "p2", hs_pipeline_stage: "a", hs_lead_is_open_v2: "true", hs_createdate: "2026-12-03" },
  4: { hs_lead_name: "Closed lead", hs_pipeline: "1654501563", hs_pipeline_stage: "s2", hs_lead_is_open_v2: "false", hs_createdate: "2026-12-04" },
  5: { hs_lead_name: "Second open lead", hs_pipeline: "1654501563", hs_pipeline_stage: "s1", hs_lead_is_open_v2: "true", hs_createdate: "2026-12-05" },
};
const CONTACTS = { 7: { firstname: "Chris", lastname: "Williams", email: "c.williams@nhs.net" } };
const compLeads = { 9: [1, 2, 4, 5], 10: [3], 11: [] }, contLeads = { 7: [1, 3], 8: [] }, contComps = { 7: [9, 10], 8: [11] };   // a practice with no lead at all is company 11 with contact 8
const json = (b, status = 200) => new Response(b === null ? "" : JSON.stringify(b), { status, headers: { "content-type": "application/json" } });
globalThis.fetch = async (url, init = {}) => {
  const p = String(url).replace("https://api.hubapi.com", ""), m = init.method || "GET", body = init.body ? JSON.parse(init.body) : null;
  calls.push({ m, p, body });
  let r;
  if ((r = p.match(/^\/crm\/v4\/objects\/companies\/(\d+)\/associations\/leads/))) return json({ results: (compLeads[r[1]] ?? []).map((id) => ({ toObjectId: id })) });
  if ((r = p.match(/^\/crm\/v4\/objects\/contacts\/(\d+)\/associations\/leads/))) return json({ results: (contLeads[r[1]] ?? []).map((id) => ({ toObjectId: id })) });
  if (p === "/crm/v3/objects/leads/batch/read") return json({ results: body.inputs.map((x) => ({ id: x.id, properties: { ...LEADS[x.id], hs_pipeline_stage: leadStage[x.id] ?? LEADS[x.id].hs_pipeline_stage } })).filter((x) => LEADS[x.id]) });
  if (p === "/crm/v4/associations/leads/deals/batch/read") return json({ results: body.inputs.map((x) => ({ from: { id: x.id }, to: x.id === "2" ? [{ toObjectId: 55 }] : [] })) });
  if (p === "/crm/v3/pipelines/leads") return json({ results: PIPES });
  if (p === "/crm/v3/pipelines/deals") return json({ results: [{ id: "default", label: "Sales", stages: [{ id: "appointmentscheduled", label: "New", metadata: { isClosed: "false" } }] }] });
  if ((r = p.match(/^\/crm\/v3\/objects\/leads\/(\d+)\?properties=hs_pipeline$/))) return json({ id: r[1], properties: { hs_pipeline: LEADS[r[1]].hs_pipeline } });
  if ((r = p.match(/^\/crm\/v3\/objects\/leads\/(\d+)$/)) && m === "PATCH") { leadStage[r[1]] = body.properties.hs_pipeline_stage; return json({ id: r[1] }); }
  if (p.startsWith("/crm/v4/objects/companies/") && p.includes("/associations/deals")) return json({ results: [] });
  if (p.startsWith("/crm/v4/associations/deals/contacts/labels")) return json({ results: [{ label: "Primary", category: "HUBSPOT_DEFINED", typeId: 6 }] });
  if ((r = p.match(/^\/crm\/v4\/objects\/contacts\/(\d+)\/associations\/companies/))) return json({ results: (contComps[r[1]] ?? []).map((id) => ({ toObjectId: id })) });
  if ((r = p.match(/^\/crm\/v3\/objects\/companies\/(\d+)\?properties=/))) return json({ id: r[1], properties: { name: "Test Surgery" } });
  if (p === "/crm/v3/objects/deals" && m === "POST") return json({ id: "900" });
  if (p === "/crm/v3/objects/leads" && m === "POST") {   // a lead made now exists for the later reads, linked to its contact
    LEADS[99] = { hs_lead_name: body.properties.hs_lead_name, hs_pipeline: body.properties.hs_pipeline, hs_pipeline_stage: "s1", hs_lead_is_open_v2: "true", hs_createdate: "2026-12-11" };
    for (const a of body.associations ?? []) (contLeads[a.to.id] = contLeads[a.to.id] ?? []).push(99);
    return json({ id: "99" });
  }
  if ((r = p.match(/^\/crm\/v4\/objects\/leads\/(\d+)\/associations\/default\/companies\/(\d+)$/)) && m === "PUT") { (compLeads[r[2]] = compLeads[r[2]] ?? []).push(Number(r[1])); return json({}); }
  if (p === "/crm/v3/objects/notes" && m === "POST") return json({ id: "n1" });
  if (p === "/crm/v3/objects/contacts/search") return json({ results: [] });                                  // no contact holds the new address
  if ((r = p.match(/^\/crm\/v4\/objects\/companies\/(\d+)\/associations\/contacts/))) return json({ results: [{ toObjectId: 7 }] });
  if (p === "/crm/v3/objects/contacts/batch/read") return json({ results: [{ id: "7", properties: CONTACTS[7] }] });
  if (p === "/crm/v3/objects/contacts" && m === "POST") return json({ id: "800" });
  if (p.startsWith("/crm/v4/objects/") && m === "PUT") return json({});
  if (p.startsWith("/communication-preferences")) return json({});
  return json({ message: "unexpected " + m + " " + p }, 500);
};
const chain = () => new Proxy(function () {}, { get: (_t, k) => (k === "then" ? (f) => Promise.resolve({ data: [], error: null }).then(f) : chain()), apply: () => chain() });
globalThis.__createClient = () => ({ rpc: async () => ({ data: true, error: null }), auth: { getUser: async () => ({ data: { user: { email: "tester@lalu.co.uk" } } }) }, from: () => chain() });
globalThis.Deno = { env: { get: (k) => ({ HUBSPOT_TOKEN: "t", SUPABASE_URL: "https://u", SUPABASE_ANON_KEY: "a", SUPABASE_SERVICE_ROLE_KEY: "s" })[k] }, serve: (h) => { globalThis.__handler = h; } };

async function load(fn) {
  const ts = fs.readFileSync(new URL(`../supabase/functions/${fn}/index.ts`, import.meta.url), "utf8").replace('import { createClient } from "npm:@supabase/supabase-js@2.45.4";', "const createClient = globalThis.__createClient;");
  const file = path.join(os.tmpdir(), `edge_${fn}_${process.pid}.mjs`);
  fs.writeFileSync(file, stripTypeScriptTypes(ts, { mode: "transform" }));
  await import(pathToFileURL(file).href + "?" + Date.now());
  const h = globalThis.__handler;
  return async (body) => { calls.length = 0; const r = await h(new Request("https://x/", { method: "POST", headers: { authorization: "Bearer t" }, body: JSON.stringify(body) })); return { status: r.status, body: await r.json(), calls: [...calls] }; };
}

const out = {};
const push = await load("hubspot-push");
const deal = { dealname: "Test deal", pipeline: "default", dealstage: "appointmentscheduled", dealtype: "newbusiness", product___service: "eMR+", amount: "100" };
let r = await push({ action: "deal_leads", companyId: "9", primaryContactId: "7" });
out.picker_with_contact = r.body.leads.map((l) => [l.id, l.pipeline, l.stage]);                    // open, no deal; newest first; closed (4) and has-a-deal (2) left out
r = await push({ action: "deal_leads", companyId: "9" });
out.picker_company_only = r.body.leads.map((l) => l.id);
r = await push({ action: "create_deal", ods: "ZZTA", companyId: "9", primaryContactId: "7", deal });
out.no_lead_error = r.body.error; out.no_lead_posted_deal = r.calls.some((c) => c.p === "/crm/v3/objects/deals");
r = await push({ action: "create_deal", ods: "ZZTA", companyId: "9", primaryContactId: "7", leadId: "2", deal });
out.has_deal_error = r.body.error; out.has_deal_posted_deal = r.calls.some((c) => c.p === "/crm/v3/objects/deals");
r = await push({ action: "create_deal", ods: "ZZTA", companyId: "9", primaryContactId: "7", leadId: "4", deal });
out.closed_error = r.body.error;
r = await push({ action: "create_deal", ods: "ZZTA", companyId: "9", primaryContactId: "7", leadId: "1", deal });
const dealPost = r.calls.find((c) => c.p === "/crm/v3/objects/deals"), note = r.calls.find((c) => c.p === "/crm/v3/objects/notes" && String(c.body.properties.hs_note_body).includes("Lead:"));
out.ok_deal = { ok: r.body.ok, leadAssoc: dealPost.body.associations.find((a) => a.to.id === "1")?.types, props: Object.keys(dealPost.body.properties).sort(), leadNowStage: leadStage[1], note: note?.body.properties.hs_note_body, warnings: r.body.warnings };
r = await push({ action: "create_deal", ods: "ZZTC", companyId: "10", primaryContactId: "7", leadId: "3", deal });
out.sbd = { ok: r.body.ok, leadNowStage: leadStage[3], error: r.body.error, warnings: r.body.warnings };
r = await push({ action: "create_lead", ods: "ZZTB", companyId: "9", contactId: "7", name: "New lead", campaign: "Atlas", force: true });
out.create_lead_props = Object.keys(r.calls.find((c) => c.p === "/crm/v3/objects/leads" && c.m === "POST").body.properties).sort();
r = await push({ action: "add_contacts", ods: "ZZTA", companyId: "9", contacts: [{ name: "Christopher Williams", email: "christopher.williams@nhs.net", jobtitle: "PM" }] });
out.profile_add = { created: r.calls.some((c) => c.p === "/crm/v3/objects/contacts" && c.m === "POST"), imported: r.body.contacts.length, warnings: r.body.warnings };
r = await push({ action: "add_contacts", ods: "ZZTA", companyId: "9", contacts: [{ name: "Sam Other", email: "sam.other@nhs.net", jobtitle: "PM" }] });
out.profile_add_different_person = { created: r.calls.some((c) => c.p === "/crm/v3/objects/contacts" && c.m === "POST"), imported: r.body.contacts.length };
const extras = await load("hubspot-extras");
r = await extras({ action: "create_lead", ods: "ZZTB", companyId: "9", contactId: "999", name: "Expansion lead", campaign: "General Group-Network-ICB-PCN-Fed-Expansion-Campaign", pipeline: "1654501563" });
const cl = r.calls.find((c) => c.p === "/crm/v3/objects/leads" && c.m === "POST");
out.extras_create_lead = { ok: r.body.ok, error: r.body.error, props: cl ? Object.keys(cl.body.properties).sort() : null, campaign: cl?.body.properties.prospecting_campaign };
r = await extras({ action: "add_network_contacts", companyId: "9", contacts: [{ name: "Christopher Williams", email: "christopher.williams@nhs.net" }] });
out.network_add = { created: r.calls.some((c) => c.p === "/crm/v3/objects/contacts" && c.m === "POST"), warnings: r.body.warnings };
// the bulk group run for a practice that has no lead: the deal is refused without one, the lead is made for the primary contact (Prospecting, Expansion campaign), then the deal is linked to it
r = await push({ action: "create_deal", ods: "ZZTE", companyId: "11", primaryContactId: "8", leadId: "", deal });
out.bulk = { first_error: r.body.error, deal_posted_first: r.calls.some((c) => c.p === "/crm/v3/objects/deals") };
r = await extras({ action: "create_lead", ods: "ZZTE", companyId: "11", contactId: "8", name: "Group deal lead", ownerId: "1", leadType: "NEW_BUSINESS", campaign: "General Group-Network-ICB-PCN-Fed-Expansion-Campaign", pipeline: "1654501563" });
out.bulk.lead = { ok: r.body.ok, leadId: r.body.leadId, campaign: r.calls.find((c) => c.p === "/crm/v3/objects/leads" && c.m === "POST")?.body.properties.prospecting_campaign };
r = await push({ action: "create_deal", ods: "ZZTE", companyId: "11", primaryContactId: "8", leadId: String(out.bulk.lead.leadId), deal });
out.bulk.deal = { ok: r.body.ok, error: r.body.error, linkedLead: r.calls.find((c) => c.p === "/crm/v3/objects/deals")?.body.associations.some((a) => a.to.id === "99" && a.types[0].associationTypeId === 583) };
console.log(JSON.stringify(out));
