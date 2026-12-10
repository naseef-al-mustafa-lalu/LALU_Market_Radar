/* ---------- push the selected pricing to the practice's HubSpot deal ---------- */
// Flow: find / confirm the company and deal (saved once per practice) -> preview what will be written -> write -> wait for HubSpot to recalculate
// Total Discount % and Actual Value per Patient (Calculated) -> compare both with the tool. The HubSpot token lives only in the hubspot-push edge function.
const HS_PCT = 1;   // HubSpot's % number fields hold fractions (0.05 for 5%): its Actual Value per Patient formula needs Total Discount between 0 and 1
let hs = null;
// Every call to the edge function is timed (round trip, so cold starts count) and the last 300 are kept in this browser, to show on Data > HubSpot.
const HS_TIMING_KEY = "atlas_hs_timings";
let hsTimings = (() => { try { return JSON.parse(localStorage.getItem(HS_TIMING_KEY)) || []; } catch (e) { return []; } })();
const hsTimed = (action, ms, ok) => {
  hsTimings.push({ a: action, ms: Math.round(ms), ok, t: Date.now() }); if (hsTimings.length > 300) hsTimings.splice(0, hsTimings.length - 300);
  try { localStorage.setItem(HS_TIMING_KEY, JSON.stringify(hsTimings)); } catch (e) {}
};
const HS_EXTRA = new Set(["lead_pipelines", "create_lead", "search_contacts", "add_network_contacts", "discretionary_read", "discretionary_write", "network_group"]);   // served by the hubspot-extras function; everything else by hubspot-push
const hsCall = async body => {
  const t0 = performance.now(); let ok = false;
  try {
    const { data, error } = await db.functions.invoke(HS_EXTRA.has(body.action) ? "hubspot-extras" : "hubspot-push", { body });
    if (error || data?.error) { let m = data?.error || error?.message || "Request failed"; try { const j = await error?.context?.json?.(); if (j?.error) m = j.error; } catch (e) {} throw new Error(m); }
    if (body.action === "read" && data && data.deal && body.dealId) {   // the deal's Discretionary Discount is read beside the rest, so the push preview can show what changes; a failure just leaves it blank
      try { const d = await db.functions.invoke("hubspot-extras", { body: { action: "discretionary_read", dealId: body.dealId } }); if (d.data && !d.data.error) data.deal.discretionary_discount = d.data.discretionary_discount; } catch (e) {}
    }
    ok = true; return data;
  } finally { hsTimed(body.action, performance.now() - t0, ok); }
};
const hsPct = f => Math.round(f * HS_PCT * 10000) / 10000;      // fraction -> HubSpot number
const HS_MODELS = { "Subscription": "ReportSure - MS - All Reports", "eMR+ SAR Only": "ReportSure - MS - SAR Only", Freemium: "ReportSure Freemium", PAYG: "eMR+ - PAYG", "GP eMR - Subscripton": "ReportSure - Self Service" };
const hsNum = v => (v === "" || v == null ? null : Number(v));
const hsClose = () => { $("hs-modal").classList.add("hidden"); hs = null; };

// The four Lalu Care products in HubSpot (unit price is set on the product: per patient per year for annual, p/month for monthly).
const HS_PRODUCTS = { "all|annual": ["440423339237", "ReportSure - All Report - Annual"], "all|monthly": ["440425147578", "ReportSure - All Report - Monthly"],
  "sar|annual": ["440434162881", "ReportSure - SAR Only - Annual"], "sar|monthly": ["440498134244", "ReportSure - SAR Only - Monthly"] };
