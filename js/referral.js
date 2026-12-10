// Referral group: price a lead's deal on the combined list size of the practices they can sign (see README, "Referral group"). Loaded after practices.js.
/* The lead and every practice they bring are priced on the combined list size, using the single-practice size-discount table. The extra discount over each
   practice's own size discount is the REFERRAL DISCOUNT, conditional on the others signing. Speed, term and product come from the price card, never from here. */
const REFERRAL_DAYS = 90;
const HS_REFERRAL_WRITES = true;   // HubSpot's Total Discount % formula includes referral_discount (confirmed 24 Oct 2026)
const referralState = new Map();    // lead ODS -> { open, sel: Set of codes, extra: [{ code, name, patients }], manual: bool }
const refKeyOf = lead => lead.ods_code || lead.refKey;   // a practice by its ODS code, a network (PCN, group, federation, ICB) by its own key
const refLeads = new Map();    // network key -> the network as a lead (see netRefLead in networks.js)
const refNoun = (lead, n) => lead && lead.net ? (n > 1 ? "networks or practices" : "network or practice") : (n > 1 ? "practices" : "practice");
const refState = lead => { let s = referralState.get(refKeyOf(lead)); if (!s) referralState.set(refKeyOf(lead), s = { open: false, sel: new Set(), extra: [], manual: false, alone: false }); return s; };
const refTiers = lead => cfgTiers.filter(t => t.route === ((lead && lead.route) || "practice")).sort((a, b) => b.threshold - a.threshold);   // the lead's own route (practice, or the network's kind), largest threshold first
const refTierFor = (n, lead) => refTiers(lead).find(t => n >= t.threshold) || null;
const refN = n => Math.round(n).toLocaleString("en-GB");

// The practices in the lead's PCN that could sign (largest first); customers stay in the list but cannot be added (they already pay).
// The ICB a PCN sits in: the ICB of its practices (a PCN carries no ICB of its own).
let refIcbs = null;
function refIcbOf(n) {
  if (n.kind !== "pcn") return "";
  if (!refIcbs) { refIcbs = new Map(); practices.forEach(p => { if (p.pcn_code && p.icb_name && p.icb_name !== "Unallocated ICB" && !refIcbs.has(p.pcn_code)) refIcbs.set(p.pcn_code, p.icb_name); }); }
  return refIcbs.get(keyOf(n)) || "";
}
const refSameArea = (lead, x) => lead.route !== "pcn" || !refIcbOf(lead.net) || refIcbOf(x) === refIcbOf(lead.net);   // a PCN's group is the PCNs in its own ICB
function refCandidates(lead) {
  if (lead.net) return networks.filter(x => x.kind === lead.route && keyOf(x) !== keyOf(lead.net) && Number(x.patients) > 0 && refSameArea(lead, x)).sort((a, b) => b.patients - a.patients).map(x => ({ code: "net:" + x.kind + "|" + keyOf(x), org: String(x.id), name: x.name, patients: Number(x.patients), customer: false, pcn: x.name }));   // a network's group: other networks of its kind
  return practices.filter(x => x.ods_code !== lead.ods_code && lead.pcn_code && x.pcn_code === lead.pcn_code && x.status === "Active" && !x.merged_into && x.total_patients > 0)
    .sort((a, b) => b.total_patients - a.total_patients).map(x => ({ code: x.ods_code, name: x.practice_name, patients: x.total_patients, customer: !!x.hubspot_customer, pcn: x.pcn_name }));
}
const refPool = lead => [...refCandidates(lead), ...refState(lead).extra.filter(e => !refCandidates(lead).some(c => c.code === e.code))];
const refPicked = lead => refPool(lead).filter(c => refState(lead).sel.has(c.code));

