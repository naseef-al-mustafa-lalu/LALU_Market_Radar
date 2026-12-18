/* Admin area (gear in the top bar). Admins see every page; team leads see Data and Dashboards and syncs for their own
   teams, read-only. Data is the old Data tab, now scoped by business and team: Lalu Care · Commercial shows the existing
   panels; other scopes show their own sources. Writes go through admin-only database functions (admin_set_access …). */
const ICON = (d) => '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + d + "</svg>";
const ADMIN_ITEMS = [
  { k: "users", g: "General", label: "Users and teams", admin: true, icon: ICON('<circle cx="9" cy="8" r="3.2"/><path d="M3.5 19c.6-3 2.8-4.6 5.5-4.6s4.9 1.6 5.5 4.6"/><path d="M15.5 5.2a3 3 0 0 1 0 5.6M17 14.6c2 .5 3.2 2 3.6 4.4"/>') },
  { k: "businesses", g: "General", label: "Products", admin: true, icon: ICON('<path d="M4 20V6l7-3v17M11 9h9v11M7 8h1M7 12h1M7 16h1M15 13h1M15 16h1"/>') },
  { k: "data", g: "Data", label: "Data", kids: "data", icon: ICON('<ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/>') },
  { k: "audit", g: "Data", label: "Audit", kids: "audit", commercial: true, icon: ICON('<path d="M9 11l2 2 4-4"/><path d="M12 3l7 3v5c0 4.4-3 8.3-7 10-4-1.7-7-5.6-7-10V6l7-3Z"/>') },
  { k: "dashboards", g: "Data", label: "Dashboards and syncs", kids: "dashboards", icon: ICON('<path d="M4 20V10M10 20V4M16 20v-7M21 20H3"/>') },
  { k: "settings", g: "Settings", label: "Settings", kids: "settings", icon: ICON('<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>') },
];
/* the side menu's sub pages: Data (what is held), Audit (what to review and fix), Dashboards and syncs (the sync page, then the Sales dashboard's Targets and Reconciliation) */
const ADMIN_KIDS = {
  data: [{ k: "overview", label: "Overview" }, { k: "sources", label: "Data sources", commercial: true }, { k: "connections", label: "Connections", commercial: true }],
  audit: [{ k: "hsaudit", label: "HubSpot audit" }, { k: "branches", label: "Branch sites", badge: "br-badge" }, { k: "mergers", label: "Closures & mergers", badge: "merge-badge" }],
  dashboards: [{ k: "syncs", label: "Syncs" }, { k: "targets", label: "Targets", commercial: true }, { k: "recon", label: "Reconciliation", commercial: true }],
  settings: () => (SETTINGS[WS.biz + ":" + WS.team] || []).map((t) => ({ k: "set:" + t.k, label: t.label })),   // the open team's settings pages: Pricing, Signals and Contacts for Commercial, the dashboard's own sections for Customer Success
};
const DATA_SUB_OF = { overview: "overview", sources: "sources", connections: "connections", hsaudit: "audit", branches: "branches", mergers: "mergers" };   // side-menu key -> the Data view it shows
let adminSec = "data", adminKid = "syncs", dataScope = null;
const aesc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const scopeKey = (a) => a.business + ":" + a.team;
const adminScopes = () => ACCESS.access.filter((a) => ACCESS.admin || a.role === "lead");
function adminGroup() {   // which parent is open, and which of its sub pages
  if (currentTab === "data") { const k = Object.keys(DATA_SUB_OF).find((x) => DATA_SUB_OF[x] === dataSub) || "overview"; return { g: ADMIN_KIDS.audit.some((d) => d.k === k) ? "audit" : "data", kid: k }; }
  if (adminSec === "dashboards") return { g: "dashboards", kid: adminKid };
  if (currentTab === "settings") return { g: "settings", kid: "set:" + setTab };
  return { g: adminSec, kid: "" };
}
function adminSideRender() {
  const commercial = WS.biz === "care" && WS.team === "commercial";   // Audit, Data sources, Connections, Targets and Reconciliation belong to Lalu Care · Commercial
  const items = ADMIN_ITEMS.filter((i) => (ACCESS.admin || !i.admin) && (!i.commercial || commercial)); let g = "";
  const cur = adminGroup();
  const back = { dashboards: "Dashboards", cspractices: "All practices", csconversion: "Conversion", csexpansion: "Expansion", tasks: "Tasks", practices: "Practices", networks: "Networks", revenue: "TAM Estimate", signals: "Signals", audiences: "Signals", contacts: "Contacts" }[lastPage] || "Dashboards";
  let html = '<button type="button" class="adm-back" data-exit>' + ICON('<path d="M15 6l-6 6 6 6"/>') + "Back to " + aesc(back) + "</button>";
  for (const i of items) {
    if (i.g !== g) { g = i.g; html += '<p class="sh">' + g + "</p>"; }
    const open = !!i.kids && cur.g === i.k;
    html += '<button type="button" data-adm="' + i.k + '"' + (i.kids ? ' aria-expanded="' + (open ? "true" : "false") + '"' : (i.k === cur.g ? ' aria-current="page"' : "")) + ">" + i.icon + aesc(i.label) + (i.kids ? '<svg class="adm-chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l6 6 6-6"/></svg>' : "") + "</button>";
    if (open) {
      html += '<div class="adm-kids">';
      for (const d of typeof ADMIN_KIDS[i.kids] === "function" ? ADMIN_KIDS[i.kids]() : ADMIN_KIDS[i.kids]) {
        if (d.commercial && !commercial) continue;
        const bd = d.badge && document.getElementById(d.badge) ? document.getElementById(d.badge).textContent.trim() : "";
        html += '<button type="button" data-adm="' + d.k + '"' + (d.k === cur.kid ? ' aria-current="page"' : "") + ">" + aesc(d.label) + (bd && bd !== "0" ? '<span class="adm-badge">' + aesc(bd) + "</span>" : "") + "</button>";
      }
      html += "</div>";
    }
  }
  const side = document.getElementById("admin-side"); side.innerHTML = html;
  side.querySelectorAll("[data-adm]").forEach((b) => (b.onclick = () => openAdmin(b.dataset.adm)));
  side.querySelector("[data-exit]").onclick = () => showTab(lastPage);
  document.body.classList.toggle("ro", !ACCESS.admin);
  document.getElementById("ro-note").classList.toggle("hidden", ACCESS.admin);
}
function openAdmin(k) {
  if (!canAdminArea()) return;
  if (k === "pricing") return openSettings("care:commercial", "pricing");
  if (k === "audit") k = "hsaudit";   // the Audit parent opens its first sub page
  if (k.startsWith("set:")) { setTab = k.slice(4); k = "settings"; }   // a Settings sub page
  const DASH_KID = { syncs: 1, targets: 1, recon: 1 };
  if (!ACCESS.admin && !["dashboards", "settings"].concat(Object.keys(DATA_SUB_OF), Object.keys(DASH_KID)).includes(k)) k = "data";
  if (k === "data") k = "overview";
  if (DASH_KID[k]) { adminKid = k; k = "dashboards"; }
  else if (k === "dashboards") adminKid = "syncs";
  adminSec = k;
  if (DATA_SUB_OF[k]) {
    if (k !== "overview") useScope("care:commercial");
    adminSec = "data";
    showTab("data"); setDataSub(DATA_SUB_OF[k]); applyDataScope(); window.scrollTo(0, 0);
  } else if (k === "settings") { showTab("settings"); renderSettings(); }
  else { if (adminKid !== "syncs" && k === "dashboards") useScope("care:commercial"); showTab("admin"); renderAdmin(); }
  adminSideRender();
}

