// Networks tab, the network profile panel and the Revenue tab.
/* ---------- networks ---------- */
const keyOf = n => n.kind === "group" ? (n.source_key.startsWith("cqc:provider:") ? n.source_key.slice("cqc:provider:".length) : n.source_key) : n.source_key.slice(4);   // a group HubSpot defines keeps its own key (hs:<company id>)
const netRefKey = n => "net:" + n.kind + "|" + keyOf(n);
function netRefLead(n) {   // the network as a referral-group lead: the price card's Referral group section keeps its state under this key (see referral.js)
  const k = netRefKey(n); let l = refLeads.get(k); if (!l) refLeads.set(k, l = { refKey: k, ods_code: "", net: n, route: n.kind });
  return Object.assign(l, { net: n, practice_name: n.name, total_patients: Number(n.patients), price_tier: n.network_tier });
}
function openNetwork(kind, key, label) {
  const fromTab = currentTab === "networks";
  clearFilters(); closeDrawer();
  netFilter = { kind, key, label }; fromNetworks = fromTab;
  showTab("practices"); applyFilters();
}
/* ---------- network profile (side panel): how the network price is built and what it does to each practice ---------- */
// The PCNs and ICB a network is made of, worked out from its practices (so they always match the practice list): one clickable row each, with a HubSpot link where the record is known.
function netLinkedParts(n, members) {
  const pcns = new Map(), icbs = new Map();
  for (const p of members) {
    if (p.pcn_code) { const o = pcns.get(p.pcn_code) || { kind: "pcn", key: p.pcn_code, name: p.pcn_name || p.pcn_code, practices: 0, patients: 0 }; o.practices++; o.patients += Number(p.total_patients) || 0; pcns.set(p.pcn_code, o); }
    if (p.icb_name && p.icb_name !== "Unallocated ICB") { const k = p.icb_name.toLowerCase(), o = icbs.get(k) || { kind: "icb", key: k, name: p.icb_name, practices: 0, patients: 0 }; o.practices++; o.patients += Number(p.total_patients) || 0; icbs.set(k, o); }
  }
  const by = (a, b) => b.patients - a.patients;
  return { pcns: n.kind === "pcn" || n.kind === "icb" ? [] : [...pcns.values()].sort(by), icbs: n.kind === "icb" ? [] : [...icbs.values()].sort(by) };
}
// A small dot before a practice's name: green for a customer, teal for Freemium, amber for engaged (an open lead or deal in HubSpot); nothing for the rest, so the table stays quiet.
const STATE_DOT = { customer: ["bg-emerald-500", "Customer"], freemium: ["bg-teal-400", "Freemium customer"], engaged: ["bg-amber-400", "Engaged in HubSpot"] };
const stateDot = p => { const d = STATE_DOT[hsState(p)]; return `<span class="absolute left-0 top-[0.4em] inline-block h-2 w-2 rounded-full ${d ? d[0] : "bg-transparent"}"${d ? ` title="${d[1]}" role="img" aria-label="${d[1]}"` : ' aria-hidden="true"'}></span>`; };
// Same look as the practice profile: a small-caps section title with a chevron (folds like "Linked practices"), then rows with the name on the left and the figures on the right.
const netFold = (title, count, body, open) => `<details ${open ? "open" : ""} class="group border-t border-slate-100 pt-3"><summary class="flex items-center gap-2 cursor-pointer list-none select-none"><svg class="w-3 h-3 text-slate-400 transition-transform group-open:rotate-90" viewBox="0 0 20 20" fill="currentColor"><path d="M7 4l6 6-6 6z"/></svg><h4 class="text-xs font-bold uppercase tracking-wider text-slate-500">${title}</h4><span class="text-[11px] font-semibold bg-slate-100 text-slate-600 rounded-full px-2 py-0.5">${count}</span></summary><div class="mt-1">${body}</div></details>`;
function netLinkedHtml(parts) {
  const row = o => { const net = networks.find(x => x.kind === o.kind && keyOf(x) === o.key);
    return `<div class="flex items-start justify-between gap-3 py-0.5 text-sm"><span class="min-w-0 break-words">${net ? `<button type="button" class="np-link text-left text-lalu-teal-700 hover:underline" data-nk="${o.kind}" data-nkey="${esc(o.key)}">${esc(o.name)}</button>` : `<span class="text-slate-800">${esc(o.name)}</span>`}
      <span class="np-hs ml-1 text-xs" data-org="${net ? esc(net.id) : ""}"></span></span><span class="shrink-0 text-right text-slate-800"><span class="font-mono">${o.practices}</span> <span class="text-slate-500">practice${o.practices === 1 ? "" : "s"}</span> · <span class="font-mono">${o.patients.toLocaleString()}</span> <span class="text-slate-500">patients</span></span></div>`; };
  const block = (title, list, open) => list.length ? netFold(title, list.length, list.map(row).join(""), open) : "";
  return block("Linked PCNs", parts.pcns, parts.pcns.length <= 8) + block("ICB", parts.icbs, true);
}
function openNetworkProfile(n) {
  discountsOn = discountsDefault;   // every profile opens at list price
  hsShowBar(null);
  drawerCode = null; document.querySelectorAll("#rows tr.bg-lalu-teal-50").forEach(r => r.classList.remove("bg-lalu-teal-50"));
  const KIND = { pcn: "PCN / cluster", icb: "ICB / health board", group: "Provider group", federation: "Federation" }[n.kind] || n.kind, key = keyOf(n);
  const members = practices.filter(p => p.status === "Active" && netMatch(p, { kind: n.kind, key })).sort((a, b) => b.total_patients - a.total_patients);
  const list = Number(cfgSettings.list_price_per_patient?.value || 0);
  const route = cfgTiers.filter(t => t.route === n.kind).sort((a, b) => a.threshold - b.threshold);
  const row = route.find(t => t.tier === n.network_tier), base = n.network_base_price != null ? Number(n.network_base_price) : null;
  const next = route.find(t => t.threshold > n.patients && (!row || t.tier < row.tier));
  $("dr-title").textContent = n.name;
  $("dr-sub").innerHTML = `${chip(KIND, "bg-slate-100 text-slate-700")} ${n.network_tier ? chip("Tier " + n.network_tier + (row ? " · " + row.label : ""), TIER_CLS["Tier " + n.network_tier]) : ""} ${n.customers > 0 ? chip("Has a customer", "bg-emerald-100 text-emerald-800") : ""} ${n.confirmed === false ? chip("inferred: verify", "bg-amber-50 text-amber-700") + infoTip("This link between the practice and the network was inferred automatically (from Oscar or name matching) and nobody has confirmed it. Check it in the network profile or in HubSpot; confirmed links show no label.") : ""}`;
  const saving = n.arr_single != null && n.arr_network != null ? n.arr_single - n.arr_network : null;
  const price = !row || base == null ? '<div class="text-sm italic text-slate-500">No price route is configured for this kind of network (edit <code>pricing_tiers</code>).</div>' :
    priceCard({ patients: Number(n.patients), tierRow: row, route: n.kind, arr: n.arr_network, who: "the network", lead: netRefLead(n) }) +
    `<div class="net-disc ${discountsOn ? "" : "hidden"}"><div class="mt-3 rounded-lg bg-slate-50 border border-slate-200 p-3 text-sm"><div class="flex justify-between"><span class="text-slate-600">The same ${n.practices} ${n.practices === 1 ? "practice" : "practices"} signed separately</span><span class="font-mono">${gbpFull(n.arr_single)}</span></div>
      <div class="flex justify-between mt-0.5"><span class="text-slate-600">Network price</span><span class="font-mono font-semibold">${gbpFull(n.arr_network)}</span></div>
      <div class="flex justify-between mt-0.5 border-t border-slate-200 pt-1"><span class="font-medium">${saving > 0 ? "Network discount" : "Difference"}</span><span class="font-mono font-semibold ${saving > 0 ? "text-emerald-700" : ""}">${saving == null ? "–" : (saving > 0 ? "−" : "+") + gbpFull(Math.abs(saving))} <span class="text-xs font-normal text-slate-500">${n.arr_single && saving != null ? "(" + pct(Math.abs(saving) / n.arr_single) + ")" : ""}</span></span></div></div>
    ${n.arr_network_sar != null ? `<div class="mt-2 flex justify-between text-sm text-slate-600"><span>SAR only: network price (signed separately ${gbpFull(n.arr_single_sar)})</span><span class="font-mono">${gbpFull(n.arr_network_sar)}</span></div>` : ""}
    <p class="text-xs text-slate-500 mt-1">Routes are alternatives, not additive: the network price applies only if the whole network signs together.</p></div>`;
  const sitesOf = p => branchesByParent.get(p.ods_code) || [], siteCount = members.reduce((t, p) => t + sitesOf(p).length, 0);
  const rows = members.map(p => {
    const net = base != null ? p.total_patients * base * 12 : null;
    return `<tr class="border-t border-slate-100 hover:bg-lalu-teal-50/50 cursor-pointer" tabindex="0" role="button" data-ods="${esc(p.ods_code)}"><td class="py-1 pr-2"><div class="relative pl-3.5 font-medium leading-tight">${stateDot(p)}${esc(p.practice_name)}${p.merged_into ? " " + chip("merged", "bg-indigo-100 text-indigo-800") : isClosed(p) ? " " + chip("closed", "bg-slate-200 text-slate-700") : ""}</div><div class="pl-3.5 text-xs text-slate-500 font-mono">${esc(p.ods_code)}${sitesOf(p).length ? ` <button type="button" class="np-sites ml-1 rounded-full bg-sky-100 px-1.5 py-0.5 text-[11px] font-sans font-semibold text-sky-800 hover:bg-sky-200" data-for="${esc(p.ods_code)}" aria-expanded="false">▸ +${sitesOf(p).length} site${sitesOf(p).length > 1 ? "s" : ""}</button>` : ""}</div></td>
      <td class="px-1.5 text-right whitespace-nowrap"><div class="font-mono">${p.total_patients > 0 ? p.total_patients.toLocaleString() : "–"}</div>${p.price_tier ? `<div class="mt-0.5">${chip("T" + p.price_tier, TIER_CLS["Tier " + p.price_tier] || "")}</div>` : ""}</td>
      <td class="px-1.5 text-right font-mono whitespace-nowrap">${p.base_price != null ? "£" + rate3(Number(p.base_price)) : "–"}</td>
      <td class="px-1.5 text-right font-mono whitespace-nowrap">${gbpFull(p.est_arr)}</td>
      <td class="px-1.5 text-right font-mono text-slate-500 whitespace-nowrap">${gbpFull(p.est_arr_sar)}</td>
      <td class="px-1.5 text-right font-mono text-emerald-700 whitespace-nowrap">${net != null && p.total_patients > 0 ? gbpFull(net) : "–"}</td>
      <td class="px-1.5 text-right font-mono text-emerald-700 whitespace-nowrap">${net != null && p.total_patients > 0 ? gbpFull(net / 12) : "–"}</td></tr>` +
      (sitesOf(p).length ? `<tr class="np-sub hidden bg-slate-50" data-sub="${esc(p.ods_code)}"><td colspan="7" class="pl-4 pr-2 pb-1.5"><div class="text-[11px] font-semibold uppercase tracking-wider text-slate-500 pt-1">Branch sites of ${esc(p.practice_name)} <span class="normal-case font-normal">(list size, price and HubSpot sit on the practice)</span></div>${sitesOf(p).map(siteDetails).join("")}</td></tr>` : ""); }).join("");
  const sized = members.filter(p => p.total_patients > 0), totPts = sized.reduce((t, p) => t + p.total_patients, 0), totArr = base != null ? totPts * base * 12 : null;   // each practice at the network rate on its own list size; the totals are what a group deal covers
  const totalsRow = `<tfoot><tr class="border-t-2 border-slate-300 font-semibold"><td class="py-1.5 pr-2">Total (${sized.length} practice${sized.length === 1 ? "" : "s"} with a list size)</td><td class="px-1.5 text-right font-mono whitespace-nowrap">${totPts.toLocaleString()}</td><td></td><td class="px-1.5 text-right font-mono whitespace-nowrap">${gbpFull(sized.reduce((t, p) => t + (Number(p.est_arr) || 0), 0))}</td><td></td><td class="px-1.5 text-right font-mono text-emerald-700 whitespace-nowrap">${totArr != null ? gbpFull(totArr) : "–"}</td><td class="px-1.5 text-right font-mono text-emerald-700 whitespace-nowrap">${totArr != null ? gbpFull(totArr / 12) : "–"}</td></tr></tfoot>`;
  const hdr = ["Practice", "Patients<br>and tier", "£/pt/mo<br>alone", "ARR<br>alone", "SAR&#8209;only<br>alone", "ARR in<br>network", "MRR in<br>network"].map((h, i) => `<th class="${i === 0 ? "text-left" : "px-1.5 text-right"} pb-1 align-bottom text-[11px] font-medium leading-tight whitespace-nowrap">${h}</th>`).join("");
  const nCust = members.filter(p => ["customer", "freemium"].includes(hsState(p))).length, nEng = members.filter(p => hsState(p) === "engaged").length;
  const legend = nCust || nEng ? `<div class="mt-1 flex flex-wrap items-center gap-x-3 text-[11px] text-slate-500">${nCust ? `<span><span class="mr-1 inline-block h-2 w-2 rounded-full bg-emerald-500"></span>${nCust} customer${nCust === 1 ? "" : "s"}</span>` : ""}${nEng ? `<span><span class="mr-1 inline-block h-2 w-2 rounded-full bg-amber-400"></span>${nEng} engaged</span>` : ""}</div>` : "";
  const parts = netLinkedParts(n, members), linkedHtml = netLinkedHtml(parts);
  $("dr-body").innerHTML =
    `<div class="grid grid-cols-4 gap-2 text-center">${[["Practices", n.practices, siteCount ? "+" + siteCount.toLocaleString() + " branch site" + (siteCount > 1 ? "s" : "") : ""], ["Patients", Number(n.patients || 0).toLocaleString()], ["Engaged", n.engaged + " of " + n.practices], ["Customers", n.customers]]
      .map(([k, v, small]) => `<div class="rounded-lg bg-slate-50 py-2"><div class="text-base font-bold">${v}</div><div class="text-xs uppercase tracking-wider text-slate-500">${k}</div>${small ? `<div class="text-[11px] text-sky-800">${small}</div>` : ""}</div>`).join("")}</div>` +
    linkedHtml +
    (n.kind === "group" && /^cqc:provider:/.test(n.source_key || "") ? sec("CQC", `<div class="flex justify-between gap-3 py-0.5 text-sm"><span class="text-slate-500 shrink-0">Provider ID</span><a class="text-lalu-teal-700 hover:underline font-mono" target="_blank" rel="noopener" href="https://www.cqc.org.uk/provider/${encodeURIComponent(keyOf(n))}">${esc(keyOf(n))}</a></div>`) : "") +
    sec("HubSpot", '<div id="dr-hsnet" class="text-sm text-slate-500">Checking HubSpot…</div>') +
    sec("Pricing: " + KIND + " route", price + '<div id="np-dealcheck"></div>') +
    `<details open class="group border-t border-slate-100 pt-3"><summary class="flex items-center gap-2 cursor-pointer list-none select-none"><svg class="w-3 h-3 text-slate-400 transition-transform group-open:rotate-90" viewBox="0 0 20 20" fill="currentColor"><path d="M7 4l6 6-6 6z"/></svg><h4 class="text-xs font-bold uppercase tracking-wider text-slate-500">Linked practices: price alone vs in the network</h4><span class="text-[11px] font-semibold bg-slate-100 text-slate-600 rounded-full px-2 py-0.5">${members.length}</span></summary>${legend}<div class="overflow-x-auto mt-1"><table class="w-full text-xs"><thead class="text-slate-500"><tr>${hdr}</tr></thead><tbody>${rows}</tbody>${totalsRow}</table></div></details>` +
    sec("Signals and hiring", (() => {   // the practice profile's tiles, for every practice in the network
      const codes = new Set(members.map(p => p.ods_code));
      return sigTiles(signals.filter(x => (x.ods_code && codes.has(x.ods_code)) || x.org_id === n.id).slice(0, 8), jobAdverts.filter(j => codes.has(j.ods_code)).sort((a, b) => (b.post_date || "").localeCompare(a.post_date || "")).slice(0, 8));
    })()) +
    `<button id="np-view" class="w-full bg-lalu-teal-700 hover:bg-lalu-teal-800 text-white rounded-lg py-2 text-sm font-semibold">Filter the practice list to this network →</button>`;
  $("dr-body").scrollTop = 0;
  hsNetworkSection(n, parts); netDealCheck(n, members, row);
  $("dr-body").onclick = ev => { const tg = ev.target.closest(".np-sites"); if (tg) { const sub = $("dr-body").querySelector(`tr.np-sub[data-sub="${tg.dataset.for}"]`), open = sub.classList.toggle("hidden") === false; tg.setAttribute("aria-expanded", open); tg.textContent = (open ? "▾ " : "▸ ") + tg.textContent.slice(2); return; }
    const lk = ev.target.closest(".np-link"); if (lk) { const x = networks.find(y => y.kind === lk.dataset.nk && keyOf(y) === lk.dataset.nkey); if (x) openNetworkProfile(x); return; }
    const tr = ev.target.closest("tr[data-ods]"); if (tr && byOds.get(tr.dataset.ods)) { openDrawer(byOds.get(tr.dataset.ods)); return; } if (ev.target.closest("#np-view")) openNetwork(n.kind, key, n.name); };
  drawerOpened(); $("drawer").classList.remove("translate-x-full");
}
let netSort = { key: "open", dir: -1 };      // default: most practices still to approach
let netFreemiumCache = { len: -1, m: new Map() };
function netFreemium(n) {      // freemium practices in a network, worked out from the practice list so it matches what the network view shows
  if (netFreemiumCache.len !== practices.length) netFreemiumCache = { len: practices.length, m: new Map(), fp: practices.filter(p => p.status === "Active" && hsState(p) === "freemium") };
  const c = netFreemiumCache; if (!c.m.has(n.id)) { const key = keyOf(n); c.m.set(n.id, c.fp.filter(p => netMatch(p, { kind: n.kind, key })).length); }
  return c.m.get(n.id);
}
function renderNetworks() {
  $("net-kinds").innerHTML = Object.entries(NET_KINDS).map(([k, label]) =>
    `<button data-k="${k}" class="px-3 py-1 rounded-md ${k === netKind ? "bg-white shadow-sm" : "text-slate-500"}">${label} <span class="text-xs text-slate-500">${networks.filter(n => n.kind === k).length}</span></button>`).join("");
  $("net-kinds").querySelectorAll("button").forEach(b => b.onclick = () => { netKind = b.dataset.k; renderNetworks(); stateToUrl(); });
  const q = $("n-search").value.trim().toLowerCase(), multi = $("n-multi").checked, fc = $("n-cust").value, ft = $("n-tier").value, { key: srt, dir } = netSort;
  netList = networks.filter(n => n.kind === netKind && (!multi || n.practices >= 3) && (!q || n.name.toLowerCase().includes(q))
      && (!fc || (fc === "customer" ? n.customers > 0 : fc === "freemium" ? netFreemium(n) > 0 : !(n.customers > 0) && !netFreemium(n)))
      && (!ft || (ft === "0" ? !n.network_tier : String(n.network_tier) === ft)))
    .sort((a, b) => {
      const num = v => Number(v) || 0, ties = num(b.patients) - num(a.patients) || String(a.name).localeCompare(String(b.name));
      const v = { name: x => String(x.name).toLowerCase(), practices: x => num(x.practices), patients: x => num(x.patients), tier: x => num(x.network_tier) || 9, arr: x => num(x.arr_network || x.arr_single),
        engaged: x => num(x.engaged), customers: x => num(x.customers) * 1e9 + num(x.arr_customers), open: x => num(x.practices) - num(x.engaged) }[srt];
      const c = typeof v(a) === "string" ? v(a).localeCompare(v(b)) : v(a) - v(b);
      return (c * dir) || ties;
    });
  document.querySelectorAll("#view-networks th[data-sort]").forEach(th => { th.querySelector(".ns-arrow")?.remove(); if (th.dataset.sort === srt) th.insertAdjacentHTML("beforeend", `<span class="ns-arrow ml-1">${dir > 0 ? "▲" : "▼"}</span>`); th.setAttribute("aria-sort", th.dataset.sort === srt ? (dir > 0 ? "ascending" : "descending") : "none"); });
  netShown = 0; $("net-rows").innerHTML = ""; renderMoreNetworks();
  const one = { pcn: "PCN", group: "group", federation: "federation", icb: "ICB" }[netKind];
  $("n-count").textContent = `${netList.length.toLocaleString()} ${netList.length === 1 ? one : NET_KINDS[netKind].replace("Provider groups", "groups").replace("Federations", "federations")}`;
}
function renderMoreNetworks() {
  const slice = netList.slice(netShown, netShown + PAGE); netShown += slice.length;
  const frag = document.createDocumentFragment();
  for (const n of slice) {
    const open = n.practices - n.engaged, frees = netFreemium(n), tot = Math.max(n.practices, 1);
    const bar = (v, cls) => v ? `<div class="${cls}" style="width:${(v / tot) * 100}%" title="${v}"></div>` : "";
    const KIND = { pcn: "PCN", icb: "ICB", group: "group", federation: "federation" }[n.kind] || n.kind;
    const tr = document.createElement("tr"); tr.className = "hover:bg-lalu-teal-50/50 cursor-pointer"; tr.tabIndex = 0; tr.setAttribute("role", "button");
    tr.innerHTML = `<td class="px-3 py-2 align-top"><div class="font-semibold leading-tight">${esc(n.name)}</div>
        ${n.cqc_concern || n.confirmed === false ? `<div class="text-xs text-slate-500">${[n.cqc_concern ? chip(n.cqc_concern + " CQC flagged", "bg-amber-100 text-amber-800") : "", n.confirmed === false ? chip("inferred: verify", "bg-amber-50 text-amber-700") : ""].filter(Boolean).join(" · ")}</div>` : ""}</td>
      <td class="px-3 py-2 text-right font-mono align-top">${n.practices}</td>
      <td class="px-3 py-2 text-right font-mono align-top">${n.patients ? Number(n.patients).toLocaleString() : "–"}</td>
      <td class="px-3 py-2 whitespace-nowrap align-top">${n.network_tier ? chip("Tier " + n.network_tier, TIER_CLS["Tier " + n.network_tier]) : '<span class="text-slate-300">–</span>'}</td>
      <td class="px-3 py-2 text-right whitespace-nowrap align-top">${n.network_tier ? `<div class="font-mono font-semibold text-emerald-700">${gbpFull(n.arr_network)}</div><div class="text-xs text-slate-500">as ${KIND} · ${gbpFull(n.arr_single)} alone</div>`
        : `<div class="font-mono text-slate-500">${gbpFull(n.arr_single)}</div><div class="text-xs text-slate-500">no ${esc(KIND)} price route set</div>`}</td>
      <td class="px-3 py-2 text-right whitespace-nowrap align-top">${n.network_tier ? `<div class="font-mono text-slate-600">${gbpFull(n.arr_network_sar)}</div><div class="text-xs text-slate-500">${gbpFull(n.arr_single_sar)} alone</div>` : `<div class="font-mono text-slate-500">${gbpFull(n.arr_single_sar)}</div>`}</td>
      <td class="px-3 py-2 align-top"><div class="flex h-2 rounded overflow-hidden bg-slate-100">${bar(n.tier1, "bg-purple-700")}${bar(n.tier2, "bg-purple-500")}${bar(n.tier3, "bg-violet-300")}${bar(n.tier4, "bg-slate-300")}${bar(n.tier5, "bg-slate-200")}</div>
        <div class="text-xs text-slate-500 mt-0.5">${[n.tier1, n.tier2, n.tier3, n.tier4, n.tier5].map((v, i) => v ? "T" + (i + 1) + " " + v : "").filter(Boolean).join(" · ")}</div></td>
      <td class="px-3 py-2 text-xs whitespace-nowrap align-top"><div class="font-semibold">${n.engaged} of ${n.practices}</div>${open > 0 ? `<div class="text-xs text-slate-500">${open} to approach</div>` : '<div class="text-xs text-emerald-700">all engaged</div>'}</td>
      <td class="px-3 py-2 whitespace-nowrap align-top">${n.customers > 0 ? chip("Has " + (n.customers === 1 ? "a customer" : n.customers + " customers"), "bg-emerald-100 text-emerald-800") : ""}${frees > 0 ? (n.customers > 0 ? " " : "") + chip(frees + " freemium", HS_CLS.freemium) : ""}${n.customers > 0 || frees > 0 ? "" : '<span class="text-xs text-slate-300">no customers</span>'}</td>
      <td class="px-3 py-2 text-right align-top"><button class="text-lalu-teal-700 hover:underline text-xs whitespace-nowrap">View →</button></td>`;
    tr.onclick = () => openNetworkProfile(n);
    tr.querySelector("button").onclick = e => { e.stopPropagation(); openNetwork(n.kind, keyOf(n), n.name); };
    frag.appendChild(tr);
  }
  $("net-rows").appendChild(frag);
  $("n-more").classList.toggle("hidden", netShown >= netList.length);
  if (!netList.length) $("net-rows").innerHTML = '<tr><td colspan="10" class="p-6 text-center text-slate-500 italic">Nothing here yet. Federations appear once a source for them is loaded (currently the Oscar file).</td></tr>';
}
["n-search", "n-cust", "n-tier", "n-multi"].forEach(id => $(id).addEventListener(id === "n-search" ? "input" : "change", renderNetworks));
document.querySelector("#view-networks thead").addEventListener("click", e => { const th = e.target.closest("th[data-sort]"); if (!th) return; const k = th.dataset.sort; netSort = { key: k, dir: netSort.key === k ? -netSort.dir : (k === "name" || k === "tier" ? 1 : -1) }; renderNetworks(); });
$("n-save-aud").addEventListener("click", () => {      // the practices in the networks listed now, saved as a fixed audience
  const codes = [...new Set(netList.flatMap(n => { const key = keyOf(n); return practices.filter(p => p.status === "Active" && netMatch(p, { kind: n.kind, key })).map(p => p.ods_code); }))];
  const chips = [NET_KINDS[netKind], $("n-search").value.trim() && `“${$("n-search").value.trim()}”`, $("n-multi").checked && "3+ practices", $("n-cust").value && $("n-cust").selectedOptions[0].text, $("n-tier").value && $("n-tier").selectedOptions[0].text].filter(Boolean), summary = chips.join(", ");
  audModal("Save as audience", `<label class="block text-xs font-semibold text-slate-600">Name<input type="text" id="aud-name" class="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" value="${esc(summary.slice(0, 80))}" maxlength="80"></label>
    <p class="mt-3 text-sm"><b>${codes.length.toLocaleString()}</b> active practice${codes.length === 1 ? "" : "s"} in the <b>${netList.length.toLocaleString()}</b> network${netList.length === 1 ? "" : "s"} shown.</p><p class="mt-1 text-xs text-slate-500">Networks: ${esc(summary)}. This saves the practices as they are today; it will not pick up practices that join these networks later.</p>`,
    async () => { const name = $("aud-name").value.trim(); if (!name) throw new Error("Give the audience a name."); if (!codes.length) throw new Error("No practices in the networks shown."); const a = await audCreate(name, { criteria: null, pinned: codes, summary }); audDone(`Saved “${name}” with ${codes.length.toLocaleString()} practices.`, a); $("aud-open-it").onclick = () => audOpenIt(a); });
});
$("n-more").addEventListener("click", renderMoreNetworks);