// Active referral groups saved by earlier pushes, by member ODS. A practice that is a member of one is quoted at the group rate by default (the group still has to sign within 90 days).
let refGroups = null, refGroupsBusy = false;
async function refLoadGroups() {
  if (refGroupsBusy) return; refGroupsBusy = true;
  try { const { data } = await db.from("referral_groups").select("*").eq("status", "active"), m = new Map(); (data || []).forEach(g => (g.members || []).forEach(x => { if (x.ods) m.set(x.ods, g); })); refGroups = m; } catch (e) { refGroups = new Map(); }
  refGroupsBusy = false; repaintPriceCards(); hsRefreshBars();
}
const refMembership = p => { if (p.net || p.refKey) return null; if (refGroups === null) { refLoadGroups(); return null; } const g = refGroups.get(p.ods_code); return g && g.lead_ods !== p.ods_code && g.combined_patients && !(g.expires_at && new Date(g.expires_at) < Date.now()) ? g : null; };

// null when no practices are ticked (or the lead has no price tier); otherwise the combined size, both tiers and the extra discount.
function referralFor(lead) {
  const picked = refPicked(lead), own = refTierFor(lead.total_patients, lead);
  if (!own) return null;
  if (!picked.length) {   // not leading a group here: a member of a saved group is priced at its rate unless "Price alone" was chosen
    const g = refState(lead).alone ? null : refMembership(lead); if (!g) return null;
    const grp = refTierFor(Number(g.combined_patients), lead), ownSize = Number(own.size_discount), groupSize = Number(grp.size_discount);
    return { picked: [], n: (g.members || []).length, combined: Number(g.combined_patients), ownTier: own, groupTier: grp, ownSize, groupSize, extra: Math.max(0, groupSize - ownSize), member: g };
  }
  const combined = lead.total_patients + picked.reduce((t, c) => t + c.patients, 0), grp = refTierFor(combined, lead);
  const ownSize = Number(own.size_discount), groupSize = Number(grp.size_discount);
  return { picked, n: picked.length, combined, ownTier: own, groupTier: grp, ownSize, groupSize, extra: Math.max(0, groupSize - ownSize) };
}
const referralExtraFor = lead => (lead && lead.total_patients > 0 && billing !== "monthly" ? (referralFor(lead) || { extra: 0 }).extra : 0);
// What the push sends alongside the discount: who was counted, for the note, the tracking table and the deal links.
const referralPayload = lead => { const r = referralFor(lead); return r && r.extra > 0 && r.picked.length ? { extra: r.extra, combined: r.combined, ...(lead.net ? { leadKey: refKeyOf(lead) } : {}), members: r.picked.map(c => ({ ods: /^(manual|net:)/.test(c.code) ? "" : c.code, org: c.org || "", name: c.name, patients: c.patients })) } : null; };
const referralActive = lead => referralExtraFor(lead) > 0;

// Ladder: the distinct size-discount steps of the single-practice table (equal discounts merged), the first step drawn twice as wide.
function refLadder(lead, ref) {
  const steps = []; refTiers(lead).slice().reverse().forEach(t => { const d = Number(t.size_discount), last = steps[steps.length - 1]; if (!last || last.d !== d) steps.push({ min: t.threshold, d }); });
  const W = steps.map((s, i) => (i === 0 ? 2 : 1)), total = W.reduce((a, b) => a + b, 0), top = steps[steps.length - 1].min + (steps[steps.length - 1].min - (steps[steps.length - 2] || { min: 0 }).min);
  const pos = v => { const x = Math.min(v, top); let i = steps.length - 1; while (i > 0 && x < steps[i].min) i--; const end = i + 1 < steps.length ? steps[i + 1].min : top; return (W.slice(0, i).reduce((a, b) => a + b, 0) + W[i] * (x - steps[i].min) / (end - steps[i].min)) / total * 100; };
  const lab = v => Math.min(86, Math.max(14, pos(v)));   // keep the marker labels inside the bar
  const shade = ["bg-slate-200 text-slate-700", "bg-teal-100 text-teal-900", "bg-teal-300 text-teal-950", "bg-lalu-teal-700 text-white"], cols = W.map(w => w + "fr").join(" ");
  const bar = steps.map((s, i) => `<div class="flex h-7 items-center justify-center rounded text-[11px] font-bold ${shade[Math.min(i, 3)]}">${pct(s.d)}</div>`).join("");
  const ticks = steps.map((s, i) => `<span class="text-[10.5px] tabular-nums text-slate-500">${i === 0 ? "under " + refN(steps[1] ? steps[1].min : 0) : refN(s.min) + (i === steps.length - 1 ? "+" : "")}</span>`).join("");
  return `<div class="relative pt-5 pb-6" aria-hidden="true">
    <div class="absolute top-0 -translate-x-1/2 transition-[left]" style="left:${lab(lead.total_patients)}%"><div class="rounded-full bg-slate-200 px-2 py-0.5 text-[10.5px] font-bold text-slate-600 whitespace-nowrap">Alone ${refN(lead.total_patients)}</div></div>
    <div class="grid gap-[3px]" style="grid-template-columns:${cols}">${bar}</div><div class="mt-0.5 grid gap-[3px]" style="grid-template-columns:${cols}">${ticks}</div>
    ${ref ? `<div class="absolute bottom-0 -translate-x-1/2 transition-[left]" style="left:${lab(ref.combined)}%"><div class="rounded-full bg-lalu-teal-700 px-2 py-0.5 text-[10.5px] font-bold text-white whitespace-nowrap">Group ${refN(ref.combined)}</div></div>` : ""}</div>`;
}