const HS_PRODUCT_IDS = new Set(Object.values(HS_PRODUCTS).map(x => x[0]));
function hsLineWanted(p, monthly, yrs, rate, list) {      // Annual / Monthly name the contract TERM (and the product); everyone is billed monthly, so prices are always p/month
  const [productId, productName] = HS_PRODUCTS[`${product}|${monthly ? "monthly" : "annual"}`];
  return { productId, productName, quantity: p.total_patients, listUnit: Math.round(list * 10000) / 10000, netUnit: Math.round(rate * 10000) / 10000, term: monthly ? 1 : 12 * yrs, termMonths: null,
    frequency: "monthly", terms: "AUTOMATICALLY_RENEW", payments: null };
}
// A line item's discount is held and shown as a percentage, as HubSpot does (hs_discount_percentage); an older line written with a flat £ discount is read as the equivalent percentage.
const hsLineDiscPct = l => { const p = hsNum(l && l.hs_discount_percentage); if (p != null) return p; const pr = Number(l && l.price) || 0, d = Number(l && l.discount) || 0; return pr > 0 ? d / pr * 100 : 0; };
const hsWantDiscPct = w => w.listUnit > 0 ? Math.round(Math.max(0, 1 - w.netUnit / w.listUnit) * 1e6) / 1e4 : 0;   // percent, 4 decimals
const hsPctText = x => (Math.round(x * 100) / 100) + "%";
const hsOurLine = pair => (pair?.lineItems || []).find(l => HS_PRODUCT_IDS.has(String(l.hs_product_id)));
// How the deal's current tool line item compares with the wanted one (null when there is none or the token cannot read line items).
function hsLineStatus(want, pair) {
  if (pair?.lineItems == null) return { unreadable: true };
  const cur = hsOurLine(pair), w = want.line;
  if (!cur) return { action: "create", same: false, cur: null };
  const sameProduct = String(cur.hs_product_id) === w.productId, unit = Number(cur.price) || w.listUnit;
  const same = sameProduct && Number(cur.quantity) === w.quantity && Math.abs(unit - w.listUnit) < 0.0006 && Math.abs(hsLineDiscPct(cur) - hsWantDiscPct(w)) < 0.01 && cur.recurringbillingfrequency === "monthly";
  return { action: sameProduct ? "update" : "replace", same, cur, unit };
}

