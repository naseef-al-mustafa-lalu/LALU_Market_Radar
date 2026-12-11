// Dashboard -> HubSpot: find a practice's company and deal, read them, write the approved pricing fields, and keep the link.
// The HubSpot token lives only in this function's secrets (HUBSPOT_TOKEN). Callers must be signed in AND on the allowed_users list.
// Only the properties listed below can ever be written, whatever the caller sends.
import { createClient } from "npm:@supabase/supabase-js@2.45.4";

const HS = "https://api.hubapi.com";
const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, content-type, apikey, x-client-info",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};
const reply = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { ...cors, "Content-Type": "application/json" } });

const COMPANY_READ = ["name", "partner_organisation_code", "patient_list_size", "domain"];
const COMPANY_FIND = [...COMPANY_READ, "zip", "address", "city", "website"];
const COMPANY_CREATE = new Set(["name", "partner_organisation_code", "patient_list_size", "address", "city", "county", "zip", "phone", "website", "country", "company_status", "org_type", "operating_status"]);
const COMPANY_STATUS = new Set(["Prospective Customer"]);   // the only status a new company may be created with
const NETWORK_TYPES = new Set(["p145802630_pcns", "p145802630_icbs"]);
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const DEAL_READ = ["dealname", "dealstage", "amount", "size_tier", "size_discount", "speed_discount", "term_length_discount", "term_length_years",
  "total_discount", "referral_discount", "value_per_patient", "actual_value_per_patient_calculated", "patient_list_size", "commercial_model", "contracted_patient_list_size"];
const COMPANY_WRITE = new Set(["patient_list_size"]);
const DEAL_WRITE = new Set(["size_tier", "size_discount", "speed_discount", "term_length_discount", "referral_discount", "term_length_years", "value_per_patient", "commercial_model", "contracted_patient_list_size"]);   // contracted_patient_list_size: the static size the contract was signed for
const COMMERCIAL_MODEL = new Set(["Subscription", "eMR+ SAR Only"]);   // ReportSure - MS - All Reports / ReportSure - MS - SAR Only
const VALUE_PER_PATIENT = new Set(["£0.05", "£0.06", "£0.07", "£0.08", "£0.10"]);

// The four Lalu Care products (created in HubSpot on 20 Oct 2026). Unit price comes from the product; the tool sets quantity, unit discount and term.
const LINE_PRODUCTS = new Set(["440423339237", "440425147578", "440434162881", "440498134244"]);   // All Report annual / monthly, SAR Only annual / monthly
const LINE_READ = ["name", "hs_product_id", "quantity", "price", "discount", "hs_discount_percentage", "amount", "hs_recurring_billing_period", "recurringbillingfrequency",
  "hs_recurring_billing_terms", "hs_recurring_billing_number_of_payments"];
const ASSOC_DEAL_TO_LEAD = 583;   // deal to lead, "Primary", HubSpot defined (lead to deal is 582)
const DEAL_CREATE = new Set(["dealname", "pipeline", "dealstage", "dealtype", "product___service", "hubspot_owner_id", "closedate", "amount"]);
const DEAL_TYPES = new Set(["newbusiness", "New Business GP eMR", "Existing Business - Freemium", "Existing Business - PAYG", "Existing Business - SAR Only", "Existing Business - GP eMR", "Renewal"]);
const WON_STAGES = new Set(["closedwon", "3135979736", "5300015315"]);   // Contract Signed (Sales), Closed Won (Conversion), Renewal Secured
const PRODUCT_SERVICE = new Set(["eMR", "eMR+"]);
const ASSOC_DEAL_TO_COMPANY = 5, ASSOC_DEAL_TO_CONTACT = 3;   // HubSpot-defined association types
const LEAD_PIPELINE = "1654501563", LEAD_STAGE_NEW = "2248591599";   // Prospecting Pipeline, stage New
const LEAD_TO_PRIMARY_CONTACT = 578;   // HubSpot-defined association type: lead -> primary contact
const LEAD_TYPES = new Set(["NEW_BUSINESS", "RE_ATTEMPTING"]);
const LEAD_CAMPAIGNS = new Set(["PCN Prospecting", "ICB April 26", "Field Based Lead", "ICB Prospecting", "Atlas", "General Group-Network-ICB-PCN-Fed-Expansion-Campaign"]);
const NOTE_TO_DEAL = 214;   // HubSpot-defined association type: note -> deal
const REF_MEMBER = "Referred practice", REF_LEAD = "Referring practice";   // labels on the deal-to-deal association
const LINE_TO_DEAL = 20;   // HubSpot-defined association type: line item -> deal

// Pipelines and owners change rarely: keep them for five minutes inside a warm function instance.
const memo = new Map<string, { at: number; v: unknown }>();
async function cached<T>(key: string, fn: () => Promise<T>): Promise<T> {
  const hit = memo.get(key);
  if (hit && Date.now() - hit.at < 300000) return hit.v as T;
  const v = await fn(); memo.set(key, { at: Date.now(), v }); return v;
}

class Fail extends Error { constructor(msg: string, public status = 400) { super(msg); } }

async function hs(path: string, init: RequestInit = {}) {
  const r = await fetch(HS + path, {
    ...init,
    headers: { Authorization: `Bearer ${Deno.env.get("HUBSPOT_TOKEN")}`, "Content-Type": "application/json", ...(init.headers ?? {}) },
  });
  const text = await r.text();
  let body: any = null;
  try { body = text ? JSON.parse(text) : null; } catch { body = { message: text.slice(0, 300) }; }
  if (!r.ok) throw new Fail(`HubSpot ${r.status}: ${body?.message ?? "request failed"}`, r.status === 429 ? 429 : 502);
  return body;
}

// Association labels the account defines between companies (and from a company to the PCN / ICB objects), looked up by name so no id is hard-coded.
// Practice side: "Federation" (member of a federation), "Operating Provider" (run by a group), "Belongs to PCN", "Belongs to ICB". HubSpot adds the inverse label on the other record.
async function assocLabel(toType: string, name: string): Promise<{ category: string; typeId: number } | null> {
  try {
    const r = await cached(`labels:${toType}`, () => hs(`/crm/v4/associations/companies/${toType}/labels`));
    const hit = (r?.results ?? []).find((x: any) => String(x.label ?? "").trim().toLowerCase() === name.toLowerCase());
    return hit ? { category: String(hit.category ?? "USER_DEFINED"), typeId: Number(hit.typeId) } : null;
  } catch (_) { return null; }
}

// The deal -> contact "Primary contact" label (looked up by name, so no id is hard-coded). HubSpot's deal creation form needs one contact carrying it.
async function dealPrimaryLabel(): Promise<{ category: string; typeId: number }> {
  const r = await cached("labels:deals-contacts", () => hs(`/crm/v4/associations/deals/contacts/labels`));
  const hit = (r?.results ?? []).find((x: any) => /^primary\b/i.test(String(x.label ?? "").trim()));
  if (!hit) throw new Fail("HubSpot has no 'Primary contact' association label between deals and contacts, so a primary contact cannot be set. Create it in HubSpot (Settings > Data management > Objects > Deals > Associations).");
  return { category: String(hit.category ?? "USER_DEFINED"), typeId: Number(hit.typeId) };
}

// Company-to-company role labels, so a company can have as many relationships as it needs (HubSpot's Parent Company allows one parent each). Created in the account on first use.
// Each is the label shown on the record that points at the other: a merged practice shows its successor as "Successor Practice" (the successor shows it as "Merged Practice");
// a branch site shows its practice as "Parent Practice" (the practice shows it as "Branch Site").
const ROLE_SUCCESSOR = { label: "Successor Practice", inverse: "Merged Practice", name: "successor_practice" }, ROLE_PARENT = { label: "Parent Practice", inverse: "Branch Site", name: "parent_practice" };
async function ensureRoleLabel(r: { label: string; inverse: string; name: string }): Promise<{ category: string; typeId: number } | null> {
  const hit = await assocLabel("companies", r.label);
  if (hit) return hit;
  try {
    await hs(`/crm/v4/associations/companies/companies/labels`, { method: "POST", body: JSON.stringify({ label: r.label, inverseLabel: r.inverse, name: r.name }) });   // needs the crm.schemas.companies.write scope
    memo.delete("labels:companies");
    return await assocLabel("companies", r.label);
  } catch (_) { return null; }
}

const idOf = (v: unknown) => { const s = String(v ?? ""); if (!/^\d{1,20}$/.test(s)) throw new Fail("Invalid HubSpot id"); return s; };

async function dealsOf(companyId: string) {
  const a = await hs(`/crm/v4/objects/companies/${companyId}/associations/deals?limit=100`);
  const ids = (a?.results ?? []).map((x: any) => String(x.toObjectId));
  if (!ids.length) return [];
  const d = await hs(`/crm/v3/objects/deals/batch/read`, { method: "POST", body: JSON.stringify({ properties: DEAL_READ, inputs: ids.map((id: string) => ({ id })) }) });
  return (d?.results ?? []).map((x: any) => ({ id: x.id, ...x.properties }));
}

async function lineItemsOf(dealId: string) {
  const a = await hs(`/crm/v4/objects/deals/${dealId}/associations/line_items?limit=100`);
  const ids = (a?.results ?? []).map((x: any) => String(x.toObjectId));
  if (!ids.length) return [];
  const d = await hs(`/crm/v3/objects/line_items/batch/read`, { method: "POST", body: JSON.stringify({ properties: LINE_READ, inputs: ids.map((id: string) => ({ id })) }) });
  return (d?.results ?? []).map((x: any) => ({ id: x.id, ...x.properties }));
}

async function contactsOf(companyId: string) {
  const a = await hs(`/crm/v4/objects/companies/${companyId}/associations/contacts?limit=50`);
  const ids = (a?.results ?? []).map((x: any) => String(x.toObjectId));
  if (!ids.length) return [];
  const d = await hs(`/crm/v3/objects/contacts/batch/read`, { method: "POST", body: JSON.stringify({ properties: ["firstname", "lastname", "jobtitle", "email", "lifecyclestage", "hs_email_optout", "hs_email_bad_address"], inputs: ids.map((id: string) => ({ id })) }) });
  return (d?.results ?? []).map((x: any) => ({ id: x.id, ...x.properties }));
}

async function leadsOf(companyId: string) {
  const a = await hs(`/crm/v4/objects/companies/${companyId}/associations/leads?limit=50`);
  const ids = (a?.results ?? []).map((x: any) => String(x.toObjectId));
  if (!ids.length) return [];
  const [d, pipes] = await Promise.all([
    hs(`/crm/v3/objects/leads/batch/read`, { method: "POST", body: JSON.stringify({ properties: ["hs_lead_name", "hs_pipeline", "hs_pipeline_stage", "hs_lead_is_open_v2", "hs_createdate"], inputs: ids.map((id: string) => ({ id })) }) }),
    cached("pipelines:leads", () => hs(`/crm/v3/pipelines/leads`)).catch(() => null),
  ]);
  const stage = new Map<string, string>();
  for (const pl of pipes?.results ?? []) for (const st of pl.stages ?? []) stage.set(String(st.id), `${st.label} (${pl.label})`);
  return (d?.results ?? []).map((x: any) => ({ id: x.id, name: x.properties?.hs_lead_name ?? "Lead", stage: stage.get(String(x.properties?.hs_pipeline_stage)) ?? "", open: String(x.properties?.hs_lead_is_open_v2) !== "false" }));
}

// The stage a lead moves to when a deal is made from it: "Qualified", else "Progressed to Sales" (the Strategic Business Development pipeline has no Qualified stage); null when a pipeline has neither.
// lead-stage:start (tests/test_deal_lead_logic.py runs this block and dealLeads under node)
const qualifiedStage = (stages: any[]): any | null => { const by = (l: string) => stages.find((x: any) => String(x.label).trim().toLowerCase() === l); return by("qualified") ?? by("progressed to sales") ?? null; };