// What would reach the next size-discount step: the smallest PCN practice that does it on its own.
function refTip(lead, ref) {
  const combined = ref ? ref.combined : lead.total_patients, next = refTiers(lead).slice().reverse().find(t => t.threshold > combined && Number(t.size_discount) > Number(refTierFor(combined, lead).size_discount));
  if (!next) return `<b>Top step reached.</b> More ${lead.net ? "networks or practices" : "practices"} will not lower the rate further.`;
  const need = next.threshold - combined, pool = refPool(lead).filter(c => !c.customer && !refState(lead).sel.has(c.code)).sort((a, b) => a.patients - b.patients), one = pool.find(c => c.patients >= need);
  return `<b>${refN(need)} more patients</b> reach ${pct(Number(next.size_discount))} off` + (one ? `: <b>${esc(one.name)}</b> (${refN(one.patients)}) would do it.` : pool.length ? `. It would take more than one ${lead.net ? "network or practice" : "practice"}.` : ".");
}

// A member of a saved group: one clean card instead of the picker, with a way out.
function referralMemberCard(lead, g) {
  const s = refState(lead), own = refTierFor(lead.total_patients, lead), grp = refTierFor(Number(g.combined_patients), lead), monthly = billing === "monthly";
  const sp = speedOn && !monthly ? Number(own.speed_discount) : 0, term = monthly ? 0 : termDiscount(termYrs), extra = Math.max(0, Number(grp.size_discount) - Number(own.size_discount));
  const save = yearly(lead.total_patients, dealRate(Number(own.size_discount), term, sp)) - yearly(lead.total_patients, dealRate(Number(own.size_discount) + extra, term, sp));
  const leadName = byOds.get(g.lead_ods)?.practice_name || g.lead_ods, by = g.expires_at ? fmtDate(g.expires_at) : "";
  return `<div class="mt-3 rounded-xl border ${s.alone ? "border-slate-200 bg-slate-50" : "border-amber-200 bg-amber-50/70"} p-3" data-rg="${esc(refKeyOf(lead))}">
    <div class="flex items-start justify-between gap-3"><div class="min-w-0"><div class="text-sm font-semibold">Part of ${esc(leadName)}'s referral group ${s.alone ? chip("Priced alone", "bg-slate-200 text-slate-700") : chip("Group price", "bg-amber-100 text-amber-800")}</div>
      <p class="mt-0.5 text-xs text-slate-600">${refN(g.combined_patients)} patients combined · ${pct(Number(grp.size_discount))} size discount${extra > 0 ? ` (${pct(extra)} more than alone)` : ""}${by ? ` · the group needs to sign by ${esc(by)}` : ""}${!s.alone && save > 0 && !monthly ? ` · saves ${gbpFull(save)} a year` : ""}</p></div>
      <button type="button" class="rg-alone shrink-0 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold hover:bg-slate-50" data-lead="${esc(refKeyOf(lead))}">${s.alone ? "Use group price" : "Price alone"}</button></div></div>`;
}
function referralPanel(lead, id) {
  const mg = refState(lead).sel.size ? null : (refState(lead).alone ? refMembership(lead) : referralFor(lead)?.member);
  if (mg) return referralMemberCard(lead, mg);
  const s = refState(lead), ref = referralFor(lead), cands = refCandidates(lead), open = s.open;
  const summary = ref ? `${refN(ref.combined)} patients · ${pct(ref.groupSize)} size discount` : lead.net ? "Price this deal on the networks and practices they can sign" : "Price this deal on the practices they can sign";
  const total = ref ? ref.combined : lead.total_patients;
  const row = c => {
    const on = s.sel.has(c.code), after = on ? total : total + c.patients, tier = refTierFor(after, lead);
    const go = c.customer && !on ? `<span class="rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-800">Customer</span>` : on ? `<span class="text-xs font-bold text-emerald-700">Included</span>` : `<span class="text-xs tabular-nums text-slate-500">→ ${refN(after)} · <b class="text-lalu-teal-700">${pct(Number(tier.size_discount))}</b></span>`;
    return `<label class="grid cursor-pointer grid-cols-[auto_1fr_auto] items-center gap-2.5 border-t border-slate-100 px-3 py-2 first:border-0 hover:bg-lalu-teal-50/60 ${c.customer ? "opacity-60 cursor-not-allowed" : ""}"><input type="checkbox" class="rg-chk h-4 w-4 accent-lalu-teal-700" data-lead="${esc(refKeyOf(lead))}" data-code="${esc(c.code)}" ${on ? "checked" : ""} ${c.customer ? "disabled" : ""}>
      <span class="min-w-0"><span class="block text-sm font-semibold leading-tight">${esc(c.name)}</span><span class="block text-[11.5px] tabular-nums text-slate-500">${/^net:/.test(c.code) ? "" : `<span class="font-mono">${esc(c.code)}</span> · `}${refN(c.patients)} patients</span></span><span class="text-right">${go}</span></label>`;
  };
  const extras = s.extra.filter(e => !cands.some(c => c.code === e.code));
  const body = !open ? "" : `<div class="space-y-4 border-t border-slate-200 p-3">
    <div><div class="mb-1 text-[11px] font-bold uppercase tracking-wider text-slate-500">Size discount by combined list size</div>${refLadder(lead, ref)}<p class="rounded-lg bg-lalu-teal-50 px-3 py-2 text-[12.5px]">${refTip(lead, ref)}</p></div>
    ${cands.length ? `<div><div class="mb-1 flex items-center justify-between"><div class="text-[11px] font-bold uppercase tracking-wider text-slate-500">${lead.net ? "Other " + ({ pcn: "PCNs / clusters", icb: "ICBs / health boards", group: "provider groups", federation: "federations" }[lead.route] || "networks") + (lead.route === "pcn" && refIcbOf(lead.net) ? " in " + esc(refIcbOf(lead.net)) : "") : "Practices in " + esc(lead.pcn_name)}</div><button type="button" class="rg-all text-xs font-semibold text-lalu-teal-700 underline" data-lead="${esc(refKeyOf(lead))}">${cands.filter(c => !c.customer).every(c => s.sel.has(c.code)) ? "Clear" : "Select all"}</button></div><div class="max-h-64 overflow-y-auto overscroll-contain rounded-lg border border-slate-200 bg-white">${cands.map(row).join("")}</div></div>`
      : `<p class="text-xs text-slate-500">${lead.net ? (lead.route === "pcn" && refIcbOf(lead.net) ? "No other PCNs in " + esc(refIcbOf(lead.net)) + " have a list size, so search for the practices they know." : "No other networks of this kind have a list size, so search for the practices they know.") : lead.pcn_code ? "No other practices in this PCN have a list size." : "This practice is not in a PCN, so search for the practices they know."}</p>`}
    <div class="space-y-2"><div class="text-[11px] font-bold uppercase tracking-wider text-slate-500">Others they know</div>
      <div class="relative"><input type="search" class="rg-q w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm" data-lead="${esc(refKeyOf(lead))}" placeholder="Search any practice by name, code or postcode" aria-label="Search practices to add" autocomplete="off"><div class="rg-results absolute left-0 right-0 top-full z-10 mt-1 hidden overflow-hidden rounded-lg border border-slate-200 bg-white shadow-lg"></div></div>
      ${extras.length ? `<div class="flex flex-wrap gap-1.5">${extras.map(e => `<span class="inline-flex items-center gap-1.5 rounded-full bg-lalu-teal-50 py-0.5 pl-2.5 pr-1 text-xs font-semibold">${esc(e.name)} · ${refN(e.patients)}<button type="button" class="rg-rm h-5 w-5 rounded-full bg-white text-slate-500 hover:text-slate-800" data-lead="${esc(refKeyOf(lead))}" data-code="${esc(e.code)}" aria-label="Remove ${esc(e.name)}">×</button></span>`).join("")}</div>` : ""}
      <button type="button" class="rg-manual text-xs font-semibold text-lalu-teal-700 underline" data-lead="${esc(refKeyOf(lead))}">Not in the list? Enter patients manually</button>
      ${s.manual ? `<div class="grid grid-cols-[1fr_7rem_auto] gap-1.5"><input class="rg-mn rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm" placeholder="Practice name (optional)" aria-label="Practice name"><input type="number" min="1" class="rg-mp rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm" placeholder="Patients" aria-label="Patients"><button type="button" class="rg-madd rounded-md bg-lalu-teal-700 px-3 py-1.5 text-xs font-semibold text-white" data-lead="${esc(refKeyOf(lead))}">Add</button></div>` : ""}</div>
    ${ref ? referralResult(lead, ref) : `<p class="text-xs text-slate-500">Tick the ${lead.net ? "networks or practices" : "practices"} they can sign. The group price, the saving and what happens if they do not sign appear here. Speed discount, term and product follow the choices above.</p>`}</div>`;
  return `<div class="mt-3 overflow-hidden rounded-xl border border-slate-200 bg-white" data-rg="${esc(refKeyOf(lead))}">
    <button type="button" class="rg-toggle flex w-full items-center justify-between gap-3 bg-lalu-teal-50 px-3 py-2.5 text-left text-sm" data-lead="${esc(refKeyOf(lead))}" aria-expanded="${open}" aria-controls="rg-${id}"><span><span class="mr-1.5 inline-block transition-transform ${open ? "rotate-90" : ""}">▸</span><b>Referral group</b></span><span class="text-right text-xs font-semibold text-lalu-teal-700">${summary}</span></button>
    ${refSavedHtml(lead)}<div id="rg-${id}">${body}</div></div>`;
}

