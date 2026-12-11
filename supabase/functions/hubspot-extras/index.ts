// Dashboard -> HubSpot, the actions added after hubspot-push grew large (kept apart so that function is not touched):
//   lead_pipelines        the account's lead pipelines and their stages, for the lead form's required Pipeline choice
//   create_lead           a lead in the pipeline and stage the person chose (never assumed), with the same duplicate warning, company link, note and log as before
//   search_contacts       HubSpot contacts by name, email or company, so a person already there is linked to a network's company instead of being created again
//   add_network_contacts  find-or-create contacts by email and link them to a network's company (the practice flow's add_contacts needs a practice ODS code, which a network has not got)
//   discretionary_read    a deal's Discretionary Discount % (the push preview needs it to show what changes)
//   discretionary_write   set a deal's Discretionary Discount % (a fraction 0..1) after the pricing push, with a note on the deal
//   network_group         after a network's pricing push: record its referral group (or its revert) in referral_groups, note the deal, label it against the member networks' and practices' deals
// The HubSpot token lives only in this function's secrets. Callers must be signed in AND on the allowed_users list.
import { createClient } from "npm:@supabase/supabase-js@2.45.4";

const HS = "https://api.hubapi.com";
const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, content-type, apikey, x-client-info",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};
const reply = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { ...cors, "Content-Type": "application/json" } });

const LEAD_TO_PRIMARY_CONTACT = 578;   // HubSpot-defined association type: lead -> primary contact
const LEAD_TYPES = new Set(["NEW_BUSINESS", "UPSELL", "RE_ATTEMPTING"]);
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const LEAD_CAMPAIGNS = new Set(["PCN Prospecting", "ICB April 26", "Field Based Lead", "ICB Prospecting", "Atlas", "General Group-Network-ICB-PCN-Fed-Expansion-Campaign"]);
const NOTE_TO: Record<string, number> = { companies: 190, deals: 214 };   // HubSpot-defined association types: note -> company / deal