/* ---------- Data pages (Lalu Care · Commercial): Data = overview + HubSpot audit + branch sites; Data sources; Connections ---------- */
function dataPage() { return typeof dataSub !== "undefined" ? dataSub : "overview"; }
function dataLayout() {
  const conn = document.getElementById("d-connections"), host = document.getElementById("dp-connections");
  if (conn && conn.parentElement !== host) host.appendChild(conn);          // Connections is a page of its own
  const want = dataPage();
  for (const k of ["overview", "audit", "branches", "mergers", "sources", "connections", "pricing"]) document.getElementById("dp-" + k).classList.toggle("hidden", k !== want);
}

/* Connections: the one switch for where the scheduled jobs run (GitHub Actions or the self-hosted n8n, ops/n8n) */
async function renderRunner() {
  const box = document.getElementById("d-runner"); if (!box) return;
  let info; try { const r = await db.rpc("job_runner_info"); if (r.error) throw r.error; info = r.data || { runner: "github" }; } catch (e) { box.innerHTML = '<div class="bg-white rounded-xl border border-slate-200 shadow-sm p-4 text-sm text-slate-500">Could not read where the scheduled jobs run: ' + aesc(e.message || e) + "</div>"; return; }
  const opt = (k, title, sub) => '<button type="button" data-runner="' + k + '" class="runner-opt' + (info.runner === k ? " on" : "") + '"' + (info.can_change ? "" : " disabled") + ' aria-pressed="' + (info.runner === k) + '"><b>' + title + "</b><span>" + sub + "</span></button>";
  box.innerHTML = '<div class="bg-white rounded-xl border border-slate-200 shadow-sm p-4"><div class="flex flex-wrap items-start justify-between gap-3"><div><h2 class="font-bold">Where the scheduled jobs run</h2>'
    + '<p class="text-sm text-slate-500">Market radar, HubSpot sync, NeverBounce, Apollo and patient counts. The other side stands down, and the buttons in Atlas start the job here too.</p></div>'
    + (info.updated_by ? '<span class="text-xs text-slate-500">Changed by ' + aesc(info.updated_by) + " · " + new Date(info.updated_at).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) + "</span>" : "") + "</div>"
    + '<div class="runner-opts mt-3">' + opt("github", "GitHub Actions", "The workflows in the repo, as today") + opt("n8n", "n8n", "Your self-hosted n8n (ops/n8n)") + "</div>"
    + (info.can_change ? "" : '<p class="mt-2 text-xs text-slate-500">Only an admin can change this.</p>') + '<p id="runner-msg" class="mt-2 text-sm"></p></div>';
  box.querySelectorAll("[data-runner]").forEach((b) => (b.onclick = async () => {
    const to = b.dataset.runner; if (to === info.runner || !info.can_change) return;
    if (!confirm("Run the scheduled jobs on " + (to === "n8n" ? "n8n" : "GitHub Actions") + " from now on?\n\nThe other side's scheduled runs stand down at their next start.")) return;
    const r = await db.rpc("set_job_runner", { p_runner: to });
    if (r && r.error) { const m = document.getElementById("runner-msg"); m.textContent = "Not changed: " + (r.error.message || r.error); m.className = "mt-2 text-sm text-red-700"; return; }
    await renderRunner(); const m = document.getElementById("runner-msg"); m.textContent = "Scheduled jobs now run on " + (to === "n8n" ? "n8n" : "GitHub Actions") + "."; m.className = "mt-2 text-sm text-emerald-700";
  }));
}

/* ---------- Data: scope by business and team ---------- */
function applyDataScope() {
  const scopes = adminScopes(); if (!scopes.length) return;
  dataScope = WS.biz + ":" + WS.team;                    // Data is for the business and team chosen in the top bar
  if (!scopes.some((a) => scopeKey(a) === dataScope)) dataScope = scopeKey(scopes[0]);
  document.getElementById("scope-btn").disabled = true;
  const cur = scopes.find((a) => scopeKey(a) === dataScope);
  document.getElementById("scope-label").textContent = cur.business_name + " · " + cur.team_name;
  document.getElementById("scope-dot").style.background = TEAM_COLOR[cur.team] || "#30b0c0";
  let html = "", lastB = "";
  for (const a of scopes) { if (a.business !== lastB) { lastB = a.business; html += '<p class="px-2.5 pt-2 pb-1 text-xs text-slate-500">' + aesc(a.business_name) + "</p>"; } html += '<button type="button" class="scope-opt flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-sm hover:bg-slate-50" data-scope="' + scopeKey(a) + '"><span class="team-dot" style="background:' + (TEAM_COLOR[a.team] || "#30b0c0") + '"></span>' + aesc(a.team_name) + (scopeKey(a) === dataScope ? '<span class="ml-auto text-teal-700">✓</span>' : "") + "</button>"; }
  const panel = document.getElementById("scope-panel"); panel.innerHTML = html;
  panel.querySelectorAll("[data-scope]").forEach((b) => (b.onclick = () => { dataScope = b.dataset.scope; panel.classList.add("hidden"); document.getElementById("scope-btn").setAttribute("aria-expanded", "false"); applyDataScope(); }));
  const other = dataScope !== "care:commercial";
  document.getElementById("view-data").classList.toggle("scope-other", other); document.body.classList.toggle("scope-other", other);
  if (currentTab === "data" && !other) dataLayout();
  if (currentTab === "data") { document.getElementById("data-sub").classList.add("hidden"); document.getElementById("page-sub").classList.remove("hidden"); document.getElementById("page-sub-label").textContent = "Data"; }   // Data's sub-pages are in the side menu
  const box = document.getElementById("data-other");
  if (other) renderOtherScope(cur); else { box.classList.add("hidden"); box.innerHTML = ""; }   // back on Commercial: the other team's panel goes
  if (currentTab === "data") adminSideRender();   // the side menu's Data items follow the team
}
document.getElementById("scope-btn").addEventListener("click", () => { const p = document.getElementById("scope-panel"), o = p.classList.contains("hidden"); p.classList.toggle("hidden", !o); document.getElementById("scope-btn").setAttribute("aria-expanded", String(o)); });
document.addEventListener("click", (e) => { if (!e.target.closest("#scope-btn, #scope-panel")) document.getElementById("scope-panel").classList.add("hidden"); });