// What the profile currently has selected, as the values HubSpot should hold.
function hsDesired(p, ov) {   // ov: { referral, member } prices another practice of a saved group without touching the profile's own referral state
  const route = p.route || "practice", row = cfgTiers.find(t => t.route === route && t.tier === p.price_tier), monthly = billing === "monthly";   // a group, federation, PCN or ICB deal prices the same way on its own route
  const disc = discountsOn && !monthly;   // list price (no discount) until the salesperson switches size and term discounts on; the speed discount is its own switch
  const size = disc ? Number(row.size_discount) : 0, term = monthly ? 0 : termDiscount(termYrs), speed = speedOn && !monthly ? Number(row.speed_discount) : 0;
  const referral = ov ? ov.referral : (route === "practice" || p.refKey) && HS_REFERRAL_WRITES && !monthly ? referralExtraFor(p) : 0, discretionaryOn = monthly ? 0 : Math.min(discretionary, discMax(size, referral, term, speed));   // discretionary: the salesperson's extra discount from the price card, never past the price floor   // the conditional referral-group discount
  return { size, term, speed, referral, discretionary: discretionaryOn, group: !ov && referral > 0 ? referralPayload(p) : null, member: ov ? ov.member : route === "practice" ? refMembership(p) : null, termYears: monthly ? 1 : termYrs, tier: "Tier " + p.price_tier, model: product === "sar" ? "eMR+ SAR Only" : "Subscription", modelLabel: product === "sar" ? "ReportSure - MS - SAR Only" : "ReportSure - MS - All Reports", vpp: "£" + baseRate().toFixed(2), rate: dealRate(size + referral + discretionaryOn, term, speed), list: baseRate(),
    total: size + referral + discretionaryOn + term + speed, line: hsLineWanted(p, monthly, termYrs, dealRate(size + referral + discretionaryOn, term, speed), baseRate()), label: `${product === "sar" ? "SAR only" : "All reports"} · ${monthly ? "monthly plan" : `annual, ${termYrs}-year term`}${speed ? " · speed discount" : ""}` };
}
// The HubSpot section of the profile now holds facts only (status, links, lifecycle); the one action lives beside the price controls (hsBarHtml).
const HS_PRODUCT_SERVICE = { "eMR": "Self service", "eMR+": "Managed service" };      // HubSpot deal property Product / Service
// Lifecycle stage tag, used for the company at the top of the profile and for each contact. Colour says how far along: grey before engagement, teal engaged, green customer, rose lost.
const LC_CLS = { New: "bg-slate-100 text-slate-700", Prospecting: "bg-slate-100 text-slate-700", Engaged: "bg-teal-100 text-teal-800", Customer: "bg-emerald-100 text-emerald-800", "Past customer": "bg-rose-100 text-rose-800", "Ex-customer": "bg-rose-100 text-rose-800", "Merged/Closed": "bg-slate-200 text-slate-700" };
const lcChip = (label, title) => chip(label, LC_CLS[label] || "bg-sky-100 text-sky-800", title);
const hsStageIsEngaged = label => ["Engaged", "Marketing Qualified Lead", "Sales Qualified Lead", "Opportunity", "Evangelist", "Client Services"].includes(label);
// The HubSpot block at the top of the profile: only HubSpot's own facts about the company (status, lifecycle stage, pipeline), so nothing here repeats the NHS details below.
function hsSection(p, st) {
  const linked = !!p.hubspot_company_id, active = p.status === "Active" && p.total_patients > 0, when = [p.hubspot_company_imported_at && "Created from Atlas " + fmtDate(p.hubspot_company_imported_at), p.hubspot_synced_at && "last synced " + fmtDate(p.hubspot_synced_at)].filter(Boolean).join(" · ");
  const stage = p.hubspot_stage ? lcChip(p.hubspot_stage, "The HubSpot company's lifecycle stage" + (hsStageIsEngaged(p.hubspot_stage) ? ": this is what makes the practice Engaged" : "")) : "";
  return sec("HubSpot", kv("Status", chip(HS_LABEL[st], HS_CLS[st]) + (!linked && active && st !== "none" ? " " + chip("No company record", "bg-amber-100 text-amber-800") : "")) + kv("Company lifecycle stage", stage) + kv("Company status", p.hubspot_company_status ? (p.hubspot_company_status === "Ex-Customer" ? chip(p.hubspot_company_status, "bg-rose-100 text-rose-800") : esc(p.hubspot_company_status)) : "")
    + kv("Company record", linked ? hsLink("0-2", p.hubspot_company_id, "Open in HubSpot") : "") + '<div id="dr-hsdeal"></div>' + kv("Open pipeline", Number(p.hubspot_pipeline) > 0 ? gbpFull(Number(p.hubspot_pipeline)) : "") + kv("Freemium conversion", p.hubspot_commercial_model === "Freemium" && p.hubspot_customer ? (Number(p.hubspot_conversion_pipeline) > 0 ? "Open conversion deal " + gbpFull(Number(p.hubspot_conversion_pipeline)) : '<span class="text-amber-700">No open conversion deal</span>') : (Number(p.hubspot_conversion_pipeline) > 0 ? "Open conversion deal " + gbpFull(Number(p.hubspot_conversion_pipeline)) : "")) + kv("Open renewal", Number(p.hubspot_renewal_pipeline) > 0 ? gbpFull(Number(p.hubspot_renewal_pipeline)) : "")
    + kv("Contacts in HubSpot", p.hs_contacts ? p.hs_imported + " of " + p.hs_contacts : "") + (when ? `<div class="mt-1 text-xs text-slate-500">${esc(when)}</div>` : ""));
}
// Commercial facts from HubSpot, shown with the contract or pricing.
function hsServiceSection(p) {
  return sec("Service", kv("Commercial model", p.hubspot_commercial_model ? esc(HS_COMPANY_MODEL[p.hubspot_commercial_model] || p.hubspot_commercial_model) : "")
    + kv("Product / Service", p.hubspot_product_service ? esc(HS_PRODUCT_SERVICE[p.hubspot_product_service] || p.hubspot_product_service) + ` <span class="text-xs text-slate-400">${esc(p.hubspot_product_service)}</span>` : "")
    + kv("Service started", p.hubspot_first_start ? esc(fmtDate(p.hubspot_first_start)) : "") + kv("Churned", p.hubspot_churned_date ? `<span class="text-rose-700">${esc(fmtDate(p.hubspot_churned_date))}</span>` : ""));
}
// Only when HubSpot disagrees with the NHS data (Org Type, Operating status, how a merged or moved practice is linked); otherwise the NHS value is the single source of truth and nothing is shown.
function hsCheckSection(p) { const a = alignOf(p); return a && alignRead() && alignNeeds(a) ? sec("HubSpot data check", alignHsRows(p)) : ""; }
// A one-line "HubSpot has X" note beside an Atlas value, only on a mismatch.
function hsMismatch(p, key) {
  const a = alignOf(p); if (!a) return "";
  const info = key === "status" && p.hubspot_change_note ? ` <span class="inline-flex cursor-help align-middle text-slate-400 hover:text-slate-600" title="${esc(p.hubspot_change_note)}" aria-label="${esc(p.hubspot_change_note)}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" class="h-4 w-4"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/></svg></span>` : "";      // what was last done in HubSpot, behind an info icon
  if (!alignRead() || a[key].ok) return info;
  const labels = key === "org" ? HS_ORG_LABEL : HS_OPSTATUS_LABEL, v = a[key].hs;
  return ` <span class="text-xs text-slate-500">HubSpot has ${v ? esc(labels[v] || v) : "blank"}</span> ${ALIGN_FLAG}${info}`;
}