const memo = new Map<string, { at: number; v: unknown }>();
async function cached<T>(key: string, fn: () => Promise<T>): Promise<T> {
  const hit = memo.get(key);
  if (hit && Date.now() - hit.at < 300000) return hit.v as T;
  const v = await fn(); memo.set(key, { at: Date.now(), v }); return v;
}
class Fail extends Error { constructor(msg: string, public status = 400) { super(msg); } }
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
const idOf = (v: unknown) => { const s = String(v ?? ""); if (!/^\d{1,20}$/.test(s)) throw new Fail("Invalid HubSpot id"); return s; };
const esc = (t: unknown) => String(t ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const stamp = () => new Date().toISOString().slice(0, 16).replace("T", " ") + " UTC";
const noteBody = (who: string, headline: string, lines: string[] = []) => [esc(`Atlas, ${stamp()}, by ${who}: ${headline}`), ...lines.map((l) => esc("• " + l))].join("<br>");
async function noteOn(obj: string, id: string, body: string, warnings: string[]) {
  try {
    await hs(`/crm/v3/objects/notes`, { method: "POST", body: JSON.stringify({ properties: { hs_timestamp: new Date().toISOString(), hs_note_body: body },
      associations: [{ to: { id }, types: [{ associationCategory: "HUBSPOT_DEFINED", associationTypeId: NOTE_TO[obj] }] }] }) });
  } catch (e) { warnings.push(`Note not added on ${obj} ${id}: ${(e as Error).message}`); }
}

const REF_MEMBER = "Referred practice", REF_LEAD = "Referring practice";   // labels on the deal-to-deal association (the same ones hubspot-push uses for practices)
const NET_LEAD_KEY = /^net:[a-z]{2,12}\|[\w .:\-\/()&'’,]{1,120}$/;
async function referralLabelId(): Promise<number> {
  const find = (r: any) => (r?.results ?? []).find((x: any) => x.label === REF_MEMBER);
  let hit = find(await hs(`/crm/v4/associations/deals/deals/labels`));
  if (!hit) { await hs(`/crm/v4/associations/deals/deals/labels`, { method: "POST", body: JSON.stringify({ label: REF_MEMBER, inverseLabel: REF_LEAD, name: "referred_practice" }) });
    hit = find(await hs(`/crm/v4/associations/deals/deals/labels`)); }
  if (!hit) throw new Fail("Could not create the referral group association labels");
  return Number(hit.typeId);
}

const leadPipelines = async () => ((await cached("pipelines:leads", () => hs(`/crm/v3/pipelines/leads`)))?.results ?? []);
const CLOSED = new Set(["QUALIFIED", "UNQUALIFIED", "DISQUALIFIED", "CONVERTED", "CLOSED", "LOST"]);   // lead stage states that end a lead
const isOpen = (st: any) => !CLOSED.has(String(st?.metadata?.state ?? "").toUpperCase());   // any other stage (NEW, IN_PROGRESS, OPEN, a pipeline's own wording) is one a new lead may start in

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: cors });
  try {
    if (!Deno.env.get("HUBSPOT_TOKEN")) throw new Fail("HUBSPOT_TOKEN secret is not set for this function", 500);
    const supa = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_ANON_KEY")!, {
      global: { headers: { Authorization: req.headers.get("Authorization") ?? "" } },
    });
    const [{ data: allowed, error: aerr }, { data: u }] = await Promise.all([supa.rpc("am_i_allowed"), supa.auth.getUser()]);
    if (aerr || allowed !== true) throw new Fail("Not authorised", 403);
    const who = u?.user?.email ?? "unknown";
    const admin = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);
    const b = await req.json();
    const log = async (row: Record<string, unknown>) => { try { await admin.from("hubspot_activity").insert({ ok: true, ...row }); } catch (_) { /* logging must never block the action */ } };

    if (b.action === "lead_pipelines") {
      const pipelines = (await leadPipelines()).map((p: any) => ({ id: String(p.id), label: p.label, stages: (p.stages ?? []).sort((x: any, y: any) => x.displayOrder - y.displayOrder)
        .map((s: any) => ({ id: String(s.id), label: s.label, open: isOpen(s) })) }));
      return reply({ pipelines });
    }

    if (b.action === "create_lead") {       // a lead in the chosen pipeline and stage, before any deal; warns when the contact already has an open lead
      const net = b.network === true, ods = String(b.ods ?? "").trim().toUpperCase(), companyId = idOf(b.companyId), contactId = idOf(b.contactId);   // a network's lead has no practice ODS code
      if (!net && !/^[A-Z0-9]{3,12}$/.test(ods)) throw new Fail("Invalid ODS code");
      const name = String(b.name ?? "").trim().slice(0, 200);
      if (!name) throw new Fail("A lead name is required");
      const type = String(b.leadType ?? "NEW_BUSINESS"); if (!LEAD_TYPES.has(type)) throw new Fail("Unsupported lead type");
      const campaign = String(b.campaign ?? ""); if (campaign && !LEAD_CAMPAIGNS.has(campaign)) throw new Fail("Unsupported prospecting campaign");
      const lpipe = (await leadPipelines()).find((p: any) => String(p.id) === String(b.pipeline ?? ""));
      if (!lpipe) throw new Fail("Choose a lead pipeline");
      const lstages = (lpipe.stages ?? []).sort((x: any, y: any) => x.displayOrder - y.displayOrder);
      const lstage = b.stage ? lstages.find((s: any) => String(s.id) === String(b.stage)) : (lstages.find((s: any) => String(s.metadata?.state) === "NEW") ?? lstages[0]);
      if (!lstage || !isOpen(lstage)) throw new Fail("Choose an open stage of that pipeline");
      const co = await hs(`/crm/v3/objects/companies/${companyId}?properties=name`);
      const a = await hs(`/crm/v4/objects/contacts/${contactId}/associations/leads?limit=100`);
      const lids = (a?.results ?? []).map((x: any) => String(x.toObjectId));
      const open = lids.length ? ((await hs(`/crm/v3/objects/leads/batch/read`, { method: "POST", body: JSON.stringify({ properties: ["hs_lead_name", "hs_pipeline", "hs_pipeline_stage", "hs_lead_is_open_v2"], inputs: lids.map((id: string) => ({ id })) }) }))?.results ?? [])
        .filter((l: any) => String(l.properties?.hs_lead_is_open_v2) !== "false").map((l: any) => ({ id: l.id, name: l.properties?.hs_lead_name ?? "Lead", pipeline: l.properties?.hs_pipeline })) : [];
      if (open.length && b.force !== true) return reply({ ok: false, existing: open });
      const props: Record<string, unknown> = { hs_lead_name: name, hs_pipeline: String(lpipe.id), hs_pipeline_stage: String(lstage.id), hs_lead_type: type };
      if (!net) props.gp_ods_code = ods;
      if (campaign) props.prospecting_campaign = campaign;
      if (b.ownerId) props.hubspot_owner_id = idOf(b.ownerId);
      const l = await hs(`/crm/v3/objects/leads`, { method: "POST", body: JSON.stringify({ properties: props, associations: [
        { to: { id: contactId }, types: [{ associationCategory: "HUBSPOT_DEFINED", associationTypeId: LEAD_TO_PRIMARY_CONTACT }] }] }) });
      let companyLinked = true;
      try { await hs(`/crm/v4/objects/leads/${l.id}/associations/default/companies/${companyId}`, { method: "PUT" }); } catch (_) { companyLinked = false; }
      const leadWarn: string[] = [];
      await noteOn("companies", companyId, noteBody(who, `lead created from the practice profile`, [`Lead: none → ${name} (${type}${campaign ? `, ${campaign}` : ""}), pipeline ${lpipe.label}, stage ${lstage.label}`]), leadWarn);
      await log({ actor: who, kind: "create_lead", ods_code: net ? null : ods, target: name, hubspot_type: "lead", hubspot_id: String(l.id),
        summary: `Created lead ${name} on ${co.properties?.name ?? companyId} in ${lpipe.label} (${lstage.label})${open.length ? " (contact already had an open lead)" : ""}`, detail: { companyId, contactId, properties: props, companyLinked, existing: open } });
      return reply({ ok: true, leadId: String(l.id), companyLinked, warnings: leadWarn });
    }

    if (b.action === "search_contacts") {
      const q = String(b.query ?? "").trim().slice(0, 80);
      if (q.length < 2) return reply({ contacts: [] });
      const r = await hs(`/crm/v3/objects/contacts/search`, { method: "POST", body: JSON.stringify({ query: q, limit: 12, properties: ["firstname", "lastname", "jobtitle", "email", "company"] }) });
      return reply({ contacts: (r?.results ?? []).map((c: any) => ({ id: String(c.id), name: `${c.properties?.firstname ?? ""} ${c.properties?.lastname ?? ""}`.trim(), jobtitle: c.properties?.jobtitle ?? "", email: String(c.properties?.email ?? "").toLowerCase(), company: c.properties?.company ?? "" })).filter((c: any) => c.email) });
    }

    if (b.action === "add_network_contacts") {       // find-or-create each contact by email and link it to the network's company; Atlas's own rows for that address are marked as in HubSpot
      const companyId = idOf(b.companyId), warnings: string[] = [], out: any[] = [];
      for (const c of (Array.isArray(b.contacts) ? b.contacts : []).slice(0, 10)) {
        const email = String(c.email ?? "").trim().toLowerCase();
        if (!EMAIL_RE.test(email)) { warnings.push(`Skipped a contact without a valid email (${c.name ?? "unnamed"})`); continue; }
        try {
          const found = (await hs(`/crm/v3/objects/contacts/search`, { method: "POST", body: JSON.stringify({ properties: ["email"], limit: 1, filterGroups: [{ filters: [{ propertyName: "email", operator: "EQ", value: email }] }] }) }))?.results ?? [];
          const [first, ...rest] = String(c.name ?? "").trim().split(/\s+/);
          if (!found[0]) {   // no contact has this address: but the person may already be on the network under another one. Never make a second contact for them.
            const same = await peopleOnCompany(hs, companyId, String(c.name ?? ""));
            if (same.length) { warnings.push(`Not created: ${c.name ?? email} (${email}) may already be in HubSpot on this network as ${same.map((x) => `${x.email || "a contact with no email"} (${x.how === "exact" ? "same name" : "similar name"})`).join(", ")}. Check and add the address to that contact if it is the same person.`); continue; }
          }
          let cid: string = found[0]?.id, made = false;
          if (!cid) { cid = String((await hs(`/crm/v3/objects/contacts`, { method: "POST", body: JSON.stringify({ properties: { email, firstname: first || undefined, lastname: rest.join(" ") || undefined, phone: c.phone || undefined, jobtitle: c.jobtitle || undefined } }) })).id); made = true; }
          if (made) {   // a contact Atlas creates is opted in to Marketing Information at once (team decision); a failure never undoes the creation
            try { await hs(`/communication-preferences/v3/subscribe`, { method: "POST", body: JSON.stringify({ emailAddress: email, subscriptionId: "621322507", legalBasis: "LEGITIMATE_INTEREST_OTHER", legalBasisExplanation: "Legitimate interest: B2B contact at an NHS practice or network, contacted in their professional role about services relevant to that role. Added from Atlas. They can unsubscribe at any time." }) }); }
            catch (e) { warnings.push(`Contact ${email}: created, but the Marketing Information opt-in was not written (${(e as Error).message})`); }
          }
          await hs(`/crm/v4/objects/contacts/${cid}/associations/default/companies/${companyId}`, { method: "PUT" });
          out.push({ email, id: cid, existed: !!found[0], name: String(c.name ?? "").trim() });
        } catch (e) { warnings.push(`Contact ${email}: ${(e as Error).message}`); }
      }
      if (out.length) {
        const co = await hs(`/crm/v3/objects/companies/${companyId}?properties=name`).catch(() => null);
        await noteOn("companies", companyId, noteBody(who, `${out.length} contact${out.length > 1 ? "s" : ""} added from the network profile`, out.map((c) => `${c.name || c.email} (${c.email}): ${c.existed ? "already in HubSpot, linked" : "created"}`)), warnings);
        const now = new Date().toISOString();
        for (const c of out) { try { await admin.from("contacts").update({ hubspot_status: "Imported", hubspot_contact_id: c.id, hubspot_imported_at: now }).ilike("email", c.email).is("hubspot_contact_id", null); } catch (_) { /* Atlas catches up at the next sync */ } }
        await log({ actor: who, kind: "add_contacts", target: co?.properties?.name ?? companyId, hubspot_type: "company", hubspot_id: companyId, summary: `Added ${out.length} contact(s) to ${co?.properties?.name ?? companyId} from the network profile`, detail: { contacts: out } });
      }
      return reply({ contacts: out, warnings });
    }

    if (b.action === "discretionary_read") {
      const d = await hs(`/crm/v3/objects/deals/${idOf(b.dealId)}?properties=discretionary_discount`);
      return reply({ discretionary_discount: d?.properties?.discretionary_discount ?? null });
    }

    if (b.action === "discretionary_write") {       // after the pricing push: the deal's Discretionary Discount % (a fraction), with a note
      const companyId = idOf(b.companyId), dealId = idOf(b.dealId), value = Number(b.value);
      if (!(Number.isFinite(value) && value >= 0 && value <= 1)) throw new Fail("Discretionary discount out of range");
      const dc = await hs(`/crm/v4/objects/deals/${dealId}/associations/companies?limit=100`);
      if (!(dc?.results ?? []).some((x: any) => String(x.toObjectId) === companyId)) throw new Fail("That deal is not associated with that company");
      const before = (await hs(`/crm/v3/objects/deals/${dealId}?properties=discretionary_discount,dealname`))?.properties ?? {};
      await hs(`/crm/v3/objects/deals/${dealId}`, { method: "PATCH", body: JSON.stringify({ properties: { discretionary_discount: String(value) } }) });
      const warnings: string[] = [];
      const was = before.discretionary_discount === null || before.discretionary_discount === undefined || before.discretionary_discount === "" ? "blank" : String(before.discretionary_discount);
      await noteOn("deals", dealId, noteBody(who, "discretionary discount set from the pricing push", [`Discretionary discount: ${was} → ${value}`]), warnings);
      await log({ actor: who, kind: "push", ods_code: b.ods ? String(b.ods).toUpperCase().slice(0, 12) : null, target: before.dealname ?? dealId, hubspot_type: "deal", hubspot_id: dealId,
        summary: `Set discretionary discount to ${(value * 100).toFixed(1)}% on ${before.dealname ?? dealId}`, detail: { before: before.discretionary_discount ?? null, after: value } });
      return reply({ ok: true, warnings });
    }

    if (b.action === "network_group") {       // a network's referral group, tracked like a practice's (the practice flow lives in hubspot-push, which is left alone)
      const dealId = idOf(b.dealId), r = b.referral ?? {}, leadKey = String(r.leadKey ?? "");
      if (!NET_LEAD_KEY.test(leadKey)) throw new Fail("Invalid network key");
      const { data: nd } = await admin.from("hubspot_network_deals").select("deal_id,deal_name").eq("deal_id", dealId).maybeSingle();
      if (!nd) throw new Fail("That deal is not a network deal made by Atlas");
      const warnings: string[] = [], now = new Date().toISOString();
      if (r.revert) {
        const { data } = await admin.from("referral_groups").update({ status: "reverted", reverted_at: now, reverted_by: who }).eq("lead_ods", leadKey).eq("status", "active").select("id");
        if (!data?.length) return reply({ ok: true, reverted: false, warnings });
        await noteOn("deals", dealId, noteBody(who, `referral group discount removed on ${now.slice(0, 10)}`, ["The deal is priced for this network alone again."]), warnings);
        return reply({ ok: true, reverted: true, warnings });
      }
      const members = (Array.isArray(r.members) ? r.members : []).slice(0, 40).map((m: any) => ({ ods: String(m.ods ?? "").toUpperCase().slice(0, 12), org: /^[0-9a-f-]{36}$/i.test(String(m.org ?? "")) ? String(m.org) : "", name: String(m.name ?? "").slice(0, 120), patients: Number(m.patients) || 0 }));
      if (!members.length) return reply({ ok: true, members: 0, warnings });
      const expires = new Date(Date.now() + 90 * 864e5).toISOString();
      await admin.from("referral_groups").update({ status: "reverted", reverted_at: now, reverted_by: who }).eq("lead_ods", leadKey).eq("status", "active");
      const ins = await admin.from("referral_groups").insert({ lead_ods: leadKey, lead_deal_id: dealId, members, combined_patients: Number(r.combined) || null, extra_discount: Number(r.extra) || null, created_by: who, expires_at: expires }).select("id").single();
      if (ins.error) warnings.push(`Could not record the group: ${ins.error.message}`);
      const list = members.map((m: any) => `${m.name} (${m.patients.toLocaleString("en-GB")} patients)`).join("; ");
      await noteOn("deals", dealId, noteBody(who, `referral group discount of ${(Number(r.extra) * 100).toFixed(1)}% applied`, [`Conditional on these networks or practices signing within 90 days (by ${expires.slice(0, 10)}): ${list}`, `Combined list size ${Number(r.combined).toLocaleString("en-GB")}`, "If they do not sign, set Referral Discount back to 0."]), warnings);
      const linked: string[] = [];
      try {
        const typeId = await referralLabelId();
        const orgIds = members.map((m: any) => m.org).filter(Boolean), codes = members.map((m: any) => m.ods).filter(Boolean);
        const [{ data: nl }, { data: pl }] = await Promise.all([
          orgIds.length ? admin.from("hubspot_network_deals").select("org_id,deal_id").in("org_id", orgIds) : Promise.resolve({ data: [] as any[] }),
          codes.length ? admin.from("hubspot_links").select("ods_code,deal_id").in("ods_code", codes) : Promise.resolve({ data: [] as any[] }),
        ]);
        const dealOf = (m: any) => (m.org ? (nl ?? []).find((x: any) => x.org_id === m.org)?.deal_id : (pl ?? []).find((x: any) => x.ods_code === m.ods)?.deal_id) ?? null;
        const withDeals: any[] = [];
        for (const m of members) {
          const d = dealOf(m);
          if (d && String(d) !== dealId) {
            try { await hs(`/crm/v4/objects/deals/${dealId}/associations/deals/${idOf(d)}`, { method: "PUT", body: JSON.stringify([{ associationCategory: "USER_DEFINED", associationTypeId: typeId }]) }); linked.push(m.name); withDeals.push({ ...m, deal_id: String(d) }); continue; }
            catch (e) { warnings.push(`Could not link ${m.name}'s deal: ${(e as Error).message}`); }
          }
          withDeals.push({ ...m, deal_id: null });
        }
        if (ins.data?.id) await admin.from("referral_groups").update({ members: withDeals }).eq("id", ins.data.id);
      } catch (e) { warnings.push(`Deal links: ${(e as Error).message}`); }
      await log({ actor: who, kind: "referral_group", target: nd.deal_name ?? dealId, hubspot_type: "deal", hubspot_id: dealId, summary: `Referral group recorded for ${nd.deal_name ?? dealId} (${members.length} member(s), ${linked.length} deal link(s))`, detail: { leadKey, linked: linked.length } });
      return reply({ ok: true, members: members.length, linked, expires, warnings });
    }

    throw new Fail("Unknown action");
  } catch (e) {
    const f = e instanceof Fail ? e : new Fail("Unexpected error", 500);
    return reply({ error: f.message }, f.status);
  }
});