/* ---------- revenue ---------- */
const sum = (a, f) => a.reduce((t, x) => t + (Number(f(x)) || 0), 0);
// Revenue scenario: all customers on All reports, all on SAR only, or a mix with an editable SAR-only share.
let revScen = "all", sarShare = 30;
const scen = (all, sar) => { all = Number(all) || 0; sar = Number(sar) || 0; return revScen === "sar" ? sar : revScen === "mix" ? all * (1 - sarShare / 100) + sar * sarShare / 100 : all; };
function routeData() {
  const act = practices.filter(p => p.status === "Active" && p.total_patients > 0);
  const net = k => networks.filter(n => n.kind === k && n.patients > 0);
  const netRoute = (key, name, unit) => ({ key, name, unit, list: net(key), tierOf: n => n.network_tier, pat: n => n.patients, val: n => scen(n.arr_network, n.arr_network_sar) });
  return [{ key: "practice", name: "Single practices", unit: ["practice", "practices"], list: act, tierOf: p => p.price_tier, pat: p => p.total_patients, val: p => scen(p.est_arr, p.est_arr_sar) },
    netRoute("pcn", "PCNs", ["PCN", "PCNs"]), netRoute("icb", "ICBs", ["ICB", "ICBs"]), netRoute("group", "Provider groups", ["group", "groups"]), netRoute("federation", "Federations", ["federation", "federations"])]
    .filter(r => r.key === "practice" || (cfgTiers.some(t => t.route === r.key) && r.list.length));
}
function renderRevenue() {
  if (!practices.length || !cfgTiers.length) return;
  const routes = routeData(), act = routes[0].list;
  $("rev-routes").innerHTML = routes.map(r => { const pat = sum(r.list, r.pat), arr = sum(r.list, r.val);
    return `<tr><td class="py-2 font-semibold">${r.name}</td><td class="py-2 text-right font-mono">${r.list.length.toLocaleString()}</td><td class="py-2 text-right font-mono">${(pat / 1e6).toFixed(2)}m</td>
      <td class="py-2 text-right font-mono font-semibold text-emerald-700">${gbp(arr)}</td><td class="py-2 text-right font-mono text-slate-500">£${(arr / 12 / Math.max(pat, 1)).toFixed(4)}</td></tr>`; }).join("");
  const scenBox = $("rev-scen");   // built once: re-creating the buttons would swallow a click that follows editing the share box
  if (!scenBox.children.length) { scenBox.innerHTML = [["all", "All reports"], ["sar", "SAR only"], ["mix", "Mix"]].map(([k, l]) => `<button data-s="${k}" class="px-2.5 py-1 rounded-md">${l}</button>`).join(""); scenBox.onclick = e => { const b = e.target.closest("button"); if (b) { revScen = b.dataset.s; renderRevenue(); } }; }
  scenBox.querySelectorAll("button").forEach(b => { const on = b.dataset.s === revScen; b.setAttribute("aria-pressed", on); b.className = "px-2.5 py-1 rounded-md " + (on ? "bg-white shadow-sm" : "text-slate-500"); });
  $("rev-share-wrap").classList.toggle("hidden", revScen !== "mix"); $("rev-share-wrap").classList.toggle("flex", revScen === "mix");
  $("rev-share").onchange = e => { sarShare = Math.min(100, Math.max(0, Number(e.target.value) || 0)); e.target.value = sarShare; renderRevenue(); };
  $("rev-metric").innerHTML = [["arr", "Est. ARR"], ["patients", "Patients"], ["count", "Count"]].map(([k, l]) => `<button data-m="${k}" class="px-2.5 py-1 rounded-md ${k === revMetric ? "bg-white shadow-sm" : "text-slate-500"}">${l}</button>`).join("");
  $("rev-metric").querySelectorAll("button").forEach(b => b.onclick = () => { revMetric = b.dataset.m; renderRevenue(); });
  const cell = (r, t) => { const m = r.list.filter(x => r.tierOf(x) === t); return revMetric === "arr" ? sum(m, r.val) : revMetric === "patients" ? sum(m, r.pat) : m.length; };
  const fmt = v => revMetric === "arr" ? gbp(v) : revMetric === "patients" ? (v / 1e6).toFixed(2) + "m" : v.toLocaleString();
  $("rev-matrix-head").innerHTML = `<tr><th class="py-1.5 text-left">Tier</th>${routes.map(r => `<th class="py-1.5 text-right">${r.name}</th>`).join("")}</tr>`;
  const labels = cfgTiers.filter(t => t.route === "practice").sort((a, b) => a.tier - b.tier);
  $("rev-matrix").innerHTML = labels.map(t => `<tr><td class="py-1.5">${chip("Tier " + t.tier, TIER_CLS["Tier " + t.tier] || "")} <span class="text-slate-500 text-xs">${esc(t.label)}</span></td>${routes.map(r => `<td class="py-1.5 text-right font-mono">${fmt(cell(r, t.tier))}</td>`).join("")}</tr>`).join("") +
    `<tr class="font-semibold"><td class="py-1.5">Total</td>${routes.map(r => `<td class="py-1.5 text-right font-mono">${fmt(revMetric === "arr" ? sum(r.list, r.val) : revMetric === "patients" ? sum(r.list, r.pat) : r.list.length)}</td>`).join("")}</tr>`;
  const paying = p => p.hubspot_customer && p.hubspot_commercial_model !== "Freemium";
  const est = p => scen(p.est_arr, p.est_arr_sar), tam = sum(act, est);
  const contracted = act.filter(p => Number(p.hubspot_contracted_arr) > 0), cSum = sum(contracted, p => p.hubspot_contracted_arr);
  const fromDeals = contracted.filter(p => p.hubspot_contracted_src === "deal"), noValue = act.filter(p => paying(p) && !(Number(p.hubspot_contracted_arr) > 0));
  const pipe = act.filter(p => Number(p.hubspot_pipeline) > 0), conv = act.filter(p => Number(p.hubspot_conversion_pipeline) > 0), ren = act.filter(p => Number(p.hubspot_renewal_pipeline) > 0);
  const card = (label, value, sub, cls = "") => `<div class="rounded-lg border border-slate-200 p-3"><div class="text-xs font-semibold uppercase tracking-wider text-slate-500">${label}</div><div class="text-xl font-bold mt-1 ${cls}">${value}</div><div class="text-xs text-slate-500 mt-0.5">${sub}</div></div>`;
  const pct = v => tam ? (v / tam * 100).toFixed(1) + "% of TAM" : "";
  const inDeal = p => Number(p.hubspot_pipeline) > 0 || Number(p.hubspot_conversion_pipeline) > 0;
  $("rev-bridge").innerHTML = card("TAM (estimate)", gbp(tam), `${act.length.toLocaleString()} active practices, priced from list size`) +
    card("Contracted ARR", gbp(cSum), `${contracted.length.toLocaleString()} ${contracted.length === 1 ? "practice" : "practices"} · ${pct(cSum)}${fromDeals.length ? ` · ${fromDeals.length} from deals, unverified` : ""}`, "text-teal-700") +
    card("New-business pipeline", gbp(sum(pipe, p => p.hubspot_pipeline)), `${pipe.length.toLocaleString()} ${pipe.length === 1 ? "practice" : "practices"} · open Sales deals, raw amounts`) +
    card("Freemium conversion", gbp(sum(conv, p => p.hubspot_conversion_pipeline)), `${conv.length.toLocaleString()} ${conv.length === 1 ? "practice" : "practices"} · open Conversion deals moving Freemium to ReportSure`) +
    card("Open renewals", gbp(sum(ren, p => p.hubspot_renewal_pipeline)), `${ren.length.toLocaleString()} ${ren.length === 1 ? "practice" : "practices"} · already inside contracted ARR`) +
    card("Remaining headroom", gbp(Math.max(0, tam - sum(contracted, est) - sum(act.filter(p => !(Number(p.hubspot_contracted_arr) > 0) && inDeal(p)), est))), "TAM minus the estimate for contracted practices and practices with an open deal", "text-slate-700");
  const cmpEst = sum(contracted, est);
  $("rev-bridge-info").innerHTML = infoIcon(`Single-practice route, with real HubSpot values beside the estimate. Contracted practices are estimated at ${gbp(cmpEst)} but contract at ${gbp(cSum)} (${cmpEst ? ((cSum / cmpEst - 1) * 100).toFixed(0) : 0}%), so the estimate ${cSum < cmpEst ? "overstates" : "understates"} what customers actually pay.` +
    (noValue.length ? ` ${noValue.length} customer${noValue.length > 1 ? "s are" : " is"} at the Customer stage in HubSpot with no live contract value.` : "") + " Freemium was discontinued, so every Freemium customer is a conversion target. Pipeline amounts are raw and not probability-weighted. Contracted ARR is the same whichever route you sell by, because it comes from practice-level Services.");
  const custAll = act.filter(p => hsState(p) === "customer"), withModel = custAll.filter(p => p.hubspot_commercial_model), byModel = Object.entries(MODEL_KEY).filter(([k]) => k !== "Freemium").map(([k, l]) => [l, withModel.filter(p => p.hubspot_commercial_model === k).length]).filter(x => x[1]);
  const tiles = [["customer", HS_LABEL.customer, HS_CLS.customer, custAll, p => Number(p.hubspot_contracted_arr) > 0 ? p.hubspot_contracted_arr : est(p), () => byModel.map(([l, v]) => v + " " + l).join(" · ") + (withModel.length < custAll.length ? ` · <span class="text-amber-700">${custAll.length - withModel.length} with no Commercial Model: set in HubSpot</span>` : "") + "; contracted where known, else estimated"],
    ["freemium", "Freemium: to convert", HS_CLS.freemium, act.filter(p => hsState(p) === "freemium"), est, m => `estimated · ${m.filter(p => Number(p.hubspot_conversion_pipeline) > 0).length} with an open conversion deal`],
    ...["engaged", "imported", "company", "none"].map(st => [st, HS_LABEL[st], HS_CLS[st], act.filter(p => hsState(p) === st), est, () => "estimated"])];
  $("rev-pipeline").innerHTML = tiles.map(([, label, cls, m, val, subf]) =>
    `<div class="rounded-lg border border-slate-200 p-3"><div>${chip(label, cls)}</div><div class="text-xl font-bold mt-1">${gbp(sum(m, val))}</div><div class="text-xs text-slate-500">${m.length.toLocaleString()} ${m.length === 1 ? "practice" : "practices"} · ${subf(m)}</div></div>`).join("");
}