/* ---------- the adaptive HubSpot bar on the price card: Add to HubSpot / Set up in HubSpot / Push pricing (n changes) / Manage in HubSpot ---------- */
const hsInfo = {};   // ods -> { link, pair: {company, deal}, loading, error }
const HS_WON_STAGES = new Set(["closedwon", "3135979736", "5300015315"]);
const hsIsWon = deal => HS_WON_STAGES.has(String((deal || {}).dealstage));   // a won deal is the signed contract: Atlas never changes it
const HS_WON_MSG = "This deal is won, so it is the signed contract and Atlas will not change it. Any change has to be made by hand in HubSpot.";   // Contract Signed (Sales), Closed Won (Conversion), Renewal Secured
const hsSame = (a, b) => hsNum(a) != null && Math.abs(hsNum(a) - b) < 1e-6;
// Everything that differs between HubSpot and the tool for the current profile selection. `fixes` need approval; `writes` are always sent.
function hsChanges(p, want, company, deal, pair) {
  const fixes = [
    ...(p.net ? [] : [{ id: "ls", label: "Company list size", now: company.patient_list_size ? Number(company.patient_list_size).toLocaleString() : "not set", next: p.total_patients.toLocaleString(), same: hsSame(company.patient_list_size, p.total_patients) }]),   // a network's company holds a roll-up, not this deal's size
    { id: "tier", label: "Deal size tier", now: deal.size_tier || "not set", next: want.tier, same: deal.size_tier === want.tier },
    { id: "cm", label: "Deal commercial model", now: HS_MODELS[deal.commercial_model] || deal.commercial_model || "not set", next: want.modelLabel, same: deal.commercial_model === want.model },
    { id: "vpp", label: "Deal value per patient", now: deal.value_per_patient || "not set", next: want.vpp, same: deal.value_per_patient === want.vpp }];
  // The static size the contract is signed for. On an open deal a push brings it in line with the quote, and warns when that replaces a figure already there (won deals never reach here: they are locked).
  const have = hsNum(deal.contracted_patient_list_size);
  fixes.push({ id: "cls", label: "Deal contracted list size", now: have != null ? have.toLocaleString() : "not set", next: want.line.quantity.toLocaleString(), same: have === want.line.quantity,
    warn: have != null && have !== want.line.quantity ? "Replaces the contracted list size already on this deal. Only do this if the quote, not the contract, has changed." : "" });
  const writes = [hsSame(deal.size_discount, hsPct(want.size)), hsSame(deal.speed_discount, hsPct(want.speed)), hsSame(deal.term_length_discount, hsPct(want.term)), String(deal.term_length_years) === String(want.termYears), hsSame(deal.referral_discount || 0, hsPct(want.referral)), hsSame(deal.discretionary_discount || 0, hsPct(want.discretionary || 0))];
  const line = hsLineStatus(want, pair);
  return { fixes, writes, line, count: fixes.filter(f => !f.same).length + writes.filter(s => !s).length + (line.unreadable || line.same ? 0 : 1) };
}
// A deal made for the practice's group, federation, PCN or ICB covers it: its profile says so instead of "no deal linked".
function hsNetworkDeal(p) {
  if (!hsNetDeals.length) return null;
  const keys = [["group", p.cqc_provider_id], ["federation", (p.gp_federation || "").toLowerCase()], ["pcn", p.pcn_code], ["icb", (p.icb_name || "").toLowerCase()]].filter(k => k[1]);
  for (const n of networks) { if (!keys.some(([kind, key]) => n.kind === kind && keyOf(n) === key)) continue; const d = hsNetDeals.find(x => x.org_id === n.id && (!(x.covers || []).length || x.covers.includes(p.ods_code))); if (d) return { ...d, network: n.name }; }
  return null;
}
function hsBarHtml(p) {
  if (!p || p.status !== "Active" || !(p.total_patients > 0) || !p.price_tier) return "";
  const i = hsInfo[p.ods_code] || { loading: true }, linked = !!p.hubspot_company_id;   // not looked up yet counts as loading
  const act = (kind, label) => `<button type="button" data-hs-act="${kind}" data-ods="${esc(p.ods_code)}" class="shrink-0 rounded-md bg-lalu-navy px-3 py-1.5 text-xs font-semibold text-white hover:bg-lalu-navy-700">${label}</button>`;
  let dot = "bg-slate-300", text = "", right = "";
  if (!linked) { dot = "bg-amber-400"; text = "Not in HubSpot yet"; right = act("create", "Add to HubSpot"); }
  else if (i.loading) text = "Checking the linked deal…";
  else if (!i.link && p.hubspot_commercial_model === "Freemium") { dot = "bg-teal-500"; text = "Freemium customer" + infoTip("A Freemium customer uses the free product, so there is no contract to price and no deal to create. Manage the account from its company record in HubSpot; add a deal only if they move to a paid plan."); right = act("push", "Manage in HubSpot"); }
  else if (!i.link && hsNetworkDeal(p)) { const nd = hsNetworkDeal(p); dot = "bg-teal-500"; text = `Covered by ${esc(nd.network)}'s deal`; right = `<a class="shrink-0 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50" target="_blank" rel="noopener" href="${esc(hsUrl("0-3", nd.deal_id))}">Open deal ↗</a>`; }
  else if (!i.link) { dot = "bg-amber-400"; text = "Company in HubSpot, no deal linked yet"; right = act("push", "Set up in HubSpot"); }
  else if (i.error) { dot = "bg-rose-500"; text = "Could not read the linked deal" + (i.error ? ": " + esc(String(i.error).slice(0, 200)) : ""); right = act("push", "Retry"); }
  else if (i.pair && hsIsWon(i.pair.deal)) { dot = "bg-slate-400"; text = `${esc(i.pair.deal.dealname || "deal")}: won, locked. Change it in HubSpot`; right = `<div class="flex shrink-0 items-center gap-3 text-xs">${hsLink("0-3", i.pair.deal.id, "Open deal")}${act("manage", "Manage in HubSpot")}</div>`; }
  else if (i.pair) {
    const { count } = hsChanges(p, hsDesired(p), i.pair.company, i.pair.deal, i.pair), name = esc(i.pair.deal.dealname || "deal");
    if (count) { dot = "bg-amber-400"; text = `${name}: ${count} change${count > 1 ? "s" : ""} to push`; right = act("push", `Push pricing <span class="ml-1 rounded-full bg-white/25 px-1.5">${count}</span>`); }
    else { dot = "bg-emerald-500"; text = `${name}: in sync`; right = `<div class="flex shrink-0 items-center gap-3 text-xs">${hsLink("0-3", i.pair.deal.id, "Open deal")}${act("manage", "Manage in HubSpot")}</div>`; }
  }
  return hsBarShell(dot, text, right, `data-ods="${esc(p.ods_code)}"`);
}
// The strip itself, shared by practice and network profiles: a status dot, what HubSpot holds, and the one action
const hsBarShell = (dot, text, right, attrs = "") => `<div class="hs-bar flex items-center justify-between gap-3" ${attrs}>
    <div class="flex min-w-0 items-center gap-2"><span class="h-2 w-2 shrink-0 rounded-full ${dot}"></span><div class="min-w-0"><div class="text-xs font-semibold text-slate-700">HubSpot</div><div class="truncate text-xs text-slate-500">${text}</div></div></div>${right}</div>`;