// The leads a new deal can be linked to: open, linked to the company or to the primary contact, and with no deal yet (a lead converts to one deal). The deal's lead source, converting touch, campaign and SDR are copied from this lead by HubSpot's "Deal attribution from primary lead" workflow.
async function dealLeads(companyId: string, contactId?: string) {
  const ids = new Set<string>();
  const from = [`/crm/v4/objects/companies/${companyId}/associations/leads?limit=100`, ...(contactId ? [`/crm/v4/objects/contacts/${contactId}/associations/leads?limit=100`] : [])];
  for (const path of from) { const a = await hs(path).catch(() => null); for (const x of a?.results ?? []) ids.add(String(x.toObjectId)); }
  if (!ids.size) return [];
  const list = [...ids].slice(0, 100);
  const [d, hasDeal, pipes] = await Promise.all([
    hs(`/crm/v3/objects/leads/batch/read`, { method: "POST", body: JSON.stringify({ properties: ["hs_lead_name", "hs_pipeline", "hs_pipeline_stage", "hs_lead_is_open_v2", "hs_createdate"], inputs: list.map((id) => ({ id })) }) }),
    hs(`/crm/v4/associations/leads/deals/batch/read`, { method: "POST", body: JSON.stringify({ inputs: list.map((id) => ({ id })) }) }),
    cached("pipelines:leads", () => hs(`/crm/v3/pipelines/leads`)).catch(() => null),
  ]);
  const withDeal = new Set<string>((hasDeal?.results ?? []).filter((r: any) => (r.to ?? []).length).map((r: any) => String(r.from?.id)));
  const stage = new Map<string, string>(), pipe = new Map<string, string>();
  for (const pl of pipes?.results ?? []) { pipe.set(String(pl.id), pl.label); for (const st of pl.stages ?? []) stage.set(String(st.id), st.label); }
  return (d?.results ?? []).filter((x: any) => String(x.properties?.hs_lead_is_open_v2) !== "false" && !withDeal.has(String(x.id)))
    .map((x: any) => ({ id: String(x.id), name: x.properties?.hs_lead_name ?? "Lead", pipeline: pipe.get(String(x.properties?.hs_pipeline)) ?? "", stage: stage.get(String(x.properties?.hs_pipeline_stage)) ?? "", created: x.properties?.hs_createdate ?? "" }))
    .sort((a: any, b: any) => String(b.created).localeCompare(String(a.created)));
}
// lead-stage:end

// Find-or-create each contact by email and associate it with the company; mirrors the result onto the tool's own contacts table.
// name-match:start (kept identical in hubspot-push and hubspot-extras; tests/test_name_match_shared.py checks both against tests/fixtures/name_match_cases.json)
const nameKey = (s: unknown): string => String(s ?? "").normalize("NFKD").toLowerCase().replace(/[^a-z]/g, "");
function sameOrPartialName(f1: string, l1: string, f2: string, l2: string): "exact" | "partial" | "no" {
  if (!(f1 && l1 && f2 && l2)) return "no";
  if (f1 === f2 && l1 === l2) return "exact";
  const short = f1.length <= f2.length ? f1 : f2, shortL = l1.length <= l2.length ? l1 : l2;
  if ((l1 === l2 && short.length >= 2 && f1.startsWith(short) && f2.startsWith(short)) || (f1 === f2 && shortL.length >= 3 && (l1.includes(l2) || l2.includes(l1)))) return "partial";
  return "no";
}
// The contacts already on the company that are, or may be, the person (by name), whatever address they hold. Never create a second contact for them: the practice flow warns and leaves it to a person.
async function peopleOnCompany(hsCall: (p: string, i?: any) => Promise<any>, companyId: string, name: string): Promise<{ id: string; email: string; how: string }[]> {
  const [first, ...rest] = String(name ?? "").trim().split(/\s+/), f = nameKey(first), l = nameKey(rest.join(" "));
  if (!(f && l)) return [];
  const ids: string[] = []; let after: string | undefined;
  for (let i = 0; i < 20; i++) {
    const d = await hsCall(`/crm/v4/objects/companies/${companyId}/associations/contacts?limit=500${after ? `&after=${after}` : ""}`);
    for (const x of d?.results ?? []) ids.push(String(x.toObjectId));
    after = d?.paging?.next?.after; if (!after) break;
  }
  const out: { id: string; email: string; how: string }[] = [];
  for (let i = 0; i < ids.length; i += 100) {
    const r = await hsCall(`/crm/v3/objects/contacts/batch/read`, { method: "POST", body: JSON.stringify({ properties: ["firstname", "lastname", "email"], inputs: ids.slice(i, i + 100).map((id) => ({ id })) }) });
    for (const x of r?.results ?? []) { const how = sameOrPartialName(f, l, nameKey(x.properties?.firstname), nameKey(x.properties?.lastname)); if (how !== "no") out.push({ id: String(x.id), email: String(x.properties?.email ?? ""), how }); }
  }
  return out;
}
// name-match:end

async function importContacts(admin: any, companyId: string, ods: string, list: any[], warnings: string[], who = "Atlas", companyName = "") {
  const out: any[] = [];
  for (const c of list.slice(0, 10)) {
    const email = String(c.email ?? "").trim().toLowerCase();
    if (!EMAIL_RE.test(email)) { warnings.push(`Skipped a contact without a valid email (${c.name ?? "unnamed"})`); continue; }
    try {
      const found = (await hs(`/crm/v3/objects/contacts/search`, { method: "POST", body: JSON.stringify({ properties: ["email", "createdate"], limit: 1,
        filterGroups: [{ filters: [{ propertyName: "email", operator: "EQ", value: email }] }] }) }))?.results ?? [];
      const [first, ...rest] = String(c.name ?? "").trim().split(/\s+/);
      if (!found[0]) {   // no contact has this address: but the person may already be on the practice under another one. Never make a second contact for them.
        const same = await peopleOnCompany(hs, companyId, String(c.name ?? ""));
        if (same.length) { warnings.push(`Not created: ${c.name ?? email} (${email}) may already be in HubSpot on this practice as ${same.map((x) => `${x.email || "a contact with no email"} (${x.how === "exact" ? "same name" : "similar name"})`).join(", ")}. Check and add the address to that contact if it is the same person.`); continue; }
      }
      const cid = found[0]?.id ?? String((await hs(`/crm/v3/objects/contacts`, { method: "POST", body: JSON.stringify({ properties: { email, firstname: first || undefined, lastname: rest.join(" ") || undefined,
        phone: c.phone || undefined, jobtitle: c.jobtitle || undefined } }) })).id);
      await hs(`/crm/v4/objects/contacts/${cid}/associations/default/companies/${companyId}`, { method: "PUT" });
      out.push({ email, id: cid, existed: !!found[0], name: String(c.name ?? "").trim() });
      await noteOn("contacts", cid, noteBody(who, found[0] ? `linked to ${companyName || "the practice company"} from the practice profile` : `created from the practice profile and linked to ${companyName || "the practice company"}`,
        found[0] ? [] : [`Email: blank → ${email}`, ...(c.name ? [`Name: blank → ${String(c.name).trim()}`] : []), ...(c.jobtitle ? [`Job title: blank → ${c.jobtitle}`] : []), ...(c.phone ? [`Phone: blank → ${c.phone}`] : [])]), warnings);
    } catch (e) { warnings.push(`Contact ${email}: ${(e as Error).message}`); }
  }
  if (out.length) await noteOn("companies", companyId, noteBody(who, `${out.length} contact${out.length > 1 ? "s" : ""} added from the practice profile`, out.map((c) => `${c.name || c.email} (${c.email}): ${c.existed ? "already in HubSpot, linked" : "created"}`)), warnings);
  const now = new Date().toISOString();
  for (const c of out) await admin.from("contacts").update({ hubspot_status: "Imported", hubspot_contact_id: c.id, hubspot_imported_at: now }).eq("ods_code", ods).ilike("email", c.email);
  return out;
}

async function readPair(companyId: string, dealId: string) {
  const [company, deal, dealCompanies, lineItems] = await Promise.all([
    hs(`/crm/v3/objects/companies/${companyId}?properties=${COMPANY_READ.join(",")}`),
    hs(`/crm/v3/objects/deals/${dealId}?properties=${DEAL_READ.join(",")}`),
    hs(`/crm/v4/objects/deals/${dealId}/associations/companies?limit=100`),   // one call proves the deal belongs to the company
    lineItemsOf(dealId).catch(() => null),   // null when the token lacks the line item scope; the dashboard then says so
  ]);
  if (!(dealCompanies?.results ?? []).some((x: any) => String(x.toObjectId) === companyId)) throw new Fail("That deal is not associated with that company");
  return { company: { id: company.id, ...company.properties }, deal: { id: deal.id, ...deal.properties }, lineItems };
}

// The deal-to-deal association labels for a referral group; created once (needs the crm.schemas.deals.write scope), then reused.
async function referralLabelId(): Promise<number> {
  const find = (r: any) => (r?.results ?? []).find((x: any) => x.label === REF_MEMBER);
  let hit = find(await hs(`/crm/v4/associations/deals/deals/labels`));
  if (!hit) { await hs(`/crm/v4/associations/deals/deals/labels`, { method: "POST", body: JSON.stringify({ label: REF_MEMBER, inverseLabel: REF_LEAD, name: "referred_practice" }) });
    hit = find(await hs(`/crm/v4/associations/deals/deals/labels`)); }
  if (!hit) throw new Fail("Could not create the referral group association labels");
  return Number(hit.typeId);
}

// After a pricing write: record the group (or its revert) in our table, put a note on the deal and label the referring practice's deal against each referred practice's deal. Each step only warns on failure.
async function referralFollowUp(admin: any, who: string, ods: string, dealId: string, dealName: string, r: any, warnings: string[]) {
  const now = new Date().toISOString();
  if (r.revert) {
    const { data } = await admin.from("referral_groups").update({ status: "reverted", reverted_at: now, reverted_by: who }).eq("lead_ods", ods).eq("status", "active").select("id");
    if (!data?.length) return { reverted: false };
    await note(dealId, `Referral group discount removed by ${who} on ${now.slice(0, 10)}: the deal is priced for this practice alone again.`, warnings);
    return { reverted: true };
  }
  const members = (Array.isArray(r.members) ? r.members : []).slice(0, 40).map((m: any) => ({ ods: String(m.ods ?? "").toUpperCase().slice(0, 12), name: String(m.name ?? "").slice(0, 120), patients: Number(m.patients) || 0 }));
  if (!members.length) return null;
  const expires = new Date(Date.now() + 90 * 864e5).toISOString();
  await admin.from("referral_groups").update({ status: "reverted", reverted_at: now, reverted_by: who }).eq("lead_ods", ods).eq("status", "active");
  const ins = await admin.from("referral_groups").insert({ lead_ods: ods, lead_deal_id: dealId, members, combined_patients: Number(r.combined) || null, extra_discount: Number(r.extra) || null, created_by: who, expires_at: expires }).select("id").single();
  if (ins.error) warnings.push(`Could not record the group: ${ins.error.message}`);
  const list = members.map((m: any) => `${m.name} (${m.ods}, ${m.patients.toLocaleString()} patients)`).join("; ");
  await note(dealId, `Referral group discount of ${(Number(r.extra) * 100).toFixed(1)}% applied by ${who} on ${now.slice(0, 10)}. Conditional on these practices signing within 90 days (by ${expires.slice(0, 10)}): ${list}. Combined list size ${Number(r.combined).toLocaleString()}. If they do not sign, set Referral Discount back to 0.`, warnings);
  const linked: string[] = [];
  try {
    const typeId = await referralLabelId();
    const { data: links } = await admin.from("hubspot_links").select("ods_code,deal_id").in("ods_code", members.map((m: any) => m.ods));
    for (const l of links ?? []) {
      if (!l.deal_id || String(l.deal_id) === dealId) continue;
      try { await hs(`/crm/v4/objects/deals/${dealId}/associations/deals/${idOf(l.deal_id)}`, { method: "PUT", body: JSON.stringify([{ associationCategory: "USER_DEFINED", associationTypeId: typeId }]) }); linked.push(l.ods_code); }
      catch (e) { warnings.push(`Could not link ${l.ods_code}'s deal: ${(e as Error).message}`); }
    }
    const withDeals = members.map((m: any) => ({ ...m, deal_id: (links ?? []).find((l: any) => l.ods_code === m.ods && linked.includes(l.ods_code))?.deal_id ?? null }));
    if (ins.data?.id) await admin.from("referral_groups").update({ members: withDeals }).eq("id", ins.data.id);
  } catch (e) { warnings.push(`Deal links: ${(e as Error).message}`); }
  return { members: members.length, linked, expires };
}

