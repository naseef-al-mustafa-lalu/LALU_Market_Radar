// Loading data, the loading pop-up, shareable URL state and tabs.
/* ---------- data ---------- */
/* Reads a whole table or view. PostgREST caps a response at 1,000 rows, so: one request that also returns a row count, then the remaining pages in parallel.
   Exact counts are cheap on a plain table (gp_practices) but make a view run twice, so views use the planner's estimate, which only sizes the first wave;
   any further pages are fetched in waves until a short page says the data has ended. */
const PAGE_N = 1000;
async function fetchAll(table, columns, order, hint = "planned") {
  const page = (from, count) => db.from(table).select(columns, count ? { count } : {}).order(order).range(from, from + PAGE_N - 1);
  const first = await page(0, hint); if (first.error) throw first.error;
  const out = [...(first.data || [])];
  if (out.length < PAGE_N) return out;
  if (hint === "exact" && typeof first.count === "number") {   // the count is exact: ask for exactly the pages that exist, in waves of 6, never beyond the end
    const pages = Math.ceil(first.count / PAGE_N);
    for (let from = 1; from < pages; from += 6) {
      const rs = await Promise.all(Array.from({ length: Math.min(6, pages - from) }, (_, i) => page((from + i) * PAGE_N)));
      for (const r of rs) { if (r.error) throw r.error; out.push(...r.data); }
    }
    return out;
  }
  let next = 1, wave = typeof first.count === "number" ? Math.min(6, Math.max(1, Math.ceil(first.count / PAGE_N) - 1)) : 4;
  for (;;) {
    const rs = await Promise.all(Array.from({ length: wave }, (_, i) => page((next + i) * PAGE_N)));
    let ended = false;
    for (const r of rs) { if (r.error) throw r.error; out.push(...r.data); if (r.data.length < PAGE_N) ended = true; }
    if (ended) return out;
    next += wave; wave = 4;
  }
}
// only the columns the screens read (the full table has ~60; fetching all of them for ~8,000 rows was most of the login wait)
const PRACTICE_COLS = "ods_code,org_kind,hubspot_company_id,hubspot_list_size,hubspot_org_type,hubspot_operating_status,hubspot_website,hubspot_parent_company_id,hubspot_successor_company_id,hubspot_branch_parent_company_id,hubspot_change_note,hubspot_company_status,hubspot_service_name,hubspot_product,hubspot_product_service,hubspot_first_start,hubspot_churned_date,hubspot_signed_size,hubspot_size_history,operational_start_date,operational_end_date,hubspot_commercial_model,hubspot_contracted_arr,hubspot_contract_terms,hubspot_contracted_src,hubspot_contract_start,hubspot_contract_end,hubspot_pipeline,hubspot_conversion_pipeline,hubspot_renewal_pipeline,practice_name,postcode,website,pcn_code,pcn_name,icb_name,total_patients,status,clinical_software,manager_name,manager_title,manager_email,manager_phone,manager_email_opt_out,lead_status,data_month,address,town,county,region,main_phone,main_email,main_email_opt_out,num_employees,annual_spend,org_notes,nhs_num_gp,gp_federation,oscar_categories,cqc_location_id,cqc_provider_id,cqc_provider_name,cqc_status,cqc_rating,cqc_last_inspection,cqc_manager_absent_date,group_name,group_size,hubspot_company_imported_at,hubspot_stage,hubspot_engaged,hubspot_customer,hubspot_synced_at,country,network_locked,merged_into,merged_note,merged_at,merged_by,merge_dismissed,closure_confirmed_at,closure_note,closed_by";
const PRICING_COLS = "ods_code,price_tier,tier_label,base_price,year1_price,est_arr,est_arr_year1,base_price_sar,est_arr_sar";
const HS_COLS = "ods_code,hs_contacts,hs_imported,hs_primary_imported,hs_last_imported_at,hs_primary_imported_at";
const NET_COLS = "id,kind,name,source_key,practices,patients,tier1,tier2,tier3,tier4,tier5,emis,systmone,cqc_concern,engaged,customers,hs_imported,arr_single,arr_customers,arr_single_sar,arr_customers_sar,arr_network_sar,confirmed,network_tier,network_tier_label,network_base_price,arr_network";
const BRANCH_COLS = "branch_code,branch_name,address,town,county,postcode,phone,opened,status,parent_code,parent_name,parent_role_name,kind,practice_code,resolution,matched_branch_code,match_status,match_note";
async function loadPractices() {
  const [base, pp, hs, br] = await Promise.all([fetchAll("gp_practices", PRACTICE_COLS, "ods_code", "exact"), fetchAll("practice_pricing", PRICING_COLS, "ods_code"), fetchAll("practice_hubspot", HS_COLS, "ods_code"), fetchAll("practice_branches", BRANCH_COLS, "branch_code").catch(() => [])]);
  branches = br.filter(b => b.status === "Active"); indexBranches();
  const m = new Map(pp.map(r => [r.ods_code, r])), h = new Map(hs.map(r => [r.ods_code, r]));
  practices = base.map(p => ({ ...p, ...(m.get(p.ods_code) || {}), ...(h.get(p.ods_code) || {}) }));
  byOds = new Map(practices.map(p => [p.ods_code, p]));
}
async function loadConfig() {
  const [t, st] = await Promise.all([db.from("pricing_tiers").select("*").order("tier"), db.from("pricing_settings").select("*").order("key")]);
  cfgTiers = t.data || []; cfgSettings = Object.fromEntries((st.data || []).map(r => [r.key, r]));
  const pt = cfgTiers.filter(x => x.route === "practice").sort((a, b) => a.tier - b.tier);
  tierOpts = pt.map((x, i) => { const hi = i ? pt[i - 1].threshold : null, lo = x.threshold;
    return [`Tier ${x.tier}`, `Tier ${x.tier} · ${hi ? (lo ? (lo / 1000) + "–" + (hi / 1000) + "k" : "<" + (hi / 1000) + "k") : (lo / 1000) + "k+"}`]; });   // [value, label] for the Tier picker (several can be chosen)
  renderTierMs();
}
async function loadSignals() {
  const { data } = await db.from("sales_triggers").select("*").order("detected_at", { ascending: false }).limit(500);
  signals = data || []; indexSignals(); renderSignals(); renderSignalTypes();
}
function indexSignals() {
  signalCodes = new Set(signals.map(s => s.ods_code)); signalCounts = new Map();
  signals.forEach(s => signalCounts.set(s.ods_code, (signalCounts.get(s.ods_code) || 0) + 1));
  refreshSigBadge();
}
async function refreshSigBadge() {   // every signal still marked new, counted in the database (the page only holds the newest 500)
  const { count } = await db.from("sales_triggers").select("id", { count: "exact", head: true }).or("status.is.null,status.eq.new");
  const n = count || 0;
  $("sig-badge").textContent = n.toLocaleString("en-GB"); $("sig-badge").classList.toggle("hidden", !n);
}
let netPrefetch = null;
// Federations and operating groups defined in HubSpot (association labels), and the HubSpot company behind each network
let hsNetDeals = [];   // deals created for a whole network (group, federation, PCN, ICB): a practice in that network is covered by it
async function loadHsOrgs() {
  try { hsNetDeals = (await db.from("hubspot_network_deals").select("deal_id,deal_name,org_id,covers")).data || []; } catch (e) { hsNetDeals = []; }
  try {
    const [m, c] = await Promise.all([fetchAll("hubspot_network_members", "kind,org_key,ods_code", "ods_code"), fetchAll("hubspot_org_companies", "org_id,company_id,hs_org_type,patient_list_size,patient_list_rollup", "org_id")]);
    hsMembers = new Map(); for (const r of m) { const k = r.kind + "|" + keyOf({ kind: r.kind, source_key: r.org_key }); (hsMembers.get(k) || hsMembers.set(k, new Set()).get(k)).add(r.ods_code); }
    hsOrgCo = new Map(c.map(r => [r.org_id, r]));
  } catch (e) { hsMembers = new Map(); hsOrgCo = new Map(); }
  try { hsNetCo = new Map(((await db.from("hubspot_network_company").select("org_id,company_id,company_name")).data || []).map(r => [r.org_id, r])); } catch (e) { hsNetCo = new Map(); }   // the company Atlas remembers for a network: matched once, then never asked again   // the networks still work from the practice columns
}
async function loadNetworks(prefetched) {
  await loadHsOrgs();
  try { networks = prefetched || await fetchAll("network_summary", NET_COLS, "id"); renderNetworks(); renderRevenue(); fillNetList(); renderSignals(); } catch (e) { $("n-count").textContent = "Networks unavailable: " + (e.message || e); }
}
/* ---------- loading pop-up (so a slow first load never looks like a crash) ---------- */
let slowTimer = null;
function loading(on, step) {
  $("loading").classList.toggle("hidden", !on);
  clearTimeout(slowTimer); $("load-slow").classList.add("hidden");
  if (on) { $("load-spin").classList.remove("hidden"); $("load-retry").classList.add("hidden"); $("load-step").textContent = step || "Starting…"; slowTimer = setTimeout(() => $("load-slow").classList.remove("hidden"), 6000); }
}
const loadStep = t => { $("load-step").textContent = t; };
function loadFailed(err) {
  $("load-spin").classList.add("hidden"); clearTimeout(slowTimer); $("load-slow").classList.add("hidden");
  $("load-step").textContent = "Could not load the data: " + (err && err.message ? err.message : err) + ". Check your connection and try again."; $("load-retry").classList.remove("hidden");
}
$("load-retry").onclick = () => startApp();
/* One loading pop-up: it stays until every page has what it needs (the practice list, networks, signals, suggestions, the first Contacts page and the Data page). */
async function startApp() {
  $("login").classList.add("hidden"); $("app").classList.remove("hidden"); applyDownloadRight();
  if (typeof loadAccess === "function") await loadAccess();   // businesses and teams this person can open (nav.js)
  loading(true, "Checking your sign-in and loading the price list…");
  try {
    loadStep("Loading practices, networks and the price list…");
    const [, , , run] = await Promise.all([loadConfig(), loadPractices(), netPrefetch = fetchAll("network_summary", NET_COLS, "id").catch(() => null), db.from("ingest_runs").select("finished_at").eq("status", "success").order("id", { ascending: false }).limit(1).then(r => r.data)]);
    loadStep("Loading signals…");
    if (!practices.length) $("rows").innerHTML = '<tr><td colspan="8" class="p-6 text-center text-slate-500 italic">No data yet, or your account is not authorised.</td></tr>';
    const icbs = [...new Set(practices.map(p => p.icb_name))].sort();
    $("f-icb").innerHTML = '<option value="">All ICBs</option>' + icbs.map(i => `<option>${esc(i)}</option>`).join("");
    await Promise.all([(async () => { await loadSignals(); await loadSignalSettings(); loadJobs().catch(() => {}); })(), (async () => { await loadMergeSuggestions(); renderMergers(); })()]);
    lastRunDate = run && run[0] ? fmtDate(run[0].finished_at) : null;
    $("refresh-badge").textContent = "Refreshed " + (lastRunDate || "never");
    await loadNetworks(await netPrefetch);
    loadStep("Loading contacts and data…"); const openCode = stateFromUrl();
    await Promise.all([ctPreload().catch(() => {}), renderData().catch(() => {})]);   // the first Contacts page and the Data page are ready before the pop-up goes
    loadStep("Preparing the dashboard…"); applyFilters(); showTab(currentTab, true); loading(false);
    if (openCode && byOds.get(openCode)) openDrawer(byOds.get(openCode));
    channel = db.channel("signals").on("postgres_changes", { event: "INSERT", schema: "public", table: "sales_triggers" }, p => { signals.unshift(p.new); indexSignals(); renderSignals(); if (currentTab === "practices") applyFilters(); })
      .subscribe(s => { $("sig-live").textContent = s === "SUBSCRIBED" ? "● live" : "offline"; });
  } catch (err) { $("refresh-badge").textContent = "Failed to load data: " + (err.message || err); $("refresh-badge").classList.remove("hidden"); loadFailed(err); }
}

