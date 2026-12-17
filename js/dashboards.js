/* Dashboards tab: a menu of embedded dashboards. Each one is a self-contained page under dashboards/ shown in an iframe
   (so its styles and scripts cannot touch Atlas), reading its datasets from Supabase with the Atlas sign-in (see dashboards/runtime.js).
   To add a dashboard: build its page into dashboards/<id>/, publish its datasets with dashboard = '<id>', then add it to DASHBOARDS. */
const DASHBOARDS = [
  { id: "sales", biz: "care", team: "commercial", title: "Sales performance", blurb: "Origination, marketing, pipeline, targets and forecast from HubSpot", src: "dashboards/sales/index.html" },
  { id: "sales_shadow", biz: "care", team: "commercial", title: "Sales performance (preview)", blurb: "The next version of the Sales dashboard, on a copy of the data: nothing here is live", src: "dashboards/sales_shadow/index.html", preview: true },
  { id: "cs", biz: "care", team: "cs", title: "Customer Success", blurb: "Reports, customers and health, revenue and every practice's profile, synced from HubSpot after the Sales dashboard", src: "dashboards/cs/index.html" },
  { id: "cs_shadow", biz: "care", team: "cs", title: "Customer Success (preview)", blurb: "The next version of the Customer Success dashboard, on a copy of the data: nothing here is live", src: "dashboards/cs_shadow/index.html", preview: true },
];
/* Customer Success pages that are their own Atlas menu items but run in the CS dashboard frame */
const DB_ALIAS = { cspractices: "Practices", csconversion: "Conversion", csexpansion: "Expansion" };
const CS_TAB_OF = { Practices: "cspractices", Conversion: "csconversion", Expansion: "csexpansion", ExpansionOffset: "csexpansion" };
let dbFollowing = false; const dbPending = {}, dbSections = {};
let convSub = (() => { try { return localStorage.getItem("atlas.conv") || "pipeline"; } catch (e) { return "pipeline"; } })();   // Conversion: pipeline (Atlas page) or freemium (dashboard frame)
function dbAliasOn(tab) { return !!DB_ALIAS[tab] && !(tab === "csconversion" && convSub === "pipeline"); }
function convStrip() {
  document.querySelectorAll("#conv-sub [data-cv]").forEach((b) => { const on = b.dataset.cv === convSub; b.className = "px-3 py-1 rounded-md " + (on ? "bg-white shadow-sm" : "text-slate-500"); if (on) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); });
  const fr = document.getElementById("cp-fresh"); if (fr && convSub !== "pipeline") fr.textContent = dbUpdated.cs ? "Data to " + new Date(dbUpdated.cs).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "";
}
function setConvSub(v) { convSub = v; try { localStorage.setItem("atlas.conv", v); } catch (e) { /* private mode */ } showTab("csconversion"); }
document.querySelectorAll("#conv-sub [data-cv]").forEach((b) => (b.onclick = () => setConvSub(b.dataset.cv)));
let expSub = "growth";   // Expansion: list size growth (always the first view), or fee offset above 100%
const csPageOf = (tab) => (tab === "csexpansion" && expSub === "offset" ? "ExpansionOffset" : DB_ALIAS[tab]);
function expStrip() { document.querySelectorAll("#exp-sub [data-ex]").forEach((b) => { const on = b.dataset.ex === expSub; b.className = "px-3 py-1 rounded-md " + (on ? "bg-white shadow-sm" : "text-slate-500"); if (on) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); }); }
function setExpSub(v) { expSub = v === "offset" ? "offset" : "growth"; showTab("csexpansion"); }
document.querySelectorAll("#exp-sub [data-ex]").forEach((b) => (b.onclick = () => setExpSub(b.dataset.ex)));
const SECTION_LABEL = { Summary: "Overview" };   // the CS Overview's first section is called Overview in Atlas
const csOn = () => dbCurrent === "cs" || dbCurrent === "cs_shadow";   // the Customer Success dashboard, or its preview copy (only when the preview is the one selected)
const csId = () => (dbCurrent === "cs_shadow" ? "cs_shadow" : "cs");
function csGo(page) {   // move the CS frame to a page, unless it is there already or Atlas is following the frame
  if (dbFollowing || !csOn()) return;
  const id = csId(), f = dbFrames[id], cur = dbViews[id] && (dbViews[id].page || dbViews[id].tab);
  if (cur === page) return;
  if (f && f.contentWindow && dbViews[id]) f.contentWindow.postMessage({ type: "merge-params", params: { tab: page } }, location.origin); else dbPending[id] = page;
}
let csPendingPractice = "";
function csOpenPractice(name) {   // a practice's profile in the CS dashboard (from Tasks): All practices, searched and opened there
  csPendingPractice = name; showTab("cspractices");
  const f = dbFrames[csId()]; if (f && f.contentWindow && dbViews[csId()]) { f.contentWindow.postMessage({ type: "open-practice", name }, location.origin); csPendingPractice = ""; }
}
function openCsPage(tab) { const id = csId(), d = DASHBOARDS.find(x => x.id === id); if (!d) return; dbCurrent = id; setDashboard(id); csGo(csPageOf(tab)); csStrip(); }   // the selected CS dashboard: live, or the preview copy when that is the one open
function csStrip() {   // a practice profile on All practices: Atlas's second row shows the back link, the profile's tabs and the sample switcher
  const strip = document.getElementById("cs-sub"), label = document.getElementById("page-sub"); if (!strip) return;
  const sec = dbSections[csId()], on = !!(currentTab === "cspractices" && csOn() && sec && sec.kind === "profile" && sec.list.length);
  strip.classList.toggle("hidden", !on); if (currentTab === "cspractices") label.classList.toggle("hidden", on);
  if (!on) return;
  const post = (m) => { const f = dbFrames[csId()]; if (f && f.contentWindow) f.contentWindow.postMessage(m, location.origin); };
  strip.innerHTML = "";
  const back = document.createElement("button"); back.type = "button"; back.className = "cs-back"; back.textContent = "‹ All practices"; back.onclick = () => post({ type: "merge-params", params: { tab: "Practices" } }); strip.appendChild(back);
  sec.list.forEach((l, i) => {
    const b = document.createElement("button"); b.type = "button"; b.textContent = l.replace(/ & /g, " and ");
    if (sec.badges && sec.badges[i]) { const x = document.createElement("span"); x.className = "cs-badge"; x.textContent = sec.badges[i]; b.appendChild(x); }
    b.className = "px-3 py-1 rounded-md " + (i === sec.current ? "bg-white shadow-sm" : "text-slate-500"); if (i === sec.current) b.setAttribute("aria-current", "page");
    b.onclick = () => post({ type: "section-click", i }); strip.appendChild(b);
  });
  if (sec.sample) {
    const w = document.createElement("label"); w.className = "cs-sample"; w.textContent = "Sample";
    const s = document.createElement("select"); s.setAttribute("aria-label", "Mockup sample practice");
    sec.sample.options.forEach((o) => { const op = document.createElement("option"); op.value = o.v; op.textContent = o.l; if (o.v === sec.sample.value) op.selected = true; s.appendChild(op); });
    s.onchange = () => post({ type: "sample-set", value: s.value }); w.appendChild(s); strip.appendChild(w);
  }
}
const dbPreviewOn = () => { try { if (new URLSearchParams(location.search).has("preview")) localStorage.setItem("atlas.preview", "1"); return localStorage.getItem("atlas.preview") === "1"; } catch (e) { return false; } };   // the preview dashboard shows only when asked for: open Atlas with ?preview=1 (remembered in this browser)
const dbMine = () => DASHBOARDS.filter(d => (!d.preview || dbPreviewOn()) && (typeof WS === "undefined" || (d.biz === WS.biz && d.team === WS.team)));
let dbCurrent = "sales", dbParams = {}, dbUpdated = {}, dbViews = {};
const dbParamsBy = {};   // each dashboard keeps its own page and filters: CS's page name must never reach the Sales frame
const dbFrames = {};
function dbDef(id) { const m = dbMine(); return m.find(d => d.id === id) || m[0] || null; }
function dbRenderMenus() {
  const panel = document.getElementById("db-panel"); panel.innerHTML = "";
  if (!dbDef(dbCurrent)) panel.innerHTML = '<p class="px-3 py-2 text-sm text-slate-500">No dashboards for this team yet</p>';
  else if (dbDef(dbCurrent).id !== dbCurrent) dbCurrent = dbDef(dbCurrent).id;
  for (const d of dbMine()) {
    const b = document.createElement("button"); b.type = "button"; b.className = "nav-item"; b.dataset.db = d.id; b.setAttribute("role", "menuitem");
    b.innerHTML = '<span class="nav-ico" aria-hidden="true"><svg viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M3 16V9m5 7V4m5 12v-5m4 5H3"/></svg></span><span class="t"></span>';
    b.querySelector(".t").textContent = d.title; b.title = d.blurb;    // title only in the menu; the description shows on hover
    b.onclick = () => { fromNetworks = false; setDashboard(d.id); showTab("dashboards"); };
    panel.appendChild(b);
  }
  const trig = document.querySelector('#topnav [data-group="dashboards"]'), single = dbMine().length <= 1;   // one dashboard for the team: no dropdown
  if (trig) { trig.classList.toggle("nav-single", single); if (single) trig.removeAttribute("aria-haspopup"); else trig.setAttribute("aria-haspopup", "menu"); }
  dbStrip();
}
/* second row: the open dashboard's own pages (Overview, Sales ...) once it reports them, else the dashboard's name */
function dbStrip() {
  const strip = document.getElementById("db-sub"); strip.innerHTML = ""; const vw = dbViews[dbCurrent];
  const sec = dbSections[dbCurrent];
  if (currentTab === "dashboards" && sec && sec.kind !== "profile" && sec.list.length) sec.list.forEach((l, i) => {   // the page's own sections (CS Overview)
    const b = document.createElement("button"); b.type = "button"; b.dataset.dbsec = i; b.textContent = SECTION_LABEL[l] || l; b.className = "px-3 py-1 rounded-md " + (i === sec.current ? "bg-white shadow-sm" : "text-slate-500");
    if (i === sec.current) b.setAttribute("aria-current", "page");
    b.onclick = () => { const f = dbFrames[dbCurrent]; if (f && f.contentWindow) f.contentWindow.postMessage({ type: "section-click", i }, location.origin); };
    strip.appendChild(b);
  });
  else if (vw && vw.tabs.length) for (const t of vw.tabs.filter(t => !(csOn() && CS_TAB_OF[t.v]) && !((dbCurrent === "sales" || dbCurrent === "sales_shadow") && (t.v === "targets" || t.v === "recon")))) {   // promoted CS pages are in the top menu instead; Targets and Reconciliation are in Admin > Dashboards and syncs
    const b = document.createElement("button"); b.type = "button"; b.dataset.dbpage = t.v; b.textContent = t.label; b.className = "px-3 py-1 rounded-md " + (t.v === vw.tab ? "bg-white shadow-sm" : "text-slate-500");
    if (t.v === vw.tab) b.setAttribute("aria-current", "page");
    b.onclick = () => { const f = dbFrames[dbCurrent]; if (f && f.contentWindow) f.contentWindow.postMessage({ type: "merge-params", params: { tab: t.v } }, location.origin); };
    strip.appendChild(b);
  }
  else { const d = dbDef(dbCurrent); if (d) { const b = document.createElement("button"); b.type = "button"; b.textContent = d.title; b.className = "px-3 py-1 rounded-md bg-white shadow-sm"; strip.appendChild(b); } }
  const fr = document.createElement("span"); fr.id = "db-fresh"; fr.className = "ml-auto self-center text-xs text-slate-500"; strip.appendChild(fr);
  dbFresh();
}
const dbSynced = {};   // the Customer Success dashboard also tells the shell when its last sync ran
function dbFresh() { const f = document.getElementById("db-fresh"); if (!f) return; const u = dbUpdated[dbCurrent], sy = dbSynced[dbCurrent]; f.textContent = !u ? "" : (/T\d/.test(u) ? "Data updated " + new Date(u).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "Data to " + u) + (sy ? " \u00b7 synced " + new Date(sy).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : ""); }   // a snapshot date (no time) reads "Data to …"   // a snapshot date (no time) reads "Data to …"
function dbSize() {
  const f = dbFrames[dbCurrent]; if (!f || f.classList.contains("hidden")) return;
  const top = f.getBoundingClientRect().top + window.scrollY;     // full-bleed: the frame fills the window below the menus,
  f.style.height = Math.max(420, window.innerHeight - top) + "px";  // so its scrollbar is the page's right-hand scrollbar
}
function setDashboard(id, fromUrl) {
  const def = dbDef(id); if (def) dbCurrent = def.id;
  if (fromUrl) dbParamsBy[dbCurrent] = dbParams; else dbParams = dbParamsBy[dbCurrent] || {};
  dbStrip();
  document.querySelectorAll("#topnav [data-db]").forEach(b => (currentTab === "dashboards" && b.dataset.db === dbCurrent) ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
  for (const [k, f] of Object.entries(dbFrames)) f.classList.toggle("hidden", k !== dbCurrent);
  dbFresh(); dbShow();
  if (fromUrl && dbFrames[dbCurrent] && dbFrames[dbCurrent].contentWindow) dbFrames[dbCurrent].contentWindow.postMessage({ type: "set-params", params: dbParams }, location.origin);
}
function dbShow() {
  if (currentTab !== "dashboards" && !dbAliasOn(currentTab)) return;
  const host = document.getElementById("db-host"), def = dbDef(dbCurrent);
  for (const [k, fr] of Object.entries(dbFrames)) fr.classList.toggle("hidden", !def || k !== def.id);
  let empty = document.getElementById("db-empty");
  if (!def) { if (!empty) { empty = document.createElement("div"); empty.id = "db-empty"; empty.className = "bg-white rounded-xl border border-slate-200 shadow-sm p-10 text-center"; empty.innerHTML = '<p class="font-semibold">No dashboards here yet</p><p class="mt-1 text-sm text-slate-500">Dashboards for this product and team will appear in this menu once they are set up.</p>'; host.appendChild(empty); } empty.classList.remove("hidden"); return; }
  if (empty) empty.classList.add("hidden");
  let f = dbFrames[dbCurrent];
  if (!f) {
    f = document.createElement("iframe"); f.title = dbDef(dbCurrent).title + " dashboard"; f.className = "block w-full border-0 bg-transparent"; f.setAttribute("loading", "eager");
    f.src = dbDef(dbCurrent).src + (Object.keys(dbParams).length ? "#p=" + encodeURIComponent(JSON.stringify(dbParams)) : "");
    dbFrames[dbCurrent] = f; host.appendChild(f);
  }
  f.classList.remove("hidden"); dbSize();
}
window.addEventListener("resize", dbSize);
window.addEventListener("message", e => {
  if (e.origin !== location.origin || !e.data || e.data.source !== "atlas-dashboard") return;
  if (e.data.type === "params") { dbParamsBy[e.data.dashboard] = e.data.params || {}; if (e.data.dashboard === dbCurrent) { dbParams = dbParamsBy[dbCurrent]; if (currentTab === "dashboards") stateToUrl(false); } }
  if (e.data.type === "ready") { dbUpdated[e.data.dashboard] = e.data.updated; dbSynced[e.data.dashboard] = e.data.synced || ""; dbFresh(); }
  if (e.data.type === "ready" && e.data.dashboard === csId() && csPendingPractice) { const f = dbFrames[csId()], n = csPendingPractice; csPendingPractice = ""; delete dbPending[csId()]; if (f && f.contentWindow) f.contentWindow.postMessage({ type: "open-practice", name: n }, location.origin); }
  if (e.data.type === "ready" && dbPending[e.data.dashboard]) { const pg = dbPending[e.data.dashboard]; delete dbPending[e.data.dashboard]; const f = dbFrames[e.data.dashboard]; if (f && f.contentWindow) f.contentWindow.postMessage({ type: "merge-params", params: { tab: pg } }, location.origin); }
  if (e.data.type === "open-settings" && typeof openSettings === "function") { openSettings(e.data.scope); return; }
  if (e.data.type === "sections" && !e.data.solo) {
    dbSections[e.data.dashboard] = { list: e.data.list || [], current: e.data.current, kind: e.data.kind, badges: e.data.badges, sample: e.data.sample };
    if (e.data.dashboard === dbCurrent && currentTab === "dashboards") dbStrip();
    if (e.data.dashboard === "cs" || e.data.dashboard === "cs_shadow") csStrip();
  }
  if (e.data.type === "view") {
    dbViews[e.data.dashboard] = { tabs: e.data.tabs || [], tab: e.data.tab, page: e.data.page || e.data.tab }; if (e.data.dashboard === dbCurrent) dbStrip();
    // the CS frame moved (e.g. a practice profile's "All practices" link): Atlas's menu follows
    if ((e.data.dashboard === "cs" || e.data.dashboard === "cs_shadow") && e.data.dashboard === dbCurrent && (currentTab === "dashboards" || dbAliasOn(currentTab))) {   // only while the frame is on screen
      const t = CS_TAB_OF[e.data.tab] || "dashboards";
      if (t === "csconversion" && convSub !== "freemium") { convSub = "freemium"; try { localStorage.setItem("atlas.conv", "freemium"); } catch (err) { /* private mode */ } }   // landed on the freemium page from inside the dashboard
      if (t === "csexpansion") { expSub = (e.data.page || e.data.tab) === "ExpansionOffset" ? "offset" : "growth"; expStrip(); }
      if (t !== currentTab) { dbFollowing = true; try { showTab(t); } finally { dbFollowing = false; } }
    }
  }
});
dbRenderMenus();