// A group, federation or PCN deal in HubSpot against what Atlas works out: practices priced at the network rate on their own list sizes, added up. Contracted size and MRR should match the deal.
let netDealState = null;   // the deals read from HubSpot, kept so each card re-prices when the calculator's switches change
async function netDealCheck(n, members, tierRow) {
  const box = $("np-dealcheck"); if (!box || !tierRow) return;
  try {
    const { data: dl } = await db.from("hubspot_network_deals").select("deal_id,deal_name,company_id,covers").eq("org_id", n.id).order("created_at", { ascending: false });
    if (!dl || !dl.length) { box.innerHTML = ""; netDealState = null; return; }
    const read = await Promise.all(dl.filter(x => x.company_id).slice(0, 6).map(async x => { try { return { dl: x, d: (await hsCall({ action: "read", companyId: String(x.company_id), dealId: String(x.deal_id) })).deal || {} }; } catch (e) { return null; } }));
    if (!document.body.contains(box)) return;
    netDealState = { n, deals: read.filter(Boolean), members, tierRow, others: dl.length > read.length }; netDealRender();
  } catch (e) { box.innerHTML = ""; netDealState = null; }
}
// Atlas's side is priced exactly as the calculator above is (its size, speed and term switches, list or monthly plan), on the practices each deal covers (all of them when a deal names none). With no size discount it shows the list-price figure the deal carries.
function netDealRender() {
  const box = $("np-dealcheck"), st = netDealState; if (!box || !st) return;
  const near = (a, b, tol = 0.01) => a != null && b != null && Math.abs(a - b) <= Math.max(1, Math.abs(b) * tol), row = (label, hsV, atV, ok) => `<tr class="border-t border-slate-100"><td class="py-1 pr-2">${label}</td><td class="px-2 text-right font-mono">${hsV}</td><td class="px-2 text-right font-mono">${atV}</td><td class="pl-2">${ok == null ? "" : ok ? '<span class="text-emerald-700">matches</span>' : '<span class="font-semibold text-amber-700">differs</span>'}</td></tr>`;
  const monthly = billing === "monthly", sz = discountsOn && !monthly ? Number(st.tierRow.size_discount) : 0, sp = speedOn && !monthly ? Number(st.tierRow.speed_discount) : 0, atRate = dealRate(sz + (monthly ? 0 : discretionary), monthly ? 0 : termDiscount(termYrs), sp);   // the discretionary discount is part of what a network deal is priced at too
  const covered = new Set(st.deals.flatMap(x => x.dl.covers || [])), none = st.members.filter(p => p.total_patients > 0 && !covered.has(p.ods_code));
  box.innerHTML = st.deals.map(({ dl, d }) => {
    const cov = (dl.covers || []).length ? st.members.filter(p => dl.covers.includes(p.ods_code)) : st.members, totPts = cov.reduce((t, p) => t + (p.total_patients > 0 ? p.total_patients : 0), 0), atMrr = totPts * atRate;
    const size = Number(d.contracted_patient_list_size) || null, mrr = Number(d.amount) / 12 || null, rate = Number(d.actual_value_per_patient_calculated) || null;
    return `<div class="mt-3 rounded-lg border border-slate-200 p-3 text-sm"><div class="flex items-start justify-between gap-2"><div class="font-semibold">Deal in HubSpot: ${hsLink("0-3", dl.deal_id, esc(d.dealname || dl.deal_name || "open deal"))} <span class="text-xs font-normal text-slate-500">covers ${(dl.covers || []).length ? cov.length + " of " + st.members.length + " practices" : "the network (no practices named on the deal)"}</span></div><button type="button" class="net-push shrink-0 rounded-md bg-lalu-navy px-3 py-1 text-xs font-semibold text-white hover:bg-lalu-navy-700" data-deal="${esc(dl.deal_id)}">Push pricing</button></div>
      <table class="mt-1 w-full text-xs"><thead class="text-slate-500"><tr><th class="text-left font-medium">Figure</th><th class="px-2 text-right font-medium">HubSpot</th><th class="px-2 text-right font-medium">Atlas</th><th></th></tr></thead><tbody>
      ${row("Contracted list size", size ? size.toLocaleString() : "not set", totPts.toLocaleString(), size ? near(size, totPts, 0.005) : false)}${row("MRR", mrr ? gbpFull(mrr) : "no amount", gbpFull(atMrr), mrr ? near(mrr, atMrr) : false)}${row("Net price per patient", rate ? "£" + rate3(rate) : "not calculated", totPts ? "£" + rate3(atRate) : "–", rate && totPts ? near(rate, atRate, 0.02) : null)}</tbody></table></div>`;
  }).join("") + (st.others ? '<p class="mt-2 text-xs text-slate-500">More deals exist on this network than are shown here.</p>' : "") +
    (covered.size && none.length ? `<div class="mt-3 rounded-lg bg-slate-50 p-3 text-xs text-slate-600"><b>${none.length} practice${none.length === 1 ? "" : "s"} not on any deal yet:</b> ${none.slice(0, 12).map(p => esc(p.practice_name)).join(", ")}${none.length > 12 ? " and " + (none.length - 12) + " more" : ""}</div>` : "");
}

// After a push the card reads the deal again; "Push pricing" opens the same preview and write as a practice's, on the practices that deal covers.
const netDealRefresh = () => { if (netDealState) netDealCheck(netDealState.n, netDealState.members, netDealState.tierRow); };
document.addEventListener("click", async e => {
  const b = e.target.closest(".net-push"); if (!b || !netDealState) return;
  const x = netDealState.deals.find(y => String(y.dl.deal_id) === b.dataset.deal), n = netDealState.n; if (!x) return;
  const p = hsNetEntity(n, netDealState.members, x.dl.covers || []);
  hs = { p, net: n, members: netDealState.members, want: hsDesired(p), linked: true }; $("hs-modal").classList.remove("hidden"); hsTitle("Push pricing"); hsRender(hsSkeleton(3));
  try { Object.assign(hs, await hsCall({ action: "read", companyId: String(x.dl.company_id), dealId: String(x.dl.deal_id) })); hsPreview(); } catch (err) { hsRender(`<p class="text-rose-700">${esc(err.message)}</p>`); }
});