const SOURCES = {
  "care:cs": [
    ["HubSpot (ops and sales portals)", "Report deals from the ops portal, services and their finance fields from the sales portal: synced straight after each Sales sync", "dash:cs"],
    ["Report deals", "Lalu Hub report deals are excluded", null],
    ["Invoices and credit notes", "Credit notes are offset against revenue", null],
    ["Practice links (ODS)", "Services matched to practices by ODS code", null],
  ],
};
/* Sync log: the automatic dashboard sync's recent runs (what it pulled, how long it took, the checks, the report). */
async function syncRuns() {
  const one = async (d) => { try { const { data } = await db.rpc("dashboard_sync_recent", { p_dashboard: d, p_limit: 40 }); return Array.isArray(data) ? data.map((r) => Object.assign({ dashboard: d }, r)) : []; } catch (e) { return []; } };   // no history yet
  const all = (await Promise.all(["sales", "cs"].map(one))).flat();   // the Customer Success sync runs straight after the Sales one
  return all.sort((a, b) => new Date(b.started_at) - new Date(a.started_at)).slice(0, 60);
}
const SYNC_NAME = { sales: "Sales", cs: "Customer Success" };
const SYNC_STATUS = { ok: ["Published", "bg-green-100 text-green-800"], checks_failed: ["Checks failed, not published", "bg-amber-100 text-amber-800"], failed: ["Failed", "bg-red-100 text-red-800"], running: ["Running", "bg-blue-100 text-blue-800"] };
function syncLogHtml(rows) {
  if (!rows.length) return '<div class="p-8 text-center"><p class="font-semibold">No sync runs yet</p><p class="mt-1 text-sm text-slate-500">Each run of the dashboard sync is listed here once it has started.</p></div>';
  const when = (t) => new Date(t).toLocaleString("en-GB", { timeZone: "Europe/London", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const took = (r) => { if (!r.finished_at) return "–"; const s = Math.max(0, Math.round((new Date(r.finished_at) - new Date(r.started_at)) / 1000)); return Math.floor(s / 60) + "m " + String(s % 60).padStart(2, "0") + "s"; };
  const read = (r) => { const v = Object.entries(r.records || {}).filter(([k, n]) => k !== "api_calls" && typeof n === "number").reduce((a, [, n]) => a + n, 0); return v ? v.toLocaleString("en-GB") : "–"; };
  return '<table class="w-full text-sm"><thead class="bg-slate-50 text-xs text-slate-600"><tr><th class="text-left px-4 py-2">Started (UK)</th><th class="text-left px-4 py-2">Run</th><th class="text-left px-4 py-2">Result</th><th class="text-right px-4 py-2">Time</th><th class="text-right px-4 py-2">Records read</th><th class="text-right px-4 py-2">Checks agree</th><th class="text-left px-4 py-2">Report</th></tr></thead><tbody>'
    + rows.map((r) => { const st = SYNC_STATUS[r.status] || [r.status, "bg-slate-100 text-slate-700"], detail = r.error ? "Error: " + r.error : (r.report || "");
      return '<tr class="border-t border-slate-100 align-top"><td class="px-4 py-2.5 whitespace-nowrap">' + aesc(when(r.started_at)) + '</td><td class="px-4 py-2.5">' + aesc(SYNC_NAME[r.dashboard] || r.dashboard || "Sales") + " · " + (r.mode === "full" ? "Full" : "Changes only") + '</td><td class="px-4 py-2.5"><span class="rounded-full px-2 py-0.5 text-xs font-semibold ' + st[1] + '">' + aesc(st[0]) + '</span></td><td class="px-4 py-2.5 text-right whitespace-nowrap">' + took(r) + '</td><td class="px-4 py-2.5 text-right">' + read(r) + '</td><td class="px-4 py-2.5 text-right whitespace-nowrap">' + (r.checks_total ? r.checks_agree + " of " + r.checks_total : "–") + '</td><td class="px-4 py-2.5">' + (detail ? '<details><summary class="cursor-pointer text-slate-600 underline">Show</summary><pre class="mt-2 max-w-xl whitespace-pre-wrap text-xs text-slate-600">' + aesc(detail) + "</pre></details>" : "–") + "</td></tr>"; }).join("") + "</tbody></table>";
}
/* Sync schedule: the days and hours (UK time) the automatic sync runs; GitHub checks hourly and asks the database whether it is due. */
const SYNC_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
async function syncSchedule() { try { const { data } = await db.rpc("dashboard_sync_schedule"); return data && typeof data === "object" ? data : null; } catch (e) { return null; } }
function syncNext(sc) {   // the next hour (UK time) the schedule will run, looking a week ahead
  if (!sc || !sc.enabled) return "";
  const ukParts = (d) => { const p = Object.fromEntries(new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/London", weekday: "short", hour: "2-digit", hourCycle: "h23" }).formatToParts(d).map((x) => [x.type, x.value])); return { day: SYNC_DAYS.indexOf(p.weekday) + 1, hour: Number(p.hour) }; };
  const t0 = new Date(); t0.setMinutes(15, 0, 0);
  for (let i = 0; i <= 24 * 8; i++) { const t = new Date(t0.getTime() + i * 3600000); if (t <= new Date()) continue; const u = ukParts(t); if ((sc.days || []).includes(u.day) && (sc.hours || []).includes(u.hour)) return t.toLocaleString("en-GB", { timeZone: "Europe/London", weekday: "long", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }); }
  return "";
}
function syncScheduleHtml(sc) {
  if (!sc) return '<p class="p-4 text-sm text-slate-500">The schedule could not be read.</p>';
  const can = !!sc.can_change, dis = can ? "" : " disabled", box = (cls, v, label, on) => '<label class="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-sm"><input type="checkbox" class="' + cls + '" value="' + v + '"' + (on ? " checked" : "") + dis + ">" + label + "</label>";
  const hrs = []; for (let h = 0; h < 24; h++) hrs.push(box("ss-hour", h, String(h).padStart(2, "0") + ":00", (sc.hours || []).includes(h)));
  return '<div class="p-4 space-y-4"><label class="inline-flex items-center gap-2 text-sm font-semibold"><input type="checkbox" id="ss-on"' + (sc.enabled ? " checked" : "") + dis + '> Run the sync automatically</label>'
    + '<div><p class="text-sm font-semibold mb-1.5">Days</p><div class="flex flex-wrap gap-2">' + SYNC_DAYS.map((d, i) => box("ss-day", i + 1, d, (sc.days || []).includes(i + 1))).join("") + "</div></div>"
    + '<div><p class="text-sm font-semibold mb-1.5">Times (UK time, on the hour)</p><div class="flex flex-wrap gap-2">' + hrs.join("") + "</div></div>"
    + '<div class="flex flex-wrap items-center gap-3">' + (can ? '<button id="ss-save" type="button" class="rounded-lg bg-lalu-navy px-3.5 py-2 text-sm font-semibold text-white">Save schedule</button>' : '<span class="text-sm text-slate-500">Only an admin can change the schedule.</span>') + '<span id="ss-msg" class="text-sm text-slate-600">' + (syncNext(sc) ? "Next run: " + aesc(syncNext(sc)) : (sc.enabled ? "" : "Automatic runs are off.")) + "</span></div>"
    + '<p class="text-xs text-slate-500">The sync starts within about 15 minutes after the chosen hour. A run never repeats within the same hour, and “Run workflow” in GitHub still starts one by hand at any time.</p></div>';
}
function syncScheduleWire(sc) {
  const b = document.getElementById("ss-save"); if (!b) return;
  b.onclick = async () => {
    const m = document.getElementById("ss-msg"), on = document.getElementById("ss-on").checked, pick = (c) => [...document.querySelectorAll("." + c + ":checked")].map((x) => Number(x.value));
    const days = pick("ss-day"), hours = pick("ss-hour");
    if (on && (!days.length || !hours.length)) { m.textContent = "Choose at least one day and one time"; m.className = "text-sm text-red-700"; return; }
    m.textContent = "Saving…"; m.className = "text-sm text-slate-600";
    const r = await db.rpc("set_dashboard_sync_schedule", { p_enabled: on, p_days: days, p_hours: hours });
    if (r && r.error) { m.textContent = "Not saved: " + (r.error.message || r.error); m.className = "text-sm text-red-700"; return; }
    const n = await syncSchedule(); m.className = "text-sm text-emerald-700"; m.textContent = "Saved. " + (syncNext(n) ? "Next run: " + syncNext(n) : "Automatic runs are off.");
  };
}
// A warning when the scheduler is not starting jobs: the database clock calls the neverbounce-clock function every 5 minutes; if none of the last hour's calls worked (an expired GitHub token, say) or no call was made at all, say so.
function schedulerWarning(h) {
  if (!h) return "";   // the person may not read it (the function answers only people on the allowed list)
  const now = Date.now(), ago = (t) => (t ? Math.round((now - new Date(t).getTime()) / 60000) : null), call = ago(h.last_call), ok = ago(h.last_ok);
  const hhmm = (t) => new Date(t).toLocaleString("en-GB", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  let why = "";
  if (h.last_call == null) why = "The database clock has made no call to the scheduler in the last 6 hours.";
  else if (call > 20) why = "The database clock last called the scheduler " + (call < 120 ? call + " minutes" : Math.round(call / 60) + " hours") + " ago, so it has stopped.";
  else if (ok == null || ok > 60) {
    const e = String(h.last_error || ""), token = /401|Bad credentials/i.test(e);
    why = (h.last_ok ? "The last call that worked was " + hhmm(h.last_ok) + ". " : "No call has worked in the last 6 hours. ") + (token ? "GitHub is refusing the scheduler's token (401 Bad credentials): it has probably expired. Create a new fine-grained token for this repository with Actions read and write, and set it as the GITHUB_TOKEN secret of the neverbounce-clock function." : "The latest error: " + e.replace(/\s+/g, " ").slice(0, 200));
  }
  return why ? '<div role="alert" class="mb-4 rounded-xl border border-rose-300 bg-rose-50 p-4"><p class="font-bold text-rose-900">Scheduled jobs are not starting</p><p class="mt-1 text-sm text-rose-900">' + aesc(why) + ' The HubSpot sync, pipeline, Apollo, NeverBounce and the other automatic runs depend on it.</p></div>' : "";
}
/* The latest sync of each dashboard that has one (Sales, Customer Success): a badge on the dashboard list, in the same words as the dashboard's sync line. */
async function syncBadges(list) {
  let sc = null; try { const r = await db.rpc("dashboard_sync_schedule"); sc = r.data && typeof r.data === "object" ? r.data : null; } catch (e) { /* no schedule: no overdue test */ }
  for (const d of list.filter((x) => x.id === "cs" || x.id === "sales")) {
    const el = document.getElementById("syncb-" + d.id); if (!el) continue;
    let run = null; try { const r = await db.rpc("dashboard_sync_recent", { p_dashboard: d.id, p_limit: 1 }); run = Array.isArray(r.data) ? r.data[0] || null : null; } catch (e) { /* shown as unknown */ }
    const st = syncState(run, sc, new Date()), tip = (x) => ' title="' + aesc(x || "") + '"';
    el.innerHTML = !run ? '<span class="text-slate-500">No runs yet</span>'
      : st.kind === "failed" || st.kind === "overdue" ? '<span class="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-800 cursor-help"' + tip(st.detail) + ">" + aesc(st.text) + "</span>"
      : st.kind === "running" ? '<span class="rounded-full bg-blue-100 px-2.5 py-0.5 text-xs font-semibold text-blue-800">Running</span>'
      : '<span class="rounded-full bg-green-100 px-2.5 py-0.5 text-xs font-semibold text-green-800">Synced ' + aesc(ssWhen(run.started_at)) + "</span>";
  }
}
async function dashStatus() { try { const { data } = await db.rpc("dashboard_status"); return Array.isArray(data) ? data : []; } catch (e) { return []; } }
/* Customer Success › Data: the dashboard's freshness and its recent sync runs (the Sync log's rows for it), above the Sources. */
async function csDataOverview(cur) {
  const fresh = document.getElementById("other-fresh"), runsEl = document.getElementById("other-runs"); if (!fresh || !runsEl) return;
  const when = (t) => t ? new Date(t).toLocaleString("en-GB", { timeZone: "Europe/London", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "–";
  let runs = [], ds = [], sc = null, status = [];
  try { const r = await db.rpc("dashboard_sync_recent", { p_dashboard: "cs", p_limit: 10 }); runs = Array.isArray(r.data) ? r.data : []; } catch (e) { /* no history yet */ }
  try { const r = await db.from("dashboard_datasets").select("name,payload,updated_at").eq("dashboard", "cs").in("name", ["meta", "tasks"]); ds = r.data || []; } catch (e) { /* shown as unknown */ }
  try { sc = await syncSchedule(); status = await dashStatus(); } catch (e) { /* shown as unknown */ }
  if (!document.getElementById("other-fresh") || scopeKey(cur) !== dataScope) return;   // the team changed while this was loading
  const meta = (ds.find((d) => d.name === "meta") || {}).payload || {}, tasks = (ds.find((d) => d.name === "tasks") || {}).payload || {}, pub = status.find((s) => s.dashboard === "cs"), last = runs[0];
  const lastTxt = !last ? "No runs yet" : (SYNC_STATUS[last.status] || [last.status])[0] + " · " + when(last.started_at);
  const next = sc ? (syncNext(sc) || "Automatic runs are off") : "–";
  fresh.innerHTML = [["Last sync run", lastTxt], ["Dashboard published", pub ? when(pub.updated_at) : "Not published yet"], ["Report data up to", meta.dataTo || "–"], ["Month shown", meta.monthLabel || meta.month || "–"],
    ["Tasks read from HubSpot", tasks.synced ? when(tasks.synced) : "–"], ["Next automatic run", next]].map(([k, v]) => '<div class="flex justify-between gap-3 py-0.5 border-b border-slate-50"><span class="text-slate-500">' + aesc(k) + '</span><span class="font-medium text-right">' + aesc(v) + "</span></div>").join("");
  const chipOf = (s) => { const x = SYNC_STATUS[s] || [s, "bg-slate-100 text-slate-700"]; return '<span class="rounded-full px-2 py-0.5 font-semibold ' + x[1] + '">' + aesc(x[0]) + "</span>"; };
  const notes = (r) => r.error ? "Error: " + String(r.error).split("\n")[0].slice(0, 90) : String(r.report || "").split("\n").filter((l) => /^(Checks|Datasets written)/.test(l)).join(" · ");
  runsEl.innerHTML = runs.length ? '<table class="w-full"><thead class="text-slate-500"><tr><th class="text-left font-medium py-1">Started</th><th class="text-left font-medium">Run</th><th class="text-left font-medium">Status</th><th class="text-left font-medium">Notes</th></tr></thead><tbody>'
    + runs.map((r) => '<tr class="border-t border-slate-100"><td class="py-1 whitespace-nowrap">' + aesc(when(r.started_at)) + '</td><td class="text-slate-600 whitespace-nowrap">' + (r.mode === "full" ? "Full" : "Changes only") + '</td><td class="whitespace-nowrap">' + chipOf(r.status) + '</td><td class="text-slate-500">' + aesc(notes(r)) + "</td></tr>").join("") + "</tbody></table>"
    : '<p class="text-slate-500">No sync runs yet.</p>';
}
async function renderOtherScope(cur) {
  const box = document.getElementById("data-other"), rows = SOURCES[scopeKey(cur)];
  box.classList.remove("hidden");
  if (!rows) { box.innerHTML = '<div class="bg-white rounded-xl border border-slate-200 shadow-sm p-8 text-center"><p class="font-semibold">' + aesc(cur.business_name) + " · " + aesc(cur.team_name) + ' has no data sources in Atlas yet</p><p class="mt-1 text-sm text-slate-500">Sources appear here once a connection or sync is set up for this product.</p></div>'; return; }
  const tile = (h, id) => '<div class="bg-white rounded-xl border border-slate-200 shadow-sm p-4 space-y-3"><h2 class="font-bold">' + h + '</h2><div id="' + id + '" class="' + (id === "other-runs" ? "text-xs overflow-x-auto" : "text-sm") + '">Loading…</div></div>';
  box.innerHTML = (scopeKey(cur) === "care:cs" ? '<div id="other-overview" class="grid grid-cols-1 xl:grid-cols-2 gap-4 mb-4">' + tile("Data freshness", "other-fresh") + tile("Recent runs", "other-runs") + "</div>" : "")   // the same layout as Commercial's Data overview: freshness, recent runs, then Sources
    + '<div class="bg-white rounded-xl border border-slate-200 shadow-sm"><div class="p-4 border-b border-slate-200"><h3 class="font-semibold">Sources</h3><p class="text-sm text-slate-500">What feeds the ' + aesc(cur.team_name) + ' pages and dashboard.</p></div><div id="other-rows" class="divide-y divide-slate-100"></div></div>';
  if (scopeKey(cur) === "care:cs") csDataOverview(cur);
  const key = scopeKey(cur), st = await dashStatus();
  if (dataScope !== key || !document.getElementById("other-rows")) return;   // the team changed while this was loading
  document.getElementById("other-rows").innerHTML = rows.map(([n, w, k]) => {
    const s = k && st.find((x) => x.dashboard === k.split(":")[1]);
    const chip = s ? '<span class="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700">Published ' + new Date(s.updated_at).toLocaleDateString("en-GB", { day: "numeric", month: "short" }) + "</span>"
      : k ? '<span class="rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-semibold text-amber-800">Not published yet</span>' : '<span class="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-600">Rule</span>';
    return '<div class="flex items-center gap-3 px-4 py-3"><div class="min-w-0"><p class="text-sm font-semibold">' + aesc(n) + '</p><p class="text-xs text-slate-500">' + aesc(w) + '</p></div><span class="ml-auto">' + chip + "</span></div>";
  }).join("");
}

/* ---------- other admin pages ---------- */
async function renderAdmin() {
  const body = document.getElementById("admin-body"), card = (h, inner) => '<div class="bg-white rounded-xl border border-slate-200 shadow-sm"><div class="p-4 border-b border-slate-200">' + h + "</div>" + inner + "</div>";
  if (adminSec === "users") {
    body.innerHTML = card('<h2 class="text-lg font-bold">Users and teams</h2>', '<div class="p-6 text-sm text-slate-500">Loading…</div>');
    let data; try { const r = await db.rpc("admin_list_access"); if (r.error) throw r.error; data = r.data; } catch (e) { body.querySelector(".p-6").textContent = "Could not load users: " + (e.message || e); return; }
    const sc = data.scopes || [], edit = !!data.can_edit, dis = edit ? "" : " disabled";
    const ROLE = { super_admin: "Super admin", admin: "Admin", user: "User" };
    const roleSel = (u) => '<select class="usr-sel rounded-lg border border-slate-300 bg-white px-2 py-1 text-sm" data-role="' + aesc(u.email) + '"' + dis + ">" + Object.entries(ROLE).map(([k, l]) => '<option value="' + k + '"' + (u.role === k ? " selected" : "") + ">" + l + "</option>").join("") + "</select>";
    const accSel = (u, s) => { if (u.role !== "user") return '<span class="text-xs text-slate-400">All</span>'; const v = (u.access || {})[s.key] || ""; return '<select class="usr-sel rounded-lg border border-slate-300 bg-white px-2 py-1 text-sm' + (v ? " has" : "") + '" data-u="' + aesc(u.email) + '" data-k="' + s.key + '"' + dis + '><option value=""' + (v ? "" : " selected") + '>No access</option><option value="member"' + (v === "member" ? " selected" : "") + '>Member</option><option value="lead"' + (v === "lead" ? " selected" : "") + ">Team lead</option></select>"; };
    const teamsOf = (u) => {   // a summary of the access columns: one person can be in several teams (e.g. management)
      if (u.role !== "user") return '<span class="text-slate-500">All teams (' + (u.role === "super_admin" ? "super admin" : "admin") + ")</span>";
      const t = sc.filter((s) => (u.access || {})[s.key]).map((s) => aesc(s.business + " · " + s.team) + ((u.access || {})[s.key] === "lead" ? " <b>(lead)</b>" : ""));
      return t.length ? t.join("<br>") : '<span class="text-red-700">No access</span>';
    };
    const status = (u) => u.signed_in ? '<span class="usr-pill ok">Active</span><span class="block text-xs text-slate-500 mt-0.5">Last in ' + new Date(u.signed_in).toLocaleDateString("en-GB", { day: "numeric", month: "short" }) + "</span>" : u.invited_at ? '<span class="usr-pill inv">Invited</span><span class="block text-xs text-slate-500 mt-0.5">' + new Date(u.invited_at).toLocaleDateString("en-GB", { day: "numeric", month: "short" }) + "</span>" : '<span class="usr-pill">Not signed in yet</span>';
    const head = '<tr><th class="text-left px-4 py-2">Person</th><th class="text-left px-3 py-2">Role</th><th class="text-left px-3 py-2">Status</th><th class="text-left px-3 py-2">Teams</th>' + sc.map((s) => '<th class="text-left px-3 py-2">' + aesc(s.business) + '<br><span class="font-normal text-slate-500">' + aesc(s.team) + "</span></th>").join("") + "</tr>";
    const rows = (data.users || []).map((u) => '<tr class="border-t border-slate-100"><td class="px-4 py-2.5"><span class="font-semibold">' + aesc(u.name || u.email.split("@")[0]) + '</span><span class="block text-xs text-slate-500">' + aesc(u.email) + '</span></td><td class="px-3 py-2.5">' + roleSel(u) + '</td><td class="px-3 py-2.5">' + status(u) + '</td><td class="px-3 py-2.5 text-xs leading-5">' + teamsOf(u) + "</td>" + sc.map((s) => '<td class="px-3 py-2.5">' + accSel(u, s) + "</td>").join("") + "</tr>").join("");
    const intro = '<div class="flex flex-wrap items-start gap-3"><div class="min-w-0 flex-1"><h2 class="text-lg font-bold">Users and teams</h2><p class="text-sm text-slate-500">' + (edit ? "Set each person’s role and what they can open. Super admins and admins see every product and team; users see only what is ticked here." : "Only a super admin can change roles and permissions or invite people.") + "</p></div>" + (edit ? '<button id="usr-invite-btn" type="button" class="rounded-lg bg-lalu-navy px-3.5 py-2 text-sm font-semibold text-white">Invite person</button>' : "") + "</div>";
    const invite = edit ? '<div id="usr-invite" class="hidden border-b border-slate-200 bg-slate-50 p-4"><h3 class="font-semibold mb-3">Invite a person</h3><div class="flex flex-wrap gap-3 items-end"><label class="text-sm">Email<br><input id="inv-email" type="email" required placeholder="name@lalu.co.uk" class="mt-1 w-64 rounded-lg border border-slate-300 px-3 py-1.5"></label><label class="text-sm">Name<br><input id="inv-name" type="text" placeholder="First and last name" class="mt-1 w-56 rounded-lg border border-slate-300 px-3 py-1.5"></label><label class="text-sm">Role<br><select id="inv-role" class="mt-1 rounded-lg border border-slate-300 bg-white px-2 py-1.5">' + Object.entries(ROLE).reverse().map(([k, l]) => '<option value="' + k + '">' + l + "</option>").join("") + '</select></label></div><div id="inv-access" class="mt-3"><p class="text-sm font-semibold mb-1.5">Access</p><div class="flex flex-wrap gap-3">' + sc.map((s) => '<label class="text-sm rounded-lg border border-slate-200 bg-white px-3 py-2">' + aesc(s.business + " · " + s.team) + '<br><select class="inv-acc mt-1 rounded-lg border border-slate-300 bg-white px-2 py-1 text-sm" data-k="' + s.key + '"><option value="">No access</option><option value="member">Member</option><option value="lead">Team lead</option></select></label>').join("") + '</div></div><p id="inv-admin-note" class="hidden mt-3 text-sm text-slate-500">Admins and super admins can open every product and team.</p><div class="mt-4 flex items-center gap-3"><button id="inv-send" type="button" class="rounded-lg bg-lalu-navy px-3.5 py-2 text-sm font-semibold text-white">Send invite</button><button id="inv-cancel" type="button" class="text-sm font-semibold text-slate-600 underline">Cancel</button><span id="inv-msg" class="text-sm"></span></div></div>' : "";
    body.innerHTML = '<div class="bg-white rounded-xl border border-slate-200 shadow-sm"><div class="p-4 border-b border-slate-200">' + intro + "</div>" + invite + '<div class="overflow-x-auto"><table class="w-full text-sm"><thead class="bg-slate-50 text-xs text-slate-600">' + head + "</thead><tbody>" + rows + '</tbody></table></div><p id="adm-msg" class="px-4 py-3 text-sm text-slate-500"></p></div>';
    const msg = (t, bad) => { const m = document.getElementById("adm-msg"); m.textContent = t; m.className = "px-4 py-3 text-sm " + (bad ? "text-red-700" : "text-emerald-700"); };
    body.querySelectorAll("select[data-u]").forEach((s) => (s.onchange = async () => { const [b, t] = s.dataset.k.split(":"); const r = await db.rpc("admin_set_access", { p_email: s.dataset.u, p_business: b, p_team: t, p_role: s.value || null }); if (r && r.error) { msg("Not saved: " + (r.error.message || r.error), true); return; } await renderAdmin(); msg("Saved"); }));   // redraw so the Teams column follows
    body.querySelectorAll("select[data-role]").forEach((s) => (s.onchange = async () => { const r = await db.rpc("admin_set_role", { p_email: s.dataset.role, p_role: s.value }); if (r && r.error) { await renderAdmin(); document.getElementById("adm-msg").textContent = "Not saved: " + (r.error.message || r.error); document.getElementById("adm-msg").className = "px-4 py-3 text-sm text-red-700"; return; } await renderAdmin(); document.getElementById("adm-msg").textContent = "Role saved"; document.getElementById("adm-msg").className = "px-4 py-3 text-sm text-emerald-700"; }));
    if (edit) {
      const box = document.getElementById("usr-invite"), roleSel2 = document.getElementById("inv-role");
      document.getElementById("usr-invite-btn").onclick = () => { box.classList.toggle("hidden"); if (!box.classList.contains("hidden")) document.getElementById("inv-email").focus(); };
      document.getElementById("inv-cancel").onclick = () => box.classList.add("hidden");
      roleSel2.onchange = () => { const all = roleSel2.value !== "user"; document.getElementById("inv-access").classList.toggle("hidden", all); document.getElementById("inv-admin-note").classList.toggle("hidden", !all); };
      document.getElementById("inv-send").onclick = async () => {
        const im = document.getElementById("inv-msg"), em = document.getElementById("inv-email").value.trim().toLowerCase(), nm = document.getElementById("inv-name").value.trim(), rl = roleSel2.value;
        if (!/^[^@\s]+@[^@\s]+\.[a-z]{2,}$/.test(em)) { im.textContent = "Enter an email address"; im.className = "text-sm text-red-700"; return; }
        const acc = {}; if (rl === "user") body.querySelectorAll(".inv-acc").forEach((x) => { if (x.value) acc[x.dataset.k] = x.value; });
        if (rl === "user" && !Object.keys(acc).length) { im.textContent = "Choose at least one product and team"; im.className = "text-sm text-red-700"; return; }
        im.textContent = "Sending…"; im.className = "text-sm text-slate-500";
        const r = await db.rpc("admin_invite", { p_email: em, p_name: nm, p_role: rl, p_access: acc });
        if (r && r.error) { im.textContent = "Not saved: " + (r.error.message || r.error); im.className = "text-sm text-red-700"; return; }
        const f = await db.functions.invoke("invite-user", { body: { email: em, redirect: location.origin + location.pathname } });
        const fe = f && (f.error || (f.data && f.data.error));
        await renderAdmin();
        msg(fe ? "Saved " + em + ", but the invite email failed: " + (fe.message || fe) + ". They can still sign in with a password reset." : (f.data && f.data.existing ? em + " already has an account: they can sign in now with the access you set." : "Invite sent to " + em + "."), !!fe);
      };
    }
  } else if (adminSec === "businesses") {
    const bs = [...new Map(ACCESS.access.map((a) => [a.business, a.business_name])).entries()];
    body.innerHTML = card('<h2 class="text-lg font-bold">Products</h2><p class="text-sm text-slate-500">Each product has its own teams, data and dashboards. The logo in the top bar switches between them.</p>', '<div class="divide-y divide-slate-100">' + bs.map(([b, n]) => '<div class="flex items-center gap-4 px-4 py-4"><span class="biz-opt" style="color:#232a42">' + logoSvg(b, "#232a42") + '</span><span class="text-sm text-slate-500">' + aesc(ACCESS.access.filter((a) => a.business === b).map((a) => a.team_name).join(" · ")) + "</span></div>").join("") + "</div>");
  } else if (adminSec === "dashboards" && adminKid !== "syncs") {   // the Sales dashboard's Targets and Reconciliation, as sub pages of Dashboards and syncs
    body.innerHTML = '<div class="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden"><iframe title="' + aesc(adminKid === "recon" ? "Reconciliation" : "Targets") + '" src="dashboards/sales/index.html#p=' + encodeURIComponent(JSON.stringify({ tab: adminKid })) + '" style="display:block;width:100%;height:calc(100vh - 190px);min-height:640px;border:0"></iframe></div>';
  } else if (adminSec === "dashboards") {
    const st = await dashStatus(), health = await db.rpc("scheduler_health").then((r) => r.data, () => null), mine = DASHBOARDS.filter((d) => (ACCESS.admin || ACCESS.access.some((a) => a.role === "lead" && a.business === d.biz && a.team === d.team)));
    body.innerHTML = schedulerWarning(health) + card('<h2 class="text-lg font-bold">Dashboards and syncs</h2><p class="text-sm text-slate-500">When each dashboard’s data was last published to Atlas.</p>', '<table class="w-full text-sm"><thead class="bg-slate-50 text-xs text-slate-600"><tr><th class="text-left px-4 py-2">Dashboard</th><th class="text-left px-4 py-2">Product · team</th><th class="text-right px-4 py-2">Datasets</th><th class="text-left px-4 py-2">Last published</th><th class="text-left px-4 py-2">Latest sync</th></tr></thead><tbody>' + mine.map((d) => { const s = st.find((x) => x.dashboard === d.id), a = ACCESS.access.find((x) => x.business === d.biz && x.team === d.team) || {}; return '<tr class="border-t border-slate-100"><td class="px-4 py-2.5 font-semibold">' + aesc(d.title) + '</td><td class="px-4 py-2.5">' + aesc((a.business_name || d.biz) + " · " + (a.team_name || d.team)) + '</td><td class="px-4 py-2.5 text-right">' + (s ? s.datasets : "–") + '</td><td class="px-4 py-2.5">' + (s ? new Date(s.updated_at).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "Not published yet") + '</td><td class="px-4 py-2.5" id="syncb-' + aesc(d.id) + '">' + (d.id === "cs" || d.id === "sales" ? "…" : "–") + "</td></tr>"; }).join("") + "</tbody></table>")
      + '<div class="mt-6">' + card('<h2 class="text-lg font-bold">Sync schedule</h2><p class="text-sm text-slate-500">When the automatic dashboard sync runs.</p>', '<div id="sync-schedule"><p class="p-4 text-sm text-slate-500">Loading…</p></div>') + "</div>"
      + '<div class="mt-6">' + card('<h2 class="text-lg font-bold">Sync log</h2><p class="text-sm text-slate-500">The automatic dashboard sync: what each run pulled from HubSpot, how long it took, how many of the checks against HubSpot’s own totals agreed, and its report. A run is published only when every check agrees.</p>', '<div id="sync-log" class="overflow-x-auto"><p class="p-4 text-sm text-slate-500">Loading…</p></div>') + "</div>";
    syncBadges(mine);
    syncSchedule().then((sc) => { const el = document.getElementById("sync-schedule"); if (el) { el.innerHTML = syncScheduleHtml(sc); syncScheduleWire(sc); } });
    syncRuns().then((rows) => { const el = document.getElementById("sync-log"); if (el) el.innerHTML = syncLogHtml(rows); });
  }
}

/* ---------- Settings: same structure as Data (scope by business and team, then tabs) ----------
   Commercial tabs are the existing panels (Pricing from Data, Signals and Contacts settings), moved in while open and put back
   when you leave, so their code is unchanged. Customer Success is the MI dashboard's Settings page, shown on its own. */
const CS_SETTINGS_SRC = "dashboards/cs/index.html#p=" + encodeURIComponent(JSON.stringify({ tab: "Settings", solo: 1 }));
const SETTINGS = {
  "care:commercial": [
    { k: "pricing", label: "Pricing and rate card", borrow: "dp-pricing", open: () => setDataSub("pricing"), close: () => { if (typeof dataSub !== "undefined" && dataSub === "pricing") setDataSub("overview"); } },
    { k: "signals", label: "Signals", borrow: "sig-settings", open: () => setSigSub("settings"), close: () => setSigSub("feed") },
    { k: "contact-audit", label: "Contact audit", borrow: "dp-contact-audit", open: () => renderContactAudit(), close: () => {} },
    { k: "contacts", label: "Contacts", borrow: "ct-body", open: () => { ctSub = "settings"; loadContacts(); }, close: () => { ctSub = "contacts"; if (currentTab === "contacts") loadContacts(); } },
  ],
  "care:cs": [{ k: "cs", label: "Customer Success settings", frame: true }],   // replaced by the page's own sections once it reports them
};
let csSections = null;
let setScope = null, setTab = null, setBorrowed = null, csSetFrame = null;
function settingsGiveBack() {
  const b = setBorrowed; if (!b) return; setBorrowed = null;
  const el = document.getElementById(b.borrow); if (el && el.__home) el.__home.parentNode.insertBefore(el, el.__home);
  try { b.close && b.close(); } catch (e) { console.error(e); }
}
function useScope(scope) { if (!scope) return; const [b, t] = scope.split(":"); if ((b !== WS.biz || t !== WS.team) && myRole(b, t)) { WS = { biz: b, team: t }; try { localStorage.setItem("atlas.ws", JSON.stringify(WS)); } catch (e) { /* private mode */ } renderWs(); } }
function openSettings(scope, tab) { if (!canAdminArea()) return; useScope(scope); if (scope) setScope = scope; if (tab) setTab = tab; adminSec = "settings"; showTab("settings"); renderSettings(); adminSideRender(); }
function renderSettings() {
  const scopes = adminScopes(); if (!scopes.length) return;
  setScope = WS.biz + ":" + WS.team;                     // Settings are for the business and team chosen in the top bar
  if (!scopes.some((a) => scopeKey(a) === setScope)) setScope = scopeKey(scopes[0]);
  document.getElementById("set-scope-btn").disabled = true;
  const cur = scopes.find((a) => scopeKey(a) === setScope), tabs = SETTINGS[setScope] || [];
  document.getElementById("set-scope-label").textContent = cur.business_name + " · " + cur.team_name;
  document.getElementById("set-scope-dot").style.background = TEAM_COLOR[cur.team] || "#30b0c0";
  document.querySelector(".ro-note-s").classList.toggle("hidden", ACCESS.admin);
  let html = "", lastB = "";
  for (const a of scopes) { if (a.business !== lastB) { lastB = a.business; html += '<p class="px-2.5 pt-2 pb-1 text-xs text-slate-500">' + aesc(a.business_name) + "</p>"; } html += '<button type="button" class="scope-opt flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-sm hover:bg-slate-50" data-scope="' + scopeKey(a) + '"><span class="team-dot" style="background:' + (TEAM_COLOR[a.team] || "#30b0c0") + '"></span>' + aesc(a.team_name) + (scopeKey(a) === setScope ? '<span class="ml-auto text-teal-700">✓</span>' : "") + "</button>"; }
  const panel = document.getElementById("set-scope-panel"); panel.innerHTML = html;
  panel.querySelectorAll("[data-scope]").forEach((b) => (b.onclick = () => { setScope = b.dataset.scope; setTab = null; panel.classList.add("hidden"); renderSettings(); adminSideRender(); }));
  if (!tabs.some((t) => t.k === setTab)) setTab = tabs.length ? tabs[0].k : null;
  settingsGiveBack();
  const host = document.getElementById("set-host"); host.querySelectorAll(":scope > .set-empty").forEach((e) => e.remove());
  if (csSetFrame) csSetFrame.classList.add("hidden");
  const t = tabs.find((x) => x.k === setTab);
  if (!t) { host.insertAdjacentHTML("beforeend", '<div class="set-empty bg-white rounded-xl border border-slate-200 shadow-sm p-8 text-center"><p class="font-semibold">' + aesc(cur.business_name) + " · " + aesc(cur.team_name) + ' has no settings in Atlas yet</p><p class="mt-1 text-sm text-slate-500">Settings appear here once this product and team have pages or dashboards in Atlas.</p></div>'); return; }
  const sv = document.getElementById("set-save"); sv.classList.toggle("hidden", !(t.frame && ACCESS.admin)); document.getElementById("set-save-msg").textContent = "";   // Save sits in the page header, the same on every tab
  if (t.frame) {
    if (csSetFrame && t.k !== "cs" && csSetFrame.contentWindow) csSetFrame.contentWindow.postMessage({ type: "section", id: t.k }, location.origin);
    if (!csSetFrame) { csSetFrame = document.createElement("iframe"); csSetFrame.title = "Customer Success settings"; csSetFrame.className = "block w-full border-0 bg-transparent"; csSetFrame.style.height = "900px"; csSetFrame.src = CS_SETTINGS_SRC; host.appendChild(csSetFrame); }
    csSetFrame.classList.remove("hidden"); csSetFrame.style.pointerEvents = ACCESS.admin ? "" : "none";
    return;
  }
  const el = document.getElementById(t.borrow); if (!el) return;
  if (!el.__home) { el.__home = document.createComment("settings panel home: " + t.borrow); el.parentNode.insertBefore(el.__home, el); }
  try { t.open && t.open(); } catch (e) { console.error(e); }
  host.appendChild(el); el.classList.remove("hidden"); setBorrowed = t;
}
document.getElementById("set-scope-btn").addEventListener("click", () => { const p = document.getElementById("set-scope-panel"), o = p.classList.contains("hidden"); p.classList.toggle("hidden", !o); document.getElementById("set-scope-btn").setAttribute("aria-expanded", String(o)); });
document.addEventListener("click", (e) => { if (!e.target.closest("#set-scope-btn, #set-scope-panel")) document.getElementById("set-scope-panel").classList.add("hidden"); });
window.addEventListener("message", (e) => {
  if (e.origin !== location.origin || !e.data || !csSetFrame || !e.data.solo) return;
  if (e.data.type === "height") csSetFrame.style.height = Math.max(400, e.data.h + 8) + "px";
  if (e.data.type === "sections") { csSections = e.data.list || []; SETTINGS["care:cs"] = csSections.map((s) => ({ k: s.id, label: s.label, frame: true })); if (setTab === "cs" || !setTab) setTab = e.data.current; if (currentTab === "settings" && setScope === "care:cs") { renderSettings(); adminSideRender(); } }
});
document.getElementById("set-save").addEventListener("click", () => { if (csSetFrame && csSetFrame.contentWindow) { settingsSaving(true); csSetFrame.contentWindow.postMessage({ type: "cs-save" }, location.origin); } });
function settingsSaving(on) {   // Save is disabled while it saves, then the outcome shows beside it
  const b = document.getElementById("set-save"), m = document.getElementById("set-save-msg");
  b.disabled = on; if (on) { m.textContent = "Saving…"; m.className = "text-sm text-slate-500"; }
}
window.addEventListener("message", (e) => {
  if (e.origin !== location.origin || !e.data || e.data.type !== "save-state" || e.data.dashboard !== "cs") return;
  settingsSaving(false); const m = document.getElementById("set-save-msg"); m.textContent = e.data.text || ""; m.className = "text-sm " + (e.data.ok ? "text-emerald-700" : "text-red-700");
});
// "Signal settings →" on the Signals feed now opens the same place
window.addEventListener("DOMContentLoaded", () => { document.getElementById("sig-settings-link").onclick = () => openSettings("care:commercial", "signals"); });   // after signals.js has set its own