/* keyboard: Enter or Space activates a focused row or sortable header, exactly like a click */
document.addEventListener("keydown", e => {
  if ((e.key === "Enter" || e.key === " ") && e.target.matches && e.target.matches("tr[tabindex], th[data-sort]") && !e.target.closest("#loading")) { e.preventDefault(); e.target.click(); }
});

/* ---------- shareable state: tab, filters, sort, network and open practice live in the web address ---------- */
const STATE_FIELDS = { q: "f-search", tier: "f-tier", hs: "f-hs", sw: "f-sw", cqc: "f-cqc", icb: "f-icb", country: "f-country", size: "f-size", st: "f-status" };
let restoringUrl = false;
function stateToUrl(push) {
  if (restoringUrl || !$("view-practices")) return;
  const u = new URLSearchParams();
  if (currentTab !== "dashboards") u.set("tab", currentTab);
  if (typeof WS !== "undefined" && accBiz().length + accTeams(WS.biz).length > 2) { u.set("b", WS.biz); u.set("t", WS.team); }
  for (const [k, id] of Object.entries(STATE_FIELDS)) if ($(id).value) u.set(k, $(id).value);
  if ($("f-sig").checked) u.set("sig", "1"); if ($("f-grp").checked) u.set("grp", "1"); if ($("f-closed").checked) u.set("cl", "1");
  if (sort.key !== "patients" || sort.dir !== -1) u.set("sort", sort.key + ":" + sort.dir);
  if (netFilter) u.set("net", [netFilter.kind, netFilter.key, netFilter.label].join("|"));
  if (currentTab === "networks" && netKind !== "pcn") u.set("nk", netKind);
  if (currentTab === "data" && dataSub !== "overview") u.set("ds", dataSub);
  if (currentTab === "signals" && sigSub !== "feed") u.set("ss", sigSub);
  if (currentTab === "contacts" && typeof ctSub !== "undefined" && ctSub !== "contacts") u.set("cs", ctSub);
  if (currentTab === "dashboards") { u.set("db", dbCurrent); if (Object.keys(dbParams).length) u.set("dp", JSON.stringify(dbParams)); }
  if (drawerCode) u.set("open", drawerCode);
  const qs = u.toString(), url = location.pathname + (qs ? "?" + qs : "") + location.hash;
  if (url !== location.pathname + location.search + location.hash) history[push ? "pushState" : "replaceState"](null, "", url);
}
function stateFromUrl() {
  const u = new URLSearchParams(location.search); restoringUrl = true;
  try {
    for (const [k, id] of Object.entries(STATE_FIELDS)) { const el = $(id); el.value = u.get(k) || ""; if (el.value !== (u.get(k) || "")) el.value = ""; }
    $("f-sig").checked = u.get("sig") === "1"; $("f-grp").checked = u.get("grp") === "1"; $("f-closed").checked = u.get("cl") === "1";
    const [k, d] = (u.get("sort") || "patients:-1").split(":"); sort = { key: SORTERS[k] ? k : "patients", dir: Number(d) === 1 ? 1 : -1 };
    const nf = (u.get("net") || "").split("|"); netFilter = nf.length === 3 && nf[0] ? { kind: nf[0], key: nf[1], label: nf[2] } : null;
    netKind = ["pcn", "group", "federation", "icb"].includes(u.get("nk")) ? u.get("nk") : "pcn";
    currentTab = TABS.includes(u.get("tab")) ? u.get("tab") : "dashboards";
    { const dd = dbDef(u.get("db")); if (dd) dbCurrent = dd.id; } try { dbParams = JSON.parse(u.get("dp") || "{}") || {}; } catch (e) { dbParams = {}; }
    setDataSub(["overview", "sources", "audit", "branches", "mergers", "connections", "pricing"].includes(u.get("ds")) ? u.get("ds") : "overview");
    ctSub = ["contacts", "review", "segments", "neverbounce", "settings"].includes(u.get("cs")) ? u.get("cs") : "contacts";
    setSigSub(["feed", "jobs", "settings"].includes(u.get("ss")) ? u.get("ss") : "feed");
  } finally { restoringUrl = false; }
  return u.get("open");
}
window.addEventListener("popstate", () => { if (!$("app").classList.contains("hidden")) { const open = stateFromUrl(); applyFilters(); renderNetworks(); showTab(currentTab, true); if (open && byOds.get(open)) openDrawer(byOds.get(open)); else closeDrawer(); } });