// Alone against the group price, using the card's current product, term and speed choices.
function referralResult(lead, ref) {
  const monthly = billing === "monthly", term = monthly ? 0 : termDiscount(termYrs), sp = speedOn && !monthly ? Number(ref.groupTier.speed_discount) : 0, own = Number(ref.ownTier.speed_discount);
  const rAlone = dealRate(ref.ownSize, term, speedOn && !monthly ? own : 0), rGroup = dealRate(ref.ownSize + ref.extra, term, sp), yAlone = yearly(lead.total_patients, rAlone), yGroup = yearly(lead.total_patients, rGroup), save = yAlone - yGroup;
  return `<div class="space-y-2 rounded-xl border border-slate-200 p-3">
    <div class="grid grid-cols-2 gap-3"><div><div class="text-[11px] font-bold uppercase tracking-wider text-slate-500">Alone</div><div class="text-lg font-bold tabular-nums">£${rate3(rAlone)}</div><div class="text-xs tabular-nums text-slate-500">${gbpFull(yAlone)} a year</div></div>
      <div><div class="text-[11px] font-bold uppercase tracking-wider text-lalu-teal-700">Referral group</div><div class="text-lg font-bold tabular-nums text-lalu-teal-700">£${rate3(rGroup)}</div><div class="text-xs tabular-nums text-slate-500">${gbpFull(yGroup)} a year</div></div></div>
    ${save > 0.5 ? `<div class="text-sm font-semibold text-emerald-700">Saves the lead ${gbpFull(save)} a year, ${Math.round((rAlone - rGroup) / rAlone * 100)}% off.</div>` : `<div class="text-xs text-slate-500">No further saving yet: the combined list size is still in the same step.</div>`}
    <dl class="divide-y divide-slate-100 rounded-lg bg-slate-50 px-3 text-[12.5px] tabular-nums">
      ${[["Combined list size", `${refN(ref.combined)} patients across ${ref.n + 1} ${lead.net ? "networks and practices" : "practices"}`], ["Everyone pays", `£${rate3(rGroup)} p/month`], ["Group total", `${gbpFull(ref.combined * rGroup * 12)} a year`],
        ref.extra > 0 ? ["Referral discount", `${pct(ref.extra)} on top of its own ${pct(ref.ownSize)} size discount`] : ["Size discount", `${pct(ref.groupSize)} (no step gained yet)`]]
        .map(([k, v]) => `<div class="flex items-baseline justify-between gap-3 py-1.5"><dt class="text-slate-500">${k}</dt><dd class="text-right font-semibold text-slate-800">${v}</dd></div>`).join("")}</dl>
    <div class="flex flex-wrap items-center justify-between gap-2"><span class="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800">Conditional on ${ref.n} ${refNoun(lead, ref.n)} signing within ${REFERRAL_DAYS} days ${infoIcon(`If they do not all sign in time, ${lead.practice_name} moves back to £${rate3(rAlone)} p/month (${gbpFull(yAlone)} a year).`)}</span>
      <button type="button" class="rg-copy rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold hover:bg-slate-50" data-lead="${esc(refKeyOf(lead))}">Copy summary</button></div></div>`;
}
function referralSummaryText(lead) {
  const ref = referralFor(lead); if (!ref) return "";
  const monthly = billing === "monthly", term = monthly ? 0 : termDiscount(termYrs), rAlone = dealRate(ref.ownSize, term, speedOn && !monthly ? Number(ref.ownTier.speed_discount) : 0), rGroup = dealRate(ref.ownSize + ref.extra, term, speedOn && !monthly ? Number(ref.groupTier.speed_discount) : 0);
  return `Referral group: ${[lead.practice_name, ...ref.picked.map(c => c.name)].join(" + ")}. ${refN(ref.combined)} patients, ${pct(ref.groupSize)} size discount, £${rate3(rGroup)} p/month (${termYrs}-year term${speedOn ? ", speed discount" : ""}). ${lead.practice_name} pays ${gbpFull(yearly(lead.total_patients, rGroup))} a year (alone ${gbpFull(yearly(lead.total_patients, rAlone))}). Conditional on ${ref.n} other ${ref.n > 1 ? "practices" : "practice"} signing within ${REFERRAL_DAYS} days, otherwise £${rate3(rAlone)}.`;
}