// A deal for a practice that belongs to an active referral group (created or pushed later) is labelled against the referring practice's deal and gets a short note.
async function linkIntoGroup(admin: any, ods: string, dealId: string, warnings: string[]) {
  const { data: groups } = await admin.from("referral_groups").select("id,lead_ods,lead_deal_id,members,extra_discount,expires_at").eq("status", "active").contains("members", [{ ods }]);
  const done: string[] = [];
  for (const g of groups ?? []) {
    if (!g.lead_deal_id || g.lead_ods === ods || String(g.lead_deal_id) === dealId) continue;
    const mem = (g.members ?? []).find((m: any) => m.ods === ods);
    if (mem?.deal_id && String(mem.deal_id) === dealId) continue;   // already linked
    try {
      await hs(`/crm/v4/objects/deals/${idOf(g.lead_deal_id)}/associations/deals/${dealId}`, { method: "PUT", body: JSON.stringify([{ associationCategory: "USER_DEFINED", associationTypeId: await referralLabelId() }]) });
      await admin.from("referral_groups").update({ members: (g.members ?? []).map((m: any) => m.ods === ods ? { ...m, deal_id: dealId } : m) }).eq("id", g.id);
      await note(dealId, `Referred by practice ${g.lead_ods} (deal ${g.lead_deal_id}) as part of a referral group. The referring practice's referral discount of ${(Number(g.extra_discount) * 100).toFixed(1)}% depends on this practice signing by ${String(g.expires_at ?? "").slice(0, 10)}.`, warnings);
      done.push(g.lead_ods);
    } catch (e) { warnings.push(`Referral group link for ${g.lead_ods}: ${(e as Error).message}`); }
  }
  return done;
}

// Atlas's audit trail: every change it makes to a HubSpot record leaves a note on that record saying who, when, and what changed from and to.
const NOTE_TO: Record<string, number> = { companies: 190, deals: NOTE_TO_DEAL, contacts: 202 };   // HubSpot-defined association types: note -> company / deal / contact
const LABELS: Record<string, string> = { patient_list_size: "Patient List Size", size_tier: "Size tier", size_discount: "Size discount", speed_discount: "Speed discount", term_length_discount: "Term discount",
  referral_discount: "Referral discount", term_length_years: "Term length (years)", value_per_patient: "Value per patient", commercial_model: "Commercial model", contracted_patient_list_size: "Contracted list size", org_type: "Org Type", operating_status: "Operating status",
  partner_organisation_code: "GP ODS Code", dealname: "Deal name", dealstage: "Deal stage", pipeline: "Pipeline", dealtype: "Deal type", product___service: "Product / Service", amount: "Amount", closedate: "Close date", hubspot_owner_id: "Owner", lifecyclestage: "Lifecycle Stage", merger_date: "Merger date", closure_date: "Closure date" };