// The bar lives in a slim strip under the drawer title (#dr-hs), so it is visible whatever section you scroll to. Practices only.
function hsRefreshBars() {
  const box = $("dr-hs"), el = box.querySelector(".hs-bar"); if (!el || !el.dataset.ods) return;
  const p = practices.find(x => x.ods_code === el.dataset.ods); if (p) box.innerHTML = hsBarHtml(p);
}
function hsShowBar(p) { const html = p ? hsBarHtml(p) : ""; $("dr-hs").innerHTML = html; $("dr-hs").classList.toggle("hidden", !html); }
// A line item the tool already put on this deal says how the contract is billed (SAR or all reports, monthly or annual): start the profile's plan from it, unless the user has already chosen one,
// so a monthly contract is not pushed as annual just because the profile defaults to annual.
function hsAdoptLine(p, pair) {
  if (pricingTouched || !document.querySelector(".price-card")) return;
  const d = (pair && pair.deal) || {};   // the deal's own pricing fields set the switches too (HubSpot to calculator): size discount, speed discount and term, when the deal carries a size tier
  if (d.size_tier) {
    const size = Number(d.size_discount) > 0, speed = Number(d.speed_discount) > 0, term = Number(d.term_length_years);
    if (discountsOn !== size || speedOn !== speed || ([1, 2, 3].includes(term) && termYrs !== term)) { discountsOn = size; speedOn = speed; if ([1, 2, 3].includes(term)) termYrs = term; repaintPriceCards(); }
  }
  const cur = hsOurLine(pair); if (!cur) return;
  const hit = Object.entries(HS_PRODUCTS).find(([, v]) => v[0] === String(cur.hs_product_id)); if (!hit) return;
  const [prod, bill] = hit[0].split("|");      // the product names the term (annual or monthly plan); billing is monthly either way
  if (prod === product && bill === billing) return;
  product = prod; billing = bill; repaintPriceCards();
}
async function hsSetLink(p, link) {
  const i = hsInfo[p.ods_code] = { link: link || null, pair: null, loading: !!link, error: null }; hsRefreshBars();
  if (!link) return;
  try { i.pair = await hsCall({ action: "read", companyId: link.company_id, dealId: link.deal_id }); } catch (e) { i.error = e.message; }
  i.loading = false; hsRefreshBars(); if (i.pair && $("drawer") && !$("drawer").classList.contains("translate-x-full")) hsAdoptLine(p, i.pair);
}
document.addEventListener("click", e => {
  const b = e.target.closest("[data-hs-act]"); if (!b) return;
  const p = practices.find(x => x.ods_code === b.dataset.ods); if (p) (b.dataset.hsAct === "create" ? hsCreateOpen : b.dataset.hsAct === "manage" ? hsManage : hsOpen)(p);
});
$("hs-close").onclick = hsClose;
document.addEventListener("keydown", e => { if (e.key === "Escape" && !$("hs-modal").classList.contains("hidden")) hsClose(); });