/* ---------- interactions (delegated; the price card repaints on every change, the search box only refreshes its own results) ---------- */
const refLead = el => byOds.get(el.dataset.lead) || refLeads.get(el.dataset.lead);
document.addEventListener("change", e => { const c = e.target.closest(".rg-chk"); if (!c) return; const lead = refLead(c), s = lead && refState(lead); if (!s) return; c.checked ? s.sel.add(c.dataset.code) : s.sel.delete(c.dataset.code); repaintPriceCards(); hsRefreshBars(); });
/* ---------- the saved group: which members have a deal yet, and whether the 90 days have run out (flag only; nothing is changed automatically) ---------- */
const refSaved = new Map();   // lead ODS -> { row, linked: Set of member ODS with a deal, loading }
const refMemberKey = m => m.ods || (m.org ? "org:" + m.org : "");   // a member is a practice (ODS code) or a network (organisation id)
async function refLinkedSet(members) {
  const codes = members.map(m => m.ods).filter(Boolean), orgs = members.map(m => m.org).filter(Boolean), linked = new Set(members.filter(m => m.deal_id).map(refMemberKey));
  if (codes.length) { const { data } = await db.from("hubspot_links").select("ods_code,deal_id").in("ods_code", codes); (data || []).forEach(l => { if (l.deal_id) linked.add(l.ods_code); }); }
  if (orgs.length) { const { data } = await db.from("hubspot_network_deals").select("org_id,deal_id").in("org_id", orgs); (data || []).forEach(l => { if (l.deal_id) linked.add("org:" + l.org_id); }); }   // a network member has a deal when a network deal was made for it
  return linked;
}
async function refLoadSaved(lead) {
  try {
    const k = refKeyOf(lead), { data } = await db.from("referral_groups").select("*").eq("lead_ods", k).eq("status", "active").limit(1), row = (data || [])[0] || null;   // a practice's group is saved under its ODS code, a network's under its key
    refSaved.set(k, { row, linked: row ? await refLinkedSet(row.members || []) : new Set() }); repaintPriceCards();
  } catch (e) { refSaved.set(refKeyOf(lead), { row: null, linked: new Set() }); }
}
const refMemberState = (m, linked) => linked.has(refMemberKey(m)) ? ["Deal linked", "text-emerald-700"] : (byOds.get(m.ods)?.hubspot_company_id || (m.org && hsOrgCo.get(m.org))) ? ["Waiting for a deal", "text-amber-700"] : ["Not in HubSpot", "text-slate-500"];
const refStatusLines = (members, linked) => members.map(m => { const [t, c] = refMemberState(m, linked); return `<div class="flex justify-between gap-3 border-t border-slate-100 py-1 text-xs first:border-0"><span class="truncate">${esc(m.name)}</span><span class="shrink-0 font-semibold ${c}">${t}</span></div>`; }).join("");
// A strip under the "Referral group" header once a group has been pushed for this lead.
function refSavedHtml(lead) {
  let c = refSaved.get(refKeyOf(lead)); if (!c) { refSaved.set(refKeyOf(lead), c = { row: null, linked: new Set() }); refLoadSaved(lead); }
  const g = c.row; if (!g) return "";
  const members = g.members || [], done = members.filter(m => c.linked.has(refMemberKey(m))).length, complete = done >= members.length, expired = !complete && g.expires_at && new Date(g.expires_at) < Date.now();
  const pill = complete ? '<span class="rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-800">Complete</span>'
    : expired ? '<span class="rounded-full bg-rose-100 px-2 py-0.5 text-[11px] font-semibold text-rose-800">Expired: check the discount</span>'
    : `<span class="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-800">Active · expires ${esc(fmtDate(g.expires_at))}</span>`;
  return `<div class="border-t border-slate-200 bg-white px-3 py-2"><div class="mb-1 flex items-center justify-between gap-2 text-xs"><span class="font-semibold text-slate-600">Pushed group · ${done} of ${members.length} deals linked</span>${pill}</div>${refStatusLines(members, c.linked)}${!complete && !expired && !lead.net ? `<div class="mt-2 text-right"><button type="button" class="rg-create rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold hover:bg-slate-50" data-lead="${esc(refKeyOf(lead))}">Create the missing deals</button></div>` : ""}${expired ? '<p class="mt-1 text-[11px] text-rose-700">The 90 days have passed with members still unsigned. Untick them and push to reprice the lead.</p>' : ""}</div>`;
}