const esc = (t: unknown) => String(t ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const show = (v: unknown) => (v === null || v === undefined || v === "") ? "blank" : String(v);
const stamp = () => new Date().toISOString().slice(0, 16).replace("T", " ") + " UTC";
// "Label: from → to" for every key whose value changes (numbers compared as numbers, so 12000 and "12000.0" are the same)
const same = (a: unknown, b: unknown) => show(a) === show(b) || (!Number.isNaN(Number(a)) && !Number.isNaN(Number(b)) && show(a) !== "blank" && show(b) !== "blank" && Number(a) === Number(b));
const changes = (before: any, after: Record<string, unknown>): string[] => Object.entries(after).filter(([k, v]) => !same(before?.[k], v)).map(([k, v]) => `${LABELS[k] ?? k}: ${show(before?.[k])} → ${show(v)}`);
const noteBody = (who: string, headline: string, lines: string[] = []) => [esc(`Atlas, ${stamp()}, by ${who}: ${headline}`), ...lines.map((l) => esc("• " + l))].join("<br>");
async function noteOn(obj: string, id: string, body: string, warnings: string[]) {
  try {
    const props = { hs_timestamp: new Date().toISOString(), hs_note_body: body };
    if (NOTE_TO[obj]) await hs(`/crm/v3/objects/notes`, { method: "POST", body: JSON.stringify({ properties: props, associations: [{ to: { id }, types: [{ associationCategory: "HUBSPOT_DEFINED", associationTypeId: NOTE_TO[obj] }] }] }) });
    else { const n = await hs(`/crm/v3/objects/notes`, { method: "POST", body: JSON.stringify({ properties: props }) }); await hs(`/crm/v4/objects/notes/${n.id}/associations/default/${obj}/${id}`, { method: "PUT" }); }
  } catch (e) { warnings.push(`Note not added on ${obj} ${id}: ${(e as Error).message}`); }
}
async function notesBatch(obj: string, items: [string, string][], warnings: string[]) {   // up to 100 notes per call, for the many contacts of an audience push
  for (let i = 0; i < items.length; i += 100) {
    try {
      await hs(`/crm/v3/objects/notes/batch/create`, { method: "POST", body: JSON.stringify({ inputs: items.slice(i, i + 100).map(([id, body]) => ({ properties: { hs_timestamp: new Date().toISOString(), hs_note_body: body },
        associations: [{ to: { id }, types: [{ associationCategory: "HUBSPOT_DEFINED", associationTypeId: NOTE_TO[obj] }] }] })) }) });
    } catch (e) { warnings.push(`Notes not added on ${obj}: ${(e as Error).message}`); }
  }
}
const note = (dealId: string, body: string, warnings: string[]) => noteOn("deals", dealId, body, warnings);

// Sequences belong to HubSpot users: the sequences API wants the user id, which the owners list carries beside the owner id.
async function userIdOf(email: string): Promise<string> {
  const r = await cached(`user:${email.toLowerCase()}`, () => hs(`/crm/v3/owners?email=${encodeURIComponent(email)}&limit=1`));
  const id = r?.results?.[0]?.userId;
  if (!id) throw new Fail(`${email} is not a HubSpot user, so sequences cannot be used as them`);
  return String(id);
}
const CONTACT_SEQ_PROPS = ["hs_sequences_is_enrolled", "hs_sequences_actively_enrolled_count", "hs_sequences_enrolled_count", "hs_latest_sequence_enrolled", "hs_latest_sequence_enrolled_date", "hs_latest_sequence_ended_date",
  "hs_sales_email_last_replied", "hs_sales_email_last_opened", "hs_sales_email_last_clicked", "engagements_last_meeting_booked", "hs_v2_date_entered_marketingqualifiedlead", "hs_email_optout", "hs_email_bad_address"];

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: cors });
  try {
    if (!Deno.env.get("HUBSPOT_TOKEN")) throw new Fail("HUBSPOT_TOKEN secret is not set for this function", 500);
    const supa = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_ANON_KEY")!, {
      global: { headers: { Authorization: req.headers.get("Authorization") ?? "" } },
    });
    const [{ data: allowed, error: aerr }, { data: u }] = await Promise.all([supa.rpc("am_i_allowed"), supa.auth.getUser()]);   // in parallel: both only need the caller's token
    if (aerr || allowed !== true) throw new Fail("Not authorised", 403);
    const who = u?.user?.email ?? "unknown";
    const admin = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);
    const b = await req.json();
    const log = async (row: Record<string, unknown>) => { try { await admin.from("hubspot_activity").insert({ ok: true, ...row }); } catch (_) { /* logging must never block the action */ } };

    if (b.action === "find") {                       // companies by ODS code first, then by name
      const ods = String(b.ods ?? "").trim().toUpperCase().slice(0, 12), name = String(b.name ?? "").trim().slice(0, 100);
      const search = (body: unknown) => hs(`/crm/v3/objects/companies/search`, { method: "POST", body: JSON.stringify({ properties: COMPANY_FIND, limit: 10, ...(body as object) }) });
      const out = new Map<string, any>();
      if (ods) for (const c of (await search({ filterGroups: [{ filters: [{ propertyName: "partner_organisation_code", operator: "EQ", value: ods }] }] }))?.results ?? []) out.set(c.id, { id: c.id, ...c.properties, match: "ODS code" });
      const q = String(b.query ?? name).trim().slice(0, 100);
      if (q) for (const c of (await search({ query: q }))?.results ?? []) if (!out.has(c.id)) out.set(c.id, { id: c.id, ...c.properties, match: "Name" });
      return reply({ companies: [...out.values()] });
    }
    if (b.action === "read") return reply(await readPair(idOf(b.companyId), idOf(b.dealId)));

    if (b.action === "set_list_size") {     // a customer's renewal: write today's list size to the HubSpot company (the company must carry this practice's ODS code)
      const ods = String(b.ods ?? "").trim().toUpperCase(), companyId = idOf(b.companyId), size = Number(b.size);
      if (!/^[A-Z0-9]{3,12}$/.test(ods)) throw new Fail("Invalid ODS code");
      if (!(Number.isInteger(size) && size > 0 && size <= 2000000)) throw new Fail("Invalid list size");
      const co = await hs(`/crm/v3/objects/companies/${companyId}?properties=name,partner_organisation_code,patient_list_size`);
      if (String(co.properties?.partner_organisation_code ?? "").toUpperCase() !== ods) throw new Fail("That HubSpot company does not carry this practice's ODS code");
      await hs(`/crm/v3/objects/companies/${companyId}`, { method: "PATCH", body: JSON.stringify({ properties: { patient_list_size: String(size) } }) });
      await admin.from("gp_practices").update({ hubspot_list_size: size }).eq("ods_code", ods);
      const sizeWarn: string[] = [];
      await noteOn("companies", companyId, noteBody(who, "list size set from the practice profile (an approved NHS figure)", changes(co.properties, { patient_list_size: size })), sizeWarn);
      await log({ actor: who, kind: "list_size", ods_code: ods, target: String(co.properties?.name ?? ""), hubspot_type: "company", hubspot_id: companyId,
        summary: `Set list size on ${co.properties?.name ?? companyId} from ${co.properties?.patient_list_size ?? "blank"} to ${size.toLocaleString()}`, detail: { companyId, before: co.properties?.patient_list_size ?? null, after: size, warnings: sizeWarn } });
      return reply({ ok: true, size, warnings: sizeWarn });
    }
    if (b.action === "entity_change") {     // a merged practice stays in HubSpot as Merged under its successor; a closed code whose site goes on as a branch stays as Closed, and the site gets its own Branch company. Companies are linked for traceability; no ODS code is ever rewritten.
      const mode = String(b.mode ?? ""), ods = String(b.ods ?? "").trim().toUpperCase(), parentOds = String(b.parentOds ?? "").trim().toUpperCase(), companyId = idOf(b.companyId), parentId = idOf(b.parentCompanyId);
      if (!["merged", "branch"].includes(mode)) throw new Fail("Unknown change");
      if (![ods, parentOds].every((c) => /^[A-Z0-9]{3,12}$/.test(c))) throw new Fail("Invalid ODS code");
      if (companyId === parentId) throw new Fail("A company cannot be its own parent");
      const zero = b.zeroSize === true;   // NHS counts this practice at 0 (its patients are with the successor), so HubSpot does too; the old size goes in the note
      const orgType = String(b.orgType ?? "practice"); if (!["practice", "branch_site"].includes(orgType)) throw new Fail("Unsupported Org Type");   // a merged practice whose site goes on as a branch of its successor is a Branch (Site)
      const br = mode === "branch" ? (b.branch ?? {}) : null, branchCode = String(br?.code ?? "").trim().toUpperCase();
      if (br && (!/^[A-Z0-9]{3,12}$/.test(branchCode) || !String(br.name ?? "").trim())) throw new Fail("The branch needs a code and a name");
      const props = "name,partner_organisation_code,org_type,operating_status,hs_parent_company_id,patient_list_size,lifecyclestage,merger_date,closure_date";
      const [co, parent] = await Promise.all([hs(`/crm/v3/objects/companies/${companyId}?properties=${props}`), hs(`/crm/v3/objects/companies/${parentId}?properties=${props}`)]);
      if (String(co.properties?.partner_organisation_code ?? "").toUpperCase() !== ods) throw new Fail("That HubSpot company does not carry this practice's ODS code");
      if (String(parent.properties?.partner_organisation_code ?? "").toUpperCase() !== parentOds) throw new Fail("The parent company does not carry the expected ODS code");
      // The merger process: anything with a successor is Merged with Lifecycle Stage Merged/Closed (not Past Customer), whether its site closes, carries on as a branch of the successor, or its code closed and the site carries on under a new code. Closed is only for a practice that closes with no successor, which never comes through here.
      // A customer's Lifecycle Stage is left alone: the churn workflow enrolls a company whose stage is Customer when its Operating status changes, and sets the stage itself. Writing Merged/Closed first would take the company out of that trigger.
      const opStatus = "merged", LIFECYCLE_MERGED_CLOSED = "6366279924", lifecycle = String(co.properties?.lifecyclestage ?? "").toLowerCase() === "customer" ? null : LIFECYCLE_MERGED_CLOSED;
      const lcText = lifecycle ? " and Lifecycle Stage to Merged/Closed" : " (the Lifecycle Stage is left for the churn workflow, which sets it)";
      // The date the practice stopped (NHS end date, else when the merger was recorded, else today) goes in first; the Operating status is written last, because that change fires the churn workflow, which needs the date in place.
      const { data: dr } = await admin.from("gp_practices").select("operational_end_date,merged_at").eq("ods_code", ods).maybeSingle();
      const eventDate = String(dr?.operational_end_date ?? "").slice(0, 10) || String(dr?.merged_at ?? "").slice(0, 10) || new Date().toISOString().slice(0, 10), dateProp = "merger_date";
      const warnings: string[] = [], day = new Date().toISOString().slice(0, 10), parentName = String(parent.properties?.name ?? parentOds), oldName = String(co.properties?.name ?? ods);
      const toParent = async (childId: string, label: string, roles: { label: string; inverse: string; name: string }[]) => {   // the child company points at the parent with the role labels (any number of relationships); Parent Company is only the fallback when the labels cannot be created
        try {
          const found: { category: string; typeId: number }[] = [];
          for (const r of roles) { const h = await ensureRoleLabel(r); if (h) found.push(h); }
          if (found.length !== roles.length) {
            await hs(`/crm/v4/objects/companies/${childId}/associations/companies/${parentId}`, { method: "PUT", body: JSON.stringify([{ associationCategory: "HUBSPOT_DEFINED", associationTypeId: 14 }]) });   // typeId 14 is "Parent Company" from the child's side
            warnings.push(`${label}: the "${roles.map((r) => r.label).join(" / ")}" association label could not be created (the HubSpot token needs the crm.schemas.companies.write scope), so the Parent Company link was used instead.`);
            return;
          }
          await hs(`/crm/v4/objects/companies/${childId}/associations/companies/${parentId}`, { method: "PUT", body: JSON.stringify(found.map((h) => ({ associationCategory: h.category, associationTypeId: h.typeId }))) });
          const back = await hs(`/crm/v4/objects/companies/${parentId}/associations/companies?limit=500`), mine = (back?.results ?? []).find((x: any) => String(x.toObjectId) === childId);   // the parent's side must carry the inverse labels
          const have = new Set((mine?.associationTypes ?? []).map((t: any) => String(t.label ?? "").trim().toLowerCase()));
          if (!roles.every((r) => have.has(r.inverse.toLowerCase()))) warnings.push(`${label}: linked, but HubSpot does not show "${roles.map((r) => r.inverse).join(" / ")}" on ${parentName}; check the labels in HubSpot.`);
        } catch (e) { warnings.push(`${label} could not be linked to ${parentName}: ${(e as Error).message}`); }
      };
      const coNote = (id: string, text: string) => noteOn("companies", id, text, warnings);   // same helper as everywhere else, on a company, collecting this action's warnings
      await hs(`/crm/v3/objects/companies/${companyId}`, { method: "PATCH", body: JSON.stringify({ properties: { org_type: mode === "merged" ? orgType : "practice", [dateProp]: eventDate, ...(lifecycle ? { lifecyclestage: lifecycle } : {}), ...(zero ? { patient_list_size: "0" } : {}) } }) });
      await toParent(companyId, oldName, mode === "merged" && orgType === "branch_site" ? [ROLE_SUCCESSOR, ROLE_PARENT] : [ROLE_SUCCESSOR]);
      let branchId: string | null = null, created = false, moved = 0;
      if (br) {
        const hit = (await hs(`/crm/v3/objects/companies/search`, { method: "POST", body: JSON.stringify({ properties: ["name"], limit: 3, filterGroups: [{ filters: [{ propertyName: "partner_organisation_code", operator: "EQ", value: branchCode }] }] }) }))?.results ?? [];
        if (hit.some((c: any) => String(c.id) === companyId)) throw new Fail(`This company already carries ${branchCode}`);
        const shared = { org_type: "branch_site", operating_status: "active" };
        if (hit[0]) { branchId = String(hit[0].id); await hs(`/crm/v3/objects/companies/${branchId}`, { method: "PATCH", body: JSON.stringify({ properties: shared }) }); }
        else {
          const cp: Record<string, string> = { ...shared, name: String(br.name).trim().slice(0, 200), partner_organisation_code: branchCode };
          for (const [k, f] of [["address", "address"], ["city", "town"], ["zip", "postcode"], ["phone", "phone"]]) if (String(br[f] ?? "").trim()) cp[k] = String(br[f]).trim().slice(0, 200);
          branchId = String((await hs(`/crm/v3/objects/companies`, { method: "POST", body: JSON.stringify({ properties: cp }) })).id); created = true;
        }
        await toParent(branchId, `Branch ${branchCode}`, [ROLE_PARENT]);
        try { await hs(`/crm/v4/objects/companies/${companyId}/associations/default/companies/${branchId}`, { method: "PUT" }); } catch (e) { warnings.push(`The two companies could not be linked to each other: ${(e as Error).message}`); }
        if (b.moveContacts === true) {   // contacts keep their company; they are also associated with the branch so their emails show on both records
          try {
            const a = await hs(`/crm/v4/objects/companies/${companyId}/associations/contacts?limit=100`);
            for (const x of a?.results ?? []) { try { await hs(`/crm/v4/objects/contacts/${idOf(x.toObjectId)}/associations/default/companies/${branchId}`, { method: "PUT" }); moved++; } catch (_) { /* one contact failing must not stop the rest */ } }
          } catch (e) { warnings.push(`Contacts were not linked to the branch: ${(e as Error).message}`); }
        }
      }
      await hs(`/crm/v3/objects/companies/${companyId}`, { method: "PATCH", body: JSON.stringify({ properties: { operating_status: opStatus } }) });   // last, so the dates, links and branch are all in place when the churn workflow fires
      const text = mode === "merged" ? `Atlas, ${day}, by ${who}: practice ${ods} has merged into ${parentName} (${parentOds}). Operating status set to Merged${lcText}${orgType === "branch_site" ? ", Org Type set to Branch (Site) because its site continues as a branch of the successor," : ""} and linked to ${parentName} with the Successor Practice label${orgType === "branch_site" ? " and the Parent Practice label" : ""}. The company and its history stay here.${zero ? ` List size set to 0 (was ${co.properties?.patient_list_size ?? "blank"}) because its patients are counted at ${parentName}; this stops HubSpot counting them twice.` : ""}`
        : `Atlas, ${day}, by ${who}: practice code ${ods} has closed, but its site continues as ${br.name} (${branchCode}), a branch of ${parentName} (${parentOds}). This company is marked Merged${lifecycle ? " with Lifecycle Stage Merged/Closed" : " (the churn workflow sets the Lifecycle Stage)"} and linked to ${parentName} (Successor Practice) and to the branch company${created ? " (created by Atlas)" : ""}. Its history stays here.${zero ? ` List size set to 0 (was ${co.properties?.patient_list_size ?? "blank"}) because its patients are counted at ${parentName}; this stops HubSpot counting them twice.` : ""}`;
      const diff = changes(co.properties, { org_type: mode === "merged" ? orgType : "practice", [dateProp]: eventDate, operating_status: opStatus, ...(lifecycle ? { lifecyclestage: "Merged/Closed" } : {}), ...(zero ? { patient_list_size: 0 } : {}) });
      await coNote(companyId, esc(text) + (diff.length ? "<br>" + diff.map((l) => esc("• " + l)).join("<br>") : ""));
      if (branchId) await coNote(branchId, esc(`Atlas, ${day}, by ${who}: this branch site took over from the closed practice code ${ods} (${oldName}), which is linked to this company for history. Parent: ${parentName} (${parentOds}).`) + (created ? "<br>" + esc("• Company: not in HubSpot → created by Atlas") : ""));
      const changeNote = (mode === "merged" ? `Merged into ${parentName} (${parentOds}); marked Merged${orgType === "branch_site" ? " and as a Branch (Site)" : ""} and linked to its successor in HubSpot` : `Closed; site continues as ${branchCode}, a branch of ${parentName} (${parentOds}); marked Merged in HubSpot and linked to the successor and the branch company`) + ` on ${day} by ${who}`;
      await admin.from("gp_practices").update({ hubspot_operating_status: opStatus, hubspot_org_type: mode === "merged" ? orgType : "practice", hubspot_successor_company_id: parentId, hubspot_change_note: changeNote, ...(zero ? { hubspot_list_size: 0 } : {}) }).eq("ods_code", ods);
      if (branchId) await admin.from("practice_branches").update({ hubspot_company_id: branchId }).eq("branch_code", branchCode);
      await log({ actor: who, kind: "entity_change", ods_code: ods, target: oldName, hubspot_type: "company", hubspot_id: companyId, summary: changeNote.replace(/ on \d{4}-\d{2}-\d{2} by .*$/, ""),
        detail: { mode, companyId, parentId, branchCode: branchCode || null, branchId, created, contactsLinked: moved, before: co.properties, warnings } });
      return reply({ ok: true, branchId, created, contactsLinked: moved, warnings });
    }
    if (b.action === "write") {
      const ods = String(b.ods ?? "").trim().toUpperCase(), companyId = idOf(b.companyId), dealId = idOf(b.dealId);
      const net = b.network && typeof b.network === "object" && /^[0-9a-f-]{36}$/i.test(String(b.network.orgId ?? "")) ? b.network : null;   // a group, federation, PCN or ICB deal is pushed the same way, with no practice code
      if (!net && !/^[A-Z0-9]{3,12}$/.test(ods)) throw new Fail("Invalid ODS code");
      const dealProps: Record<string, unknown> = {}, companyProps: Record<string, unknown> = {};
      for (const [k, v] of Object.entries(b.deal ?? {})) { if (!DEAL_WRITE.has(k)) throw new Fail(`Not allowed to write deal property ${k}`); dealProps[k] = v; }
      for (const [k, v] of Object.entries(b.company ?? {})) { if (!COMPANY_WRITE.has(k)) throw new Fail(`Not allowed to write company property ${k}`); companyProps[k] = v; }
      for (const k of ["size_discount", "speed_discount", "term_length_discount", "referral_discount"]) if (k in dealProps && !(Number(dealProps[k]) >= 0 && Number(dealProps[k]) <= 1)) throw new Fail(`${k} out of range`);
      if ("value_per_patient" in dealProps && !VALUE_PER_PATIENT.has(String(dealProps.value_per_patient))) throw new Fail("Unsupported Value per Patient option");
      if ("commercial_model" in dealProps && !COMMERCIAL_MODEL.has(String(dealProps.commercial_model))) throw new Fail("Unsupported Commercial Model option");
      if ("term_length_years" in dealProps && !["1", "2", "3"].includes(String(dealProps.term_length_years))) throw new Fail("Term length must be 1, 2 or 3");
      if ("size_tier" in dealProps && !/^Tier [1-5]$/.test(String(dealProps.size_tier))) throw new Fail("Invalid size tier");
      if ("contracted_patient_list_size" in dealProps && !(Number.isInteger(Number(dealProps.contracted_patient_list_size)) && Number(dealProps.contracted_patient_list_size) > 0 && Number(dealProps.contracted_patient_list_size) <= 2000000)) throw new Fail("Invalid contracted list size");
      if ("patient_list_size" in companyProps && !(Number(companyProps.patient_list_size) >= 0)) throw new Fail("Invalid list size");

      const li = b.lineItem ?? null;
      if (li) {
        if (!LINE_PRODUCTS.has(String(li.productId))) throw new Fail("Unsupported product for the line item");
        if (!(Number.isInteger(li.quantity) && li.quantity > 0 && li.quantity <= 2000000)) throw new Fail("Invalid line item quantity");
        if (!(Number(li.netUnit) > 0 && Number(li.netUnit) < 100) || !(Number(li.listUnit) > 0 && Number(li.listUnit) < 100)) throw new Fail("Invalid line item unit price");
        if (li.termMonths != null && ![1, 12, 24, 36].includes(Number(li.termMonths))) throw new Fail("Term must be 1, 12, 24 or 36 months");
        if (!["annually", "monthly"].includes(String(li.frequency)) || !["FIXED", "AUTOMATICALLY_RENEW"].includes(String(li.terms))) throw new Fail("Invalid billing settings");
        if (li.payments != null && !(Number.isInteger(li.payments) && li.payments >= 1 && li.payments <= 36)) throw new Fail("Invalid number of payments");
      }
      const before = await readPair(companyId, dealId);   // also proves the deal belongs to the company
      if (WON_STAGES.has(String(before.deal.dealstage))) throw new Fail("This deal is won, so it is the signed contract and Atlas will not change it. Change it by hand in HubSpot.", 409);
      if (li && before.lineItems == null) throw new Fail("The HubSpot token cannot read line items: add the crm.objects.line_items.read and write scopes (and e-commerce for products). Nothing was written.");
      if (Object.keys(companyProps).length) await hs(`/crm/v3/objects/companies/${companyId}`, { method: "PATCH", body: JSON.stringify({ properties: companyProps }) });
      if (Object.keys(dealProps).length) await hs(`/crm/v3/objects/deals/${dealId}`, { method: "PATCH", body: JSON.stringify({ properties: dealProps }) });

      const noteWarn: string[] = [];
      const dealLines = changes(before.deal, dealProps), pushed = "pricing pushed from the Atlas pricing tool";
      if (Object.keys(companyProps).length) await noteOn("companies", companyId, noteBody(who, pushed + " (company)", changes(before.company, companyProps)), noteWarn);
      let lineResult: any = null, lineLines: string[] = [];
      if (li) {
        const ours = before.lineItems.filter((x: any) => LINE_PRODUCTS.has(String(x.hs_product_id)));
        if (ours.length > 1) throw new Fail("This deal has more than one Lalu Care line item. Remove the extras in HubSpot first.");
        const billing = { ...(li.termMonths != null ? { hs_recurring_billing_period: `P${Number(li.termMonths)}M` } : {}), recurringbillingfrequency: String(li.frequency), hs_recurring_billing_terms: String(li.terms),   // everyone is billed monthly; Annual or Monthly is the product, so no period is set unless one is sent
         
          ...(li.payments != null ? { hs_recurring_billing_number_of_payments: String(li.payments) } : {}) };
        let lineId: string, action: string;
        if (ours.length && String(ours[0].hs_product_id) === String(li.productId)) {
          lineId = ours[0].id; action = "updated";
          await hs(`/crm/v3/objects/line_items/${lineId}`, { method: "PATCH", body: JSON.stringify({ properties: { quantity: String(li.quantity), price: String(li.listUnit), ...billing } }) });
        } else {
          if (ours.length) { await hs(`/crm/v3/objects/line_items/${ours[0].id}`, { method: "DELETE" }); }   // the tool's own line, for a different product
          const c = await hs(`/crm/v3/objects/line_items`, { method: "POST", body: JSON.stringify({ properties: { hs_product_id: String(li.productId), quantity: String(li.quantity), price: String(li.listUnit), ...billing },
            associations: [{ to: { id: dealId }, types: [{ associationCategory: "HUBSPOT_DEFINED", associationTypeId: LINE_TO_DEAL }] }] }) });
          lineId = String(c.id); action = ours.length ? "replaced" : "created";
        }
        const unit = Number(li.listUnit);   // the price is written explicitly, per patient per month, so it never depends on the product's own price or on what someone later edited
        const discountPct = unit > 0 ? Math.round(Math.max(0, 1 - Number(li.netUnit) / unit) * 1e6) / 1e4 : 0;   // the discount is a percentage, as HubSpot holds it: the calculator's net price off the list price
        await hs(`/crm/v3/objects/line_items/${lineId}`, { method: "PATCH", body: JSON.stringify({ properties: { hs_discount_percentage: String(discountPct), discount: "" } }) });
        lineResult = { id: lineId, action, unit, discountPct };
        const old = action === "updated" ? ours[0] : null;
        lineLines = [`Line item ${action}${action === "replaced" && ours[0] ? ` (was ${ours[0].name ?? ours[0].hs_product_id})` : ""}`, ...changes(old ?? {}, { quantity: li.quantity, price: unit, hs_discount_percentage: discountPct, recurringbillingfrequency: li.frequency, hs_recurring_billing_terms: li.terms, ...(li.termMonths != null ? { hs_recurring_billing_period: `P${Number(li.termMonths)}M` } : {}) })
          .map((l) => l.replace(/^quantity:/, "Patients:").replace(/^price:/, "List price p/patient/month:").replace(/^hs_discount_percentage:/, "Discount %:").replace(/^recurringbillingfrequency:/, "Billing frequency:").replace(/^hs_recurring_billing_terms:/, "Billing terms:").replace(/^hs_recurring_billing_period:/, "Billing period:"))];
      }
      if (dealLines.length || lineLines.length) await noteOn("deals", dealId, noteBody(who, pushed, [...dealLines, ...lineLines]), noteWarn);
      if (net) await admin.from("hubspot_network_deals").upsert({ deal_id: dealId, org_id: String(net.orgId), company_id: companyId, deal_name: before.deal.dealname ?? null }).then(() => null, () => null);
      else await admin.from("hubspot_links").upsert({ ods_code: ods, company_id: companyId, company_name: before.company.name ?? null, deal_id: dealId, deal_name: before.deal.dealname ?? null,
        linked_by: who, linked_at: new Date().toISOString(), last_pushed_at: new Date().toISOString() }, { onConflict: "ods_code" });
      await log({ actor: who, kind: "push", ods_code: net ? null : ods, target: before.deal.dealname ?? before.company.name ?? null, hubspot_type: "deal", hubspot_id: dealId,
        summary: `Pushed pricing to ${before.deal.dealname ?? "deal"}: ${Object.keys(dealProps).length} deal field(s)${Object.keys(companyProps).length ? ", company list size" : ""}${lineResult ? `, line item ${lineResult.action}` : ""}`,
        detail: { companyId, dealId, before: { company: before.company, deal: before.deal, lineItems: before.lineItems }, written: { company: companyProps, deal: dealProps, lineItem: li, lineResult } } });
      const warnings: string[] = [...noteWarn];
      const grouped = net || b.referral ? [] : await linkIntoGroup(admin, ods, dealId, warnings).catch(() => []);
      const referral = !net && b.referral ? await referralFollowUp(admin, who, ods, dealId, String(before.deal.dealname ?? "deal"), b.referral, warnings).catch((e) => { warnings.push(`Referral group: ${(e as Error).message}`); return null; }) : null;
      return reply({ ok: true, ...(await readPair(companyId, dealId)), referral, grouped, warnings });
    }
    if (b.action === "create_company" || b.action === "link_company") {
      const ods = String(b.ods ?? "").trim().toUpperCase();
      if (!/^[A-Z0-9]{3,12}$/.test(ods)) throw new Fail("Invalid ODS code");
      const warnings: string[] = [];
      const existing = (await hs(`/crm/v3/objects/companies/search`, { method: "POST", body: JSON.stringify({ properties: COMPANY_FIND, limit: 5,
        filterGroups: [{ filters: [{ propertyName: "partner_organisation_code", operator: "EQ", value: ods }] }] }) }))?.results ?? [];
      if (existing.length) throw new Fail(`A HubSpot company with ODS code ${ods} already exists (${existing[0].properties?.name ?? existing[0].id}). Run the HubSpot sync to link it.`);
      let companyId: string;
      if (b.action === "link_company") {      // give an existing company with no ODS code its GP ODS Code, so the sync links it
        companyId = idOf(b.companyId);
        const cur = await hs(`/crm/v3/objects/companies/${companyId}?properties=partner_organisation_code,name`);
        if (cur.properties?.partner_organisation_code) throw new Fail("That company already has a GP ODS Code");
        await hs(`/crm/v3/objects/companies/${companyId}`, { method: "PATCH", body: JSON.stringify({ properties: { partner_organisation_code: ods } }) });
        await noteOn("companies", companyId, noteBody(who, "linked to its NHS practice record in Atlas", changes(cur.properties, { partner_organisation_code: ods })), warnings);
      } else {
        const props: Record<string, unknown> = {};
        for (const [k, v] of Object.entries(b.company ?? {})) { if (!COMPANY_CREATE.has(k)) throw new Fail(`Not allowed to set company property ${k}`); if (v !== null && v !== "") props[k] = v; }
        if (!props.name || String(props.partner_organisation_code ?? "").toUpperCase() !== ods) throw new Fail("A name and the matching GP ODS Code are required");
        if (props.company_status && !COMPANY_STATUS.has(String(props.company_status))) throw new Fail("Unsupported Company Status for a new company");
        props.partner_organisation_code = ods;
        props.org_type = "practice"; props.operating_status = "active";   // a practice Atlas adds is an active practice: fixed here, whatever the browser sent (the sync's alignment check expects these)
        companyId = String((await hs(`/crm/v3/objects/companies`, { method: "POST", body: JSON.stringify({ properties: props }) })).id);
        await noteOn("companies", companyId, noteBody(who, "company created from the practice profile", changes({}, props)), warnings);
      }
      const done: any = { companyId, contacts: [] as any[], networks: [] as string[] };
      done.contacts = await importContacts(admin, companyId, ods, Array.isArray(b.contacts) ? b.contacts : [], warnings, who, String((b.company ?? {}).name ?? ""));
      for (const n of (Array.isArray(b.networks) ? b.networks : []).slice(0, 4)) {
        if (!NETWORK_TYPES.has(String(n.type))) continue;
        try {
          const lab = await assocLabel(String(n.type), n.type === "p145802630_pcns" ? "Belongs to PCN" : "Belongs to ICB");   // the practice's own label; without it the default association is used
          if (lab) await hs(`/crm/v4/objects/companies/${companyId}/associations/${n.type}/${idOf(n.id)}`, { method: "PUT", body: JSON.stringify([{ associationCategory: lab.category, associationTypeId: lab.typeId }]) });
          else { await hs(`/crm/v4/objects/companies/${companyId}/associations/default/${n.type}/${idOf(n.id)}`, { method: "PUT" }); warnings.push(`No "Belongs to ${n.type === "p145802630_pcns" ? "PCN" : "ICB"}" label found: used the default association.`); }
          done.networks.push(`${n.type}:${n.id}`);
          await noteOn("companies", companyId, noteBody(who, `associated with a ${n.type === "p145802630_pcns" ? "PCN" : "ICB"} record`, [`${n.type === "p145802630_pcns" ? "PCN" : "ICB"}: blank → ${String(n.name ?? n.id)}`]), warnings);
        }
        catch (e) { warnings.push(`Association to ${n.type === "p145802630_pcns" ? "PCN" : "ICB"} record: ${(e as Error).message}`); }
      }
      const now = new Date().toISOString();
      await admin.from("gp_practices").update({ hubspot_company_id: companyId, hubspot_company_imported_at: now, hubspot_synced_at: now, ...(b.action === "create_company" ? { hubspot_org_type: "practice", hubspot_operating_status: "active" } : {}) }).eq("ods_code", ods);
      await log({ actor: who, kind: b.action, ods_code: ods, target: String((b.company ?? {}).name ?? ""), hubspot_type: "company", hubspot_id: companyId,
        summary: b.action === "create_company" ? `Created company ${(b.company ?? {}).name ?? ods} with ${done.contacts.length} contact(s) and ${done.networks.length} PCN/ICB association(s)` : `Linked existing company ${companyId} to ${ods}`,
        detail: { done, warnings, company: b.company ?? null } });
      return reply({ ok: true, ...done, warnings });
    }
    if (b.action === "hub") {               // everything the company page shows in one call: company, its contacts, leads and deals
      const companyId = idOf(b.companyId);
      const [company, contacts, deals, leads] = await Promise.all([
        hs(`/crm/v3/objects/companies/${companyId}?properties=${COMPANY_READ.join(",")}`), contactsOf(companyId), dealsOf(companyId), leadsOf(companyId).catch(() => null)]);
      return reply({ company: { id: company.id, ...company.properties }, contacts, deals, leads });   // leads is null when the token cannot read them
    }
    if (b.action === "sequences") {        // the sequences a HubSpot user can use, for choosing an audience's sequence
      const email = String(b.sender ?? who).trim(), uid = await userIdOf(email), out: any[] = [];
      let after: string | undefined;
      for (let i = 0; i < 10; i++) {
        const r = await hs(`/automation/v4/sequences?userId=${uid}&limit=100${after ? `&after=${after}` : ""}`);
        for (const x of r?.results ?? []) out.push({ id: String(x.id), name: x.name });
        after = r?.paging?.next?.after; if (!after) break;
      }
      return reply({ sender: email, sequences: out.sort((x, y) => String(x.name).localeCompare(String(y.name))) });
    }
    if (b.action === "sequence_status") {   // is each sequence visible to its sender in HubSpot, and does it have steps
      const ids = [...new Set((Array.isArray(b.sequences) ? b.sequences : []).map((x: any) => `${x.id}|${x.sender ?? ""}`))].slice(0, 20), out: Record<string, any> = {};
      for (const key of ids) {
        const [id, sender] = key.split("|"); const email = sender || who;
        try {
          const uid = await userIdOf(email), d = await hs(`/automation/v4/sequences/${idOf(id)}?userId=${uid}`);
          const steps = Array.isArray(d?.steps) ? d.steps.length : null;
          out[id] = steps === 0 ? { state: "empty", sender: email } : { state: "ready", steps, sender: email, name: d?.name ?? null };
        } catch (e) { out[id] = { state: (e as Fail).status === 502 && /404|not found/i.test((e as Error).message) ? "missing" : "error", message: (e as Error).message.slice(0, 160), sender: email }; }
      }
      return reply({ status: out });
    }
    if (b.action === "audience_push") {     // approved contacts: into the audience's HubSpot list, and (when asked) into its sequence
      const { data: a } = await admin.from("audiences").select("*").eq("id", String(b.audienceId ?? "")).eq("archived", false).maybeSingle();
      if (!a) throw new Fail("Audience not found");
      const ids = [...new Set((Array.isArray(b.contactIds) ? b.contactIds : []).map(idOf))].slice(0, 200);
      if (!ids.length) throw new Fail("No contacts to add");
      const warnings: string[] = [], results: Record<string, string> = {};
      let listId = a.hubspot_list_id as string | null;
      if (!listId) {
        const mk = (name: string) => hs(`/crm/v3/lists`, { method: "POST", body: JSON.stringify({ name, objectTypeId: "0-1", processingType: "MANUAL" }) });
        let made: any;
        try { made = await mk(`Atlas: ${a.name}`); } catch (_) { made = await mk(`Atlas: ${a.name} (${String(a.id).slice(0, 6)})`); }
        listId = String(made?.list?.listId ?? made?.listId);
        if (!listId || listId === "undefined") throw new Fail("HubSpot did not return the new list id");
        await admin.from("audiences").update({ hubspot_list_id: listId }).eq("id", a.id);
      }
      const perContact: Record<string, string[]> = {};
      let listed = false;
      try { await hs(`/crm/v3/lists/${listId}/memberships/add`, { method: "PUT", body: JSON.stringify(ids) }); listed = true; for (const id of ids) perContact[id] = [`HubSpot list "Atlas: ${a.name}": not a member → added`]; } catch (e) { warnings.push(`Could not add to the HubSpot list: ${(e as Error).message}`); }
      if (b.enrol === true) {
        const { data: test } = await admin.from("audience_tests").select("*").eq("audience_id", a.id).eq("status", "running").maybeSingle();
        if (test ? !(test.seq_a_id && test.seq_b_id) : !a.sequence_id) throw new Fail(test ? "This audience's test needs both sequences" : "Choose a sequence for this audience first");
        const sender = String((test ? test.sequence_sender : a.sequence_sender) || who), uid = await userIdOf(sender), now = new Date().toISOString();
        const { data: have } = test ? await admin.from("audience_members").select("contact_id,arm").eq("test_id", test.id) : { data: [] };
        const arms: Record<string, string> = Object.fromEntries((have ?? []).filter((x: any) => x.arm).map((x: any) => [x.contact_id, x.arm]));
        const count = { a: Object.values(arms).filter((x) => x === "a").length, b: Object.values(arms).filter((x) => x === "b").length };
        for (const id of ids) {
          let arm: string | null = null, seq = String(a.sequence_id);
          if (test) {   // keep a contact's earlier arm; otherwise give the arm furthest below its target share, so the split stays balanced
            arm = arms[id] ?? ((count.a + 1) / test.split_a <= (count.b + 1) / (100 - test.split_a) ? "a" : "b");
            if (!arms[id]) count[arm as "a" | "b"]++;
            seq = String(arm === "a" ? test.seq_a_id : test.seq_b_id);
          }
          try {
            await hs(`/automation/v4/sequences/enrollments?userId=${uid}`, { method: "POST", body: JSON.stringify({ sequenceId: seq, contactId: id, senderEmail: sender }) });
            results[id] = "enrolled";
            (perContact[id] = perContact[id] ?? []).push(`Sequence ${seq}${arm ? ` (test arm ${arm.toUpperCase()})` : ""}: not enrolled → enrolled as ${sender}`);
            await admin.from("audience_members").update({ state: "enrolled", enrolled_at: now, hubspot_note: null, ...(test ? { test_id: test.id, arm } : {}) }).eq("audience_id", a.id).eq("contact_id", id);
          } catch (e) { results[id] = (e as Error).message; if (test && !arms[id]) count[arm as "a" | "b"]--; await admin.from("audience_members").update({ hubspot_note: (e as Error).message.slice(0, 300) }).eq("audience_id", a.id).eq("contact_id", id); }
        }
      }
      await notesBatch("contacts", Object.entries(perContact).map(([id, lines]) => [id, noteBody(who, `audience "${a.name}" pushed from Atlas`, lines)] as [string, string]), warnings);
      return reply({ ok: true, listId, listed, results, warnings });
    }
    if (b.action === "audience_stats") {    // contact-level sequence and sales email fields for the performance view
      const ids = [...new Set((Array.isArray(b.contactIds) ? b.contactIds : []).map(idOf))].slice(0, 500), out: Record<string, any> = {};
      for (let i = 0; i < ids.length; i += 100) {
        const d = await hs(`/crm/v3/objects/contacts/batch/read`, { method: "POST", body: JSON.stringify({ properties: CONTACT_SEQ_PROPS, inputs: ids.slice(i, i + 100).map((id) => ({ id })) }) });
        for (const x of d?.results ?? []) out[x.id] = x.properties;
      }
      return reply({ contacts: out });
    }
    if (b.action === "contacts") return reply({ contacts: await contactsOf(idOf(b.companyId)) });   // a company's contacts with their email status, for the Audiences review
    if (b.action === "add_contacts") {
      const ods = String(b.ods ?? "").trim().toUpperCase(), companyId = idOf(b.companyId), warnings: string[] = [];
      if (!/^[A-Z0-9]{3,12}$/.test(ods)) throw new Fail("Invalid ODS code");
      const co = await hs(`/crm/v3/objects/companies/${companyId}?properties=name`);
      const done = await importContacts(admin, companyId, ods, Array.isArray(b.contacts) ? b.contacts : [], warnings, who, String(co.properties?.name ?? ""));
      await log({ actor: who, kind: "add_contacts", ods_code: ods, target: String(co.properties?.name ?? ""), hubspot_type: "company", hubspot_id: companyId,
        summary: `Added ${done.length} contact(s) to ${co.properties?.name ?? companyId}`, detail: { done, warnings } });
      return reply({ ok: true, contacts: done, warnings });
    }
    if (b.action === "deal_prefill") {      // what the create forms need: pipelines and stages, owners and the signed-in user's owner (and, unless noContacts, the company's contacts); fetched in parallel
      const companyId = idOf(b.companyId), warnings: string[] = [];
      const contactsP = b.noContacts === true ? Promise.resolve([]) : (async () => {
        const a = await hs(`/crm/v4/objects/companies/${companyId}/associations/contacts?limit=10`);
        const ids = (a?.results ?? []).map((x: any) => String(x.toObjectId)).slice(0, 5);
        return ids.length ? ((await hs(`/crm/v3/objects/contacts/batch/read`, { method: "POST", body: JSON.stringify({ properties: ["firstname", "lastname", "jobtitle", "email"], inputs: ids.map((id: string) => ({ id })) }) }))?.results ?? []).map((c: any) => ({ id: c.id, ...c.properties })) : [];
      })();
      const pipelinesP = cached("pipelines:deals", () => hs(`/crm/v3/pipelines/deals`)).then((r) => (r?.results ?? []).map((p: any) => ({ id: p.id, label: p.label, stages: (p.stages ?? []).sort((x: any, y: any) => x.displayOrder - y.displayOrder).map((s: any) => ({ id: s.id, label: s.label, closed: String(s.metadata?.isClosed) === "true" })) })));
      const ownersP = cached("owners", () => hs(`/crm/v3/owners?limit=100&archived=false`)).then((r) => (r?.results ?? []).map((o: any) => ({ id: String(o.id), name: `${o.firstName ?? ""} ${o.lastName ?? ""}`.trim() || o.email, email: o.email }))).catch(() => null);
      const [contacts, pipelines, owners] = await Promise.all([contactsP, pipelinesP, ownersP]);
      let ownerId: string | null = null;
      if (owners) {
        ownerId = owners.find((o: any) => o.email?.toLowerCase() === who.toLowerCase())?.id ?? null;
        if (!ownerId) warnings.push(`No HubSpot owner matches ${who}; choose one or leave the deal unassigned.`);
      } else warnings.push("Owners could not be read: add the crm.objects.owners.read scope to the HubSpot token.");
      return reply({ contacts, pipelines, owners, ownerId, warnings });
    }
    if (b.action === "create_company_for_network") {   // a federation or provider group has no ODS code: a company named for it, marked Federation where that is what it is
      const name = String(b.name ?? "").trim().slice(0, 200), kind = String(b.kind ?? "");
      if (!name) throw new Fail("A name is required");
      if (!["federation", "group", "pcn", "icb"].includes(kind)) throw new Fail("Unknown network");
      const orgType = kind === "federation" ? "federation" : kind === "group" ? "Group" : null;   // the Org Types the HubSpot sync looks for
      if (b.companyId) {   // an existing company chosen from the search: give it the Org Type the sync needs when it has none
        const id = idOf(b.companyId), cur = await hs(`/crm/v3/objects/companies/${id}?properties=name,org_type`), w: string[] = [];
        if (orgType && !cur.properties?.org_type) {
          await hs(`/crm/v3/objects/companies/${id}`, { method: "PATCH", body: JSON.stringify({ properties: { org_type: orgType } }) });
          await noteOn("companies", id, noteBody(who, `Org Type set from Atlas for the ${kind} ${name}`, changes({}, { org_type: orgType })), w);
          await log({ actor: who, kind: "create_company", target: name, hubspot_type: "company", hubspot_id: id, summary: `Set Org Type ${orgType} on ${cur.properties?.name ?? id}`, detail: { orgType } });
        }
        return reply({ ok: true, companyId: id, existing: true, warnings: w });
      }
      const same = ((await hs(`/crm/v3/objects/companies/search`, { method: "POST", body: JSON.stringify({ properties: ["name"], limit: 10, query: name }) }))?.results ?? []).find((c: any) => String(c.properties?.name ?? "").trim().toLowerCase() === name.toLowerCase());
      if (same) return reply({ ok: false, existing: [{ id: String(same.id), name: same.properties?.name }] });   // the caller chooses to use it
      const props: Record<string, unknown> = { name, company_status: "Prospective Customer", ...(orgType ? { org_type: orgType } : {}) };
      const id = String((await hs(`/crm/v3/objects/companies`, { method: "POST", body: JSON.stringify({ properties: props }) })).id), warnings: string[] = [];
      await noteOn("companies", id, noteBody(who, `company created for the ${kind} ${name} from its Atlas network profile`, changes({}, props)), warnings);
      await log({ actor: who, kind: "create_company", target: name, hubspot_type: "company", hubspot_id: id, summary: `Created company ${name} for the ${kind}`, detail: { properties: props, warnings } });
      return reply({ ok: true, companyId: id, warnings });
    }
    if (b.action === "link_network_members") {   // practices to a federation / operating group company, with the account's labels: Federation / Member Practice, Operating Provider / Operated Practice
      const companyId = idOf(b.companyId), kind = String(b.kind ?? ""), warnings: string[] = [];
      if (!["federation", "group"].includes(kind)) throw new Fail("Only a federation or a group has member practices");
      const ids = [...new Set((Array.isArray(b.memberCompanyIds) ? b.memberCompanyIds : []).map(idOf))].filter((i) => i !== companyId).slice(0, 300);
      if (!ids.length) return reply({ ok: true, linked: 0, labelled: true, warnings });
      const co = await hs(`/crm/v3/objects/companies/${companyId}?properties=name,org_type`);
      const labelName = kind === "federation" ? "Federation" : "Operating Provider", lab = await assocLabel("companies", labelName);
      if (!lab) warnings.push(`No "${labelName}" association label found: the practices were linked without a label.`);
      let linked = 0;
      for (let i = 0; i < ids.length; i += 100) {
        try {
          await hs(`/crm/v4/associations/companies/companies/batch/${lab ? "create" : "associate/default"}`, { method: "POST", body: JSON.stringify({ inputs: ids.slice(i, i + 100).map((id) => ({ from: { id }, to: { id: companyId },
            ...(lab ? { types: [{ associationCategory: lab.category, associationTypeId: lab.typeId }] } : {}) })) }) });
          linked += Math.min(100, ids.length - i);
        } catch (e) { warnings.push(`Some practices were not linked: ${(e as Error).message}`); }
      }
      if (lab && linked) {   // read one link back from the network's side: it must carry the inverse label, otherwise say so rather than leave a reversed relationship unnoticed
        try {
          const back = await hs(`/crm/v4/objects/companies/${companyId}/associations/companies?limit=500`), want = kind === "federation" ? "member practice" : "operated practice";
          const mine = (back?.results ?? []).filter((x: any) => ids.includes(String(x.toObjectId)));
          const ok = mine.some((x: any) => (x.associationTypes ?? []).some((t: any) => String(t.label ?? "").trim().toLowerCase() === want));
          if (mine.length && !ok) warnings.push(`The practices were linked, but HubSpot does not show them as "${kind === "federation" ? "Member Practice" : "Operated Practice"}" on ${co.properties?.name ?? "the company"}: check the labels in HubSpot.`);
        } catch (_) { /* the check is a courtesy */ }
      }
      await noteOn("companies", companyId, noteBody(who, `${linked} practice${linked === 1 ? "" : "s"} linked from its Atlas network profile${lab ? ` (label ${labelName} / ${kind === "federation" ? "Member Practice" : "Operated Practice"})` : " (no label)"}`, []), warnings);
      await log({ actor: who, kind: "link_network_members", target: String(co.properties?.name ?? companyId), hubspot_type: "company", hubspot_id: companyId, summary: `Linked ${linked} practice(s) to ${co.properties?.name ?? companyId} as ${lab ? labelName : "plain associations"}`, detail: { companyId, kind, label: lab, count: ids.length, warnings } });
      return reply({ ok: true, linked, labelled: !!lab, warnings });
    }
    if (b.action === "create_deal") {
      const net = b.network && typeof b.network === "object" ? b.network : null;   // a deal for a whole network (federation, group, PCN, ICB) instead of one practice
      const ods = String(b.ods ?? "").trim().toUpperCase(), companyId = idOf(b.companyId);
      if (net) { if (!["pcn", "icb", "group", "federation"].includes(String(net.kind)) || !String(net.name ?? "").trim()) throw new Fail("Unknown network"); }
      else if (!/^[A-Z0-9]{3,12}$/.test(ods)) throw new Fail("Invalid ODS code");
      const props: Record<string, unknown> = {};
      for (const [k, v] of Object.entries(b.deal ?? {})) { if (!DEAL_CREATE.has(k)) throw new Fail(`Not allowed to set deal property ${k}`); if (v !== null && v !== "") props[k] = v; }
      if (!String(props.dealname ?? "").trim()) throw new Fail("A deal name is required");
      props.dealname = String(props.dealname).slice(0, 200);
      const pipes = ((await cached("pipelines:deals", () => hs(`/crm/v3/pipelines/deals`)))?.results ?? []);
      const pipe = pipes.find((p: any) => p.id === String(props.pipeline));
      if (!pipe || !(pipe.stages ?? []).some((s: any) => s.id === String(props.dealstage))) throw new Fail("Pick a valid pipeline and stage");
      if (props.dealtype && !DEAL_TYPES.has(String(props.dealtype))) throw new Fail("Unsupported deal type");
      if (props.product___service && !PRODUCT_SERVICE.has(String(props.product___service))) throw new Fail("Unsupported product / service");
      if (props.hubspot_owner_id) props.hubspot_owner_id = idOf(props.hubspot_owner_id);
      if (props.amount != null && !(Number(props.amount) >= 0 && Number(props.amount) < 100000000)) throw new Fail("Invalid amount");
      if (props.closedate && Number.isNaN(Date.parse(String(props.closedate)))) throw new Fail("Invalid close date");
      props.deal_currency_code = "GBP";
      if (!b.primaryContactId) throw new Fail("Pick a primary contact: every new deal needs one");
      const primaryId = idOf(b.primaryContactId);
      // A company with an open deal gets that deal updated, not a second one: say so and let the caller choose (allowAnother) only on purpose.
      if (b.allowAnother !== true) {
        const closedStage = new Set<string>(); for (const pl of pipes) for (const st of pl.stages ?? []) if (String(st.metadata?.isClosed) === "true") closedStage.add(String(st.id));
        const open = (await dealsOf(companyId)).filter((x: any) => x.dealstage && !closedStage.has(String(x.dealstage)) && !WON_STAGES.has(String(x.dealstage)));
        if (open.length) return reply({ ok: false, existing: open.map((x: any) => ({ id: String(x.id), dealname: x.dealname ?? "Deal", dealstage: x.dealstage, amount: x.amount ?? null })) });
      }
      if (!b.leadId) throw new Fail("Pick an open lead for this practice: every new deal is linked to one (create the lead first if there is none)");
      const leadId = idOf(b.leadId);
      const lead = (await dealLeads(companyId, primaryId)).find((l: any) => l.id === leadId);
      if (!lead) throw new Fail("Pick an open lead for this practice: that lead is closed, already has a deal, or is not linked to this company or its primary contact");
      const contactIds = [primaryId, ...(Array.isArray(b.contactIds) ? b.contactIds : []).map(idOf).filter((x: string) => x !== primaryId)].slice(0, 5);
      const primaryLabel = await dealPrimaryLabel();
      const co = await hs(`/crm/v3/objects/companies/${companyId}?properties=name`);   // proves the company exists
      const onCompany = await hs(`/crm/v4/objects/contacts/${primaryId}/associations/companies?limit=100`);
      if (!(onCompany?.results ?? []).some((x: any) => String(x.toObjectId) === companyId)) throw new Fail("The primary contact must be one of the company's contacts");
      const d = await hs(`/crm/v3/objects/deals`, { method: "POST", body: JSON.stringify({ properties: props, associations: [
        { to: { id: companyId }, types: [{ associationCategory: "HUBSPOT_DEFINED", associationTypeId: ASSOC_DEAL_TO_COMPANY }] },
        { to: { id: leadId }, types: [{ associationCategory: "HUBSPOT_DEFINED", associationTypeId: ASSOC_DEAL_TO_LEAD }] },   // in the same call: the attribution workflow reads the linked lead about 15 minutes after the deal is created and does not run again
        ...contactIds.map((id: string) => ({ to: { id }, types: [{ associationCategory: "HUBSPOT_DEFINED", associationTypeId: ASSOC_DEAL_TO_CONTACT }, ...(id === primaryId ? [{ associationCategory: primaryLabel.category, associationTypeId: primaryLabel.typeId }] : [])] }))] }) });
      const warnings: string[] = [], linked: string[] = [];
      let qualified = "";   // the HubSpot UI moves the lead to Qualified when it creates a deal; linking through the API does not, so Atlas does it (that starts the "Converted to SQL" workflow, as in the UI)
      try {
        const lp = await hs(`/crm/v3/objects/leads/${leadId}?properties=hs_pipeline`), pls = (await cached("pipelines:leads", () => hs(`/crm/v3/pipelines/leads`)))?.results ?? [];
        const st = qualifiedStage(pls.find((x: any) => String(x.id) === String(lp?.properties?.hs_pipeline))?.stages ?? []);
        if (!st) warnings.push(`The lead's pipeline has no Qualified or Progressed to Sales stage: the lead was linked but not moved. Move ${lead.name} on in HubSpot.`);
        else { await hs(`/crm/v3/objects/leads/${leadId}`, { method: "PATCH", body: JSON.stringify({ properties: { hs_pipeline_stage: st.id } }) }); qualified = st.label; }
      } catch (e) { warnings.push(`The deal is linked to ${lead.name} but the lead could not be moved to Qualified: ${(e as Error).message}`); }
      const objs = net ? (Array.isArray(b.networkObjects) ? b.networkObjects : []).filter((o: any) => NETWORK_TYPES.has(String(o.type))).slice(0, 60).map((o: any) => ({ type: String(o.type), id: idOf(o.id), name: String(o.name ?? "").slice(0, 80) })) : [];
      for (let i = 0; i < objs.length; i += 10) {   // the deal is linked to the network's own PCN and ICB records, so HubSpot shows it on each of them
        await Promise.all(objs.slice(i, i + 10).map(async (o: any) => {
          try { await hs(`/crm/v4/objects/deals/${d.id}/associations/default/${o.type}/${o.id}`, { method: "PUT" }); linked.push(o.name || o.id); }
          catch (e) { warnings.push(`Could not link ${o.name || o.id}: ${(e as Error).message}`); }
        }));
      }
      const label = net ? ({ pcn: "PCN", icb: "ICB", group: "provider group", federation: "federation" } as Record<string, string>)[String(net.kind)] : "";
      await noteOn("deals", String(d.id), noteBody(who, net ? `deal created from the ${label} ${String(net.name).slice(0, 120)}'s Atlas network profile on ${co.properties?.name ?? companyId}` : `deal created from the practice profile on ${co.properties?.name ?? companyId}`,
        [...changes({}, props), `Lead: none → ${lead.name}${qualified ? ` (moved to ${qualified})` : ""}`, ...(net ? [`Network: blank → ${label} ${String(net.name).slice(0, 120)}`, `ICB and PCN records: blank → ${linked.length} linked${linked.length ? " (" + linked.sort().join(", ") + ")" : ""}`] : [])]), warnings);
      await log({ actor: who, kind: "create_deal", ods_code: net ? null : ods, target: String(props.dealname), hubspot_type: "deal", hubspot_id: String(d.id),
        summary: `Created deal ${props.dealname} on ${co.properties?.name ?? companyId} with ${contactIds.length} contact(s), primary ${primaryId}${net ? ` for the ${label} ${net.name}, linked to ${linked.length} ICB / PCN record(s)` : ""}`, detail: { companyId, properties: props, contactIds, primaryContactId: primaryId, leadId, leadName: lead.name, leadMovedTo: qualified || null, network: net ? { kind: net.kind, name: net.name, linked } : null, warnings } });
      // The practices a network deal covers are associated with it in HubSpot (that is where Atlas reads coverage from) and kept on the record.
      const coverOds: string[] = net && Array.isArray(net.covers) ? net.covers.map((c: unknown) => String(c).toUpperCase()).filter((c: string) => /^[A-Z0-9]{3,12}$/.test(c)).slice(0, 300) : [];
      if (coverOds.length) {
        const { data: cos } = await admin.from("gp_practices").select("ods_code,hubspot_company_id").in("ods_code", coverOds);
        for (const c of cos ?? []) if (c.hubspot_company_id && String(c.hubspot_company_id) !== companyId) { try { await hs(`/crm/v4/objects/deals/${d.id}/associations/default/companies/${idOf(c.hubspot_company_id)}`, { method: "PUT" }); } catch (e) { warnings.push(`Could not link ${c.ods_code} to the deal: ${(e as Error).message}`); } }
      }
      if (net && /^[0-9a-f-]{36}$/i.test(String(net.orgId ?? ""))) await admin.from("hubspot_network_deals").upsert({ deal_id: String(d.id), org_id: String(net.orgId), company_id: companyId, deal_name: String(props.dealname), created_by: who, covers: coverOds }).then(() => null, () => null);
      const grouped = net ? [] : await linkIntoGroup(admin, ods, String(d.id), warnings).catch(() => []);
      return reply({ ok: true, dealId: String(d.id), grouped, linked: linked.length, warnings });
    }
    if (b.action === "deal_leads") {        // the open leads without a deal that a new deal on this company (and primary contact) can be linked to
      return reply({ leads: await dealLeads(idOf(b.companyId), b.primaryContactId ? idOf(b.primaryContactId) : undefined) });
    }
    if (b.action === "create_lead") {       // a Prospecting-pipeline lead at New, before any deal; warns when the contact already has an open lead
      const ods = String(b.ods ?? "").trim().toUpperCase(), companyId = idOf(b.companyId), contactId = idOf(b.contactId);
      if (!/^[A-Z0-9]{3,12}$/.test(ods)) throw new Fail("Invalid ODS code");
      const name = String(b.name ?? "").trim().slice(0, 200);
      if (!name) throw new Fail("A lead name is required");
      const type = String(b.leadType ?? "NEW_BUSINESS"); if (!LEAD_TYPES.has(type)) throw new Fail("Unsupported lead type");
      const campaign = String(b.campaign ?? ""); if (campaign && !LEAD_CAMPAIGNS.has(campaign)) throw new Fail("Unsupported prospecting campaign");
      const co = await hs(`/crm/v3/objects/companies/${companyId}?properties=name`);
      const a = await hs(`/crm/v4/objects/contacts/${contactId}/associations/leads?limit=100`);
      const lids = (a?.results ?? []).map((x: any) => String(x.toObjectId));
      const open = lids.length ? ((await hs(`/crm/v3/objects/leads/batch/read`, { method: "POST", body: JSON.stringify({ properties: ["hs_lead_name", "hs_pipeline", "hs_pipeline_stage", "hs_lead_is_open_v2"], inputs: lids.map((id: string) => ({ id })) }) }))?.results ?? [])
        .filter((l: any) => String(l.properties?.hs_lead_is_open_v2) !== "false").map((l: any) => ({ id: l.id, name: l.properties?.hs_lead_name ?? "Lead", pipeline: l.properties?.hs_pipeline })) : [];
      if (open.length && b.force !== true) return reply({ ok: false, existing: open });
      const props: Record<string, unknown> = { hs_lead_name: name, hs_pipeline: LEAD_PIPELINE, hs_pipeline_stage: LEAD_STAGE_NEW, hs_lead_type: type };   // gp_ods_code is calculated by HubSpot (400 READ_ONLY_VALUE if written)
      if (campaign) props.prospecting_campaign = campaign;
      if (b.ownerId) props.hubspot_owner_id = idOf(b.ownerId);
      const l = await hs(`/crm/v3/objects/leads`, { method: "POST", body: JSON.stringify({ properties: props, associations: [
        { to: { id: contactId }, types: [{ associationCategory: "HUBSPOT_DEFINED", associationTypeId: LEAD_TO_PRIMARY_CONTACT }] }] }) });
      let companyLinked = true;
      try { await hs(`/crm/v4/objects/leads/${l.id}/associations/default/companies/${companyId}`, { method: "PUT" }); } catch (_) { companyLinked = false; }
      const leadWarn: string[] = [];
      await noteOn("companies", companyId, noteBody(who, `lead created from the practice profile`, [`Lead: none → ${name} (${type}${campaign ? `, ${campaign}` : ""}), pipeline Prospecting, stage New`]), leadWarn);
      await log({ actor: who, kind: "create_lead", ods_code: ods, target: name, hubspot_type: "lead", hubspot_id: String(l.id),
        summary: `Created lead ${name} on ${co.properties?.name ?? companyId}${open.length ? " (contact already had an open lead)" : ""}`, detail: { companyId, contactId, properties: props, companyLinked, existing: open } });
      return reply({ ok: true, leadId: String(l.id), companyLinked, warnings: leadWarn });
    }
    if (b.action === "segment_set_criteria") {   // edit a tracked segment's criteria: kept in Atlas for the weekly run, and pushed to HubSpot's own filters when the list is an active (dynamic) one
      const listId = idOf(b.listId), crit: Record<string, string[]> = {};
      for (const k of ["lifecycle", "neverbounce", "roles"]) { const v = (b.criteria ?? {})[k]; if (Array.isArray(v) && v.length) crit[k] = v.slice(0, 30).map((x: unknown) => String(x).slice(0, 80)); }
      const { data: row } = await admin.from("hubspot_segments").select("list_id,tracked,name").eq("list_id", listId).maybeSingle();
      if (!row?.tracked) throw new Fail("Atlas only edits the segments it tracks");
      const list = (await hs(`/crm/v3/lists/${listId}?includeFilters=true`))?.list;
      if (!list) throw new Fail("That list was not found in HubSpot");
      let pushed = false;
      if (list.processingType === "DYNAMIC" && list.filterBranch) {
        const map: Record<string, string> = { lifecycle: "lifecyclestage", neverbounce: "neverbounce_status", roles: "job_role_standardised" };
        const edit = (br: any) => { for (const f of br.filters ?? []) if (f.filterType === "PROPERTY") for (const [k, prop] of Object.entries(map)) if (f.property === prop && crit[k]) { f.operation = { ...f.operation, values: crit[k] }; pushed = true; } for (const c of br.filterBranches ?? []) edit(c); };
        edit(list.filterBranch);
        if (pushed) await hs(`/crm/v3/lists/${listId}/update-list-filters`, { method: "PUT", body: JSON.stringify({ filterBranch: list.filterBranch }) });
      }
      await admin.from("hubspot_segments").update({ criteria: crit }).eq("list_id", listId);
      await log({ actor: who, kind: "segment_criteria", target: String(row.name ?? listId), hubspot_type: "list", hubspot_id: listId, summary: `Set criteria on ${row.name ?? listId}${pushed ? " and in HubSpot" : ""}`, detail: { listId, criteria: crit, hubspotUpdated: pushed } });
      return reply({ ok: true, hubspotUpdated: pushed });
    }
    if (b.action === "log_check") {          // the dashboard reports whether HubSpot's recalculated fields matched the tool after a push
      const ods = String(b.ods ?? "").trim().toUpperCase();
      if (b.network !== true && !/^[A-Z0-9]{3,12}$/.test(ods)) throw new Fail("Invalid ODS code");
      await log({ actor: who, kind: "push_check", ok: b.ok === true, ods_code: b.network === true ? null : ods, target: String(b.dealName ?? "").slice(0, 120), hubspot_type: "deal", hubspot_id: b.dealId ? idOf(b.dealId) : null,
        summary: b.ok === true ? "HubSpot's Total Discount % and Actual Value per Patient match the tool" : String(b.note ?? "HubSpot's calculated fields did not match the tool").slice(0, 300),
        detail: { hubspot: b.hubspot ?? null, tool: b.tool ?? null } });
      return reply({ ok: true });
    }
    throw new Fail("Unknown action");
  } catch (e) {
    const f = e instanceof Fail ? e : new Fail("Unexpected error", 500);
    return reply({ error: f.message }, f.status);
  }
});