async function hsOpen(p) {
  if (!p) return;
  hs = { p, want: hsDesired(p), busy: false };
  $("hs-modal").classList.remove("hidden"); hsTitle();
  hsRender('<p class="text-slate-500">Checking for a saved link…</p>');
  try {
    const { data } = await db.from("hubspot_links").select("*").eq("ods_code", p.ods_code).limit(1);
    const link = (data || [])[0];
    if (link) { Object.assign(hs, await hsCall({ action: "read", companyId: link.company_id, dealId: link.deal_id }), { linked: true }); return hsPreview(); }
  } catch (e) { hsRender(`<p class="text-rose-700">Could not load the saved link: ${esc(e.message)}</p>` + hsFind()); return hsBindFind(); }
  if (p.hubspot_company_id) return hsCompanyPage(p.hubspot_company_id);   // company already known (synced or created here): no search needed
  hsRender(hsFind()); hsBindFind(true);
}
// "Manage in HubSpot": the company page (contacts, leads, deals) for a practice whose deal is already linked and in sync
function hsManage(p) {
  if (!p) return;
  const link = (hsInfo[p.ods_code] || {}).link, id = (link && link.company_id) || p.hubspot_company_id; if (!id) return hsOpen(p);
  hs = { p, want: hsDesired(p), busy: false }; $("hs-modal").classList.remove("hidden"); hsCompanyPage(String(id));
}
const hsRender = html => { $("hs-body").innerHTML = html; };