document.addEventListener("click", e => {
  const t = e.target.closest(".rg-toggle, .rg-all, .rg-rm, .rg-manual, .rg-madd, .rg-add, .rg-copy, .rg-alone"); if (!t) { document.querySelectorAll(".rg-results").forEach(r => r.classList.add("hidden")); return; }
  const lead = refLead(t) || (t.closest("[data-rg]") && (byOds.get(t.closest("[data-rg]").dataset.rg) || refLeads.get(t.closest("[data-rg]").dataset.rg))); if (!lead) return; const s = refState(lead);
  if (t.classList.contains("rg-toggle")) s.open = !s.open;
  else if (t.classList.contains("rg-all")) { const c = refCandidates(lead).filter(x => !x.customer), every = c.every(x => s.sel.has(x.code)); c.forEach(x => every ? s.sel.delete(x.code) : s.sel.add(x.code)); }
  else if (t.classList.contains("rg-rm")) { s.extra = s.extra.filter(x => x.code !== t.dataset.code); s.sel.delete(t.dataset.code); }
  else if (t.classList.contains("rg-manual")) s.manual = !s.manual;
  else if (t.classList.contains("rg-alone")) s.alone = !s.alone;
  else if (t.classList.contains("rg-madd")) { const box = t.closest("[data-rg]"), n = parseInt(box.querySelector(".rg-mp").value, 10); if (!(n > 0)) { box.querySelector(".rg-mp").focus(); return; } const code = "manual" + (s.extra.length + 1); s.extra.push({ code, name: box.querySelector(".rg-mn").value.trim() || "Practice (manual)", patients: n }); s.sel.add(code); }
  else if (t.classList.contains("rg-add")) { const p = byOds.get(t.dataset.code); if (p && !s.extra.some(x => x.code === p.ods_code)) s.extra.push({ code: p.ods_code, name: p.practice_name, patients: p.total_patients }); s.sel.add(t.dataset.code); }
  else if (t.classList.contains("rg-copy")) { const text = referralSummaryText(lead), done = () => { t.textContent = "Copied"; setTimeout(() => { t.textContent = "Copy summary"; }, 1600); }; try { navigator.clipboard.writeText(text).then(done, () => { t.textContent = "Select and copy"; }); } catch (err) { t.textContent = "Select and copy"; } return; }
  repaintPriceCards(); hsRefreshBars();
  if (t.classList.contains("rg-manual")) document.querySelector(`[data-rg="${refKeyOf(lead)}"] .rg-mn`)?.focus();
});
document.addEventListener("input", e => {
  const q = e.target.closest(".rg-q"); if (!q) return; const lead = refLead(q), box = q.parentElement.querySelector(".rg-results"), term = q.value.trim().toLowerCase();
  if (!lead || term.length < 2) { box.classList.add("hidden"); return; }
  const taken = new Set([refKeyOf(lead), ...refCandidates(lead).map(c => c.code), ...refState(lead).extra.map(c => c.code)]);
  const hits = practices.filter(p => !taken.has(p.ods_code) && p.status === "Active" && !p.merged_into && !p.hubspot_customer && p.total_patients > 0 && [p.practice_name, p.ods_code, p.postcode].some(v => (v || "").toLowerCase().includes(term))).sort((a, b) => b.total_patients - a.total_patients).slice(0, 6);
  box.innerHTML = hits.length ? hits.map(p => `<button type="button" class="rg-add flex w-full justify-between gap-3 border-t border-slate-100 px-3 py-2 text-left text-sm first:border-0 hover:bg-lalu-teal-50" data-lead="${esc(refKeyOf(lead))}" data-code="${esc(p.ods_code)}"><span><span class="font-semibold">${esc(p.practice_name)}</span><br><span class="text-[11.5px] text-slate-500"><span class="font-mono">${esc(p.ods_code)}</span> · ${esc(p.pcn_name || "no PCN")}${p.hubspot_customer ? " · customer" : ""}</span></span><span class="tabular-nums text-slate-600">${refN(p.total_patients)}</span></button>`).join("")
    : '<div class="px-3 py-2 text-xs text-slate-500">No match (existing customers cannot be added). Try the code or postcode, or enter patients manually.</div>';
  box.classList.remove("hidden");
});