/* ---------- tabs ---------- */
const TABS = ["practices", "networks", "revenue", "signals", "audiences", "contacts", "dashboards", "cspractices", "csconversion", "csexpansion", "tasks", "data", "admin", "settings"]; let currentTab = "dashboards";
const SUBNAV = { networks: "net-kinds", signals: "sig-sub", audiences: "sig-sub", contacts: "ct-sub", dashboards: "db-sub", tasks: "tasks-sub", csconversion: "conv-sub", csexpansion: "exp-sub" };   // Data's sub-pages are in the Admin side menu   // tab -> its sub-tab strip in the second row (#subnav)
window.addEventListener("resize", () => { if (!$("subnav").classList.contains("hidden")) $("subnav").style.top = document.querySelector("#app > nav").offsetHeight + "px"; });
let lastPage = "dashboards";   // the page to go back to when leaving Admin
function showTab(which, fromUrl) {
  if (typeof tabAllowed === "function" && !tabAllowed(which)) which = "dashboards";   // each team sees its own pages (nav.js)
  if (which === "data" && currentTab !== "data") setDataSub("overview");
  const changed = currentTab !== which; currentTab = which;
  if (!["data", "admin", "settings"].includes(which)) lastPage = which;
  for (const t of TABS) $("view-" + t).classList.toggle("hidden", t !== which);
  if (typeof dbAliasOn === "function" && dbAliasOn(which)) { $("view-dashboards").classList.remove("hidden"); $("view-" + which).classList.add("hidden"); }   // CS pages that live in the dashboard frame
  navActive(which);     // nav.js: highlights the menu item and its group
  const strip = SUBNAV[which] || "page-sub"; $("subnav").classList.remove("hidden");      // the second row is always there (no page jump); pages without sub tabs show their name
  for (const id of Object.values(SUBNAV).concat("page-sub", "cs-sub")) $(id).classList.toggle("hidden", id !== strip);
  if (strip === "page-sub") $("page-sub-label").textContent = { practices: "Practices", settings: "Settings", admin: "Admin", data: "Data", cspractices: "All practices", csexpansion: "Expansion", revenue: "TAM Estimate" }[which] || "";
  if (strip) $("subnav").style.top = document.querySelector("#app > nav").offsetHeight + "px";
  document.documentElement.style.setProperty("--stick", document.querySelector("#app > nav").offsetHeight + $("subnav").offsetHeight + "px");   // where sticky page headers sit: under both bars
  if (which === "revenue") renderRevenue();
  if (which === "audiences") loadAudiences();
  if (which === "dashboards") { setDashboard(dbCurrent, fromUrl); if (!fromUrl && typeof csGo === "function") csGo("Main"); }   // a refresh keeps the page the address names
  if (typeof dbAliasOn === "function" && dbAliasOn(which)) openCsPage(which);
  if (which === "csexpansion" && typeof expStrip === "function") expStrip();
  if (which === "csconversion") { convStrip(); if (convSub === "pipeline" && typeof loadPipeline === "function") loadPipeline(); }
  if (which === "tasks" && typeof loadTasks === "function") loadTasks();
  if (which === "data" && typeof applyDataScope === "function") applyDataScope();
  if (which !== "settings" && typeof settingsGiveBack === "function") settingsGiveBack();   // return borrowed settings panels to their pages
  if (typeof sigStripSync === "function") sigStripSync();
  if (which === "contacts") loadContacts();
  if (which === "data" && Date.now() - dataAt > 30000) renderData();   // already drawn while loading; refreshed if it is older than 30 seconds
  if (which !== "practices") closeDrawer();
  if (!fromUrl) stateToUrl(changed);
}
for (const t of TABS) $("tab-" + t).onclick = () => { fromNetworks = false; if (t === "csexpansion" && typeof expSub !== "undefined") expSub = "growth"; showTab(t); };   // the Expansion menu item always opens List size growth
