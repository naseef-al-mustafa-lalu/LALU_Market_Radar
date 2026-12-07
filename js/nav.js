/* Top navigation: business selector (brand block), team switcher (breadcrumb), grouped menus, Admin gear, account menu, mobile menu.
   What a person sees comes from my_access() (Supabase): the businesses and teams they belong to, as member, lead or admin.
   showTab() (data-load.js) calls navActive(); the tab buttons keep their ids (tab-practices ...), so the rest of the app is unchanged. */
const NAV_GROUPS = { market: ["practices", "networks", "revenue"], dashboards: ["dashboards"] };
const TEAM_TABS = { commercial: ["dashboards", "practices", "networks", "revenue", "signals", "audiences", "contacts"], cs: ["dashboards", "cspractices", "csconversion", "csexpansion", "tasks"] };
const BIZ_ONLY = { cspractices: "care", csconversion: "care", csexpansion: "care" };   // pages that belong to one business (Lalu Care's CS dashboard)
const TEAM_COLOR = { commercial: "#30b0c0", cs: "#7F77DD" };
const LOGO_MARK = '<g transform="translate(-125,462) scale(0.388) translate(-364.4,-40.3)"><path d="M409.9,317.1V119.8h-45.5v210.8c0,17.4,14.1,31.4,31.4,31.4h173.2v-44.8h-159.1Z"/><path d="M595.9,85.2v197.3h45.5V71.7c0-17.4-14.1-31.4-31.4-31.4h-173.2v44.8h159.1Z"/></g>';
const LOGO_LALU = '<path d="M250.9,554.9h-77.8l-15.4,28.9h-22.5l65.7-119.5h22.9l65.5,119.5h-22.7l-15.6-28.9h0ZM241.7,537.5l-29.6-55.3-29.6,55.3h59.3,0Z"/><path d="M38.1,565.6v-101.4h-20.6v103.8c0,8.7,7,15.7,15.7,15.7h94.3v-18.1H38.1Z"/><path d="M329.8,565.6v-101.4h-20.6v103.8c0,8.7,7,15.7,15.7,15.7h94.3v-18.1h-89.4Z"/><path d="M563.3,464.2v63.2c0,35.3-23,59.9-66,59.9s-65.8-24.6-65.8-59.9v-63.2h20.8v61.8c0,26.8,16.1,43,45.1,43s45.2-16.2,45.2-43v-61.8h20.8,0Z"/>';
const BIZ = {
  care: { name: "Lalu Care", vb: "-130 455 1125 140", word: '<path d="M690.9,515.4l11.6,5.7c-6.9,10.6-20.2,18.2-38.6,18.2-27.3,0-44.4-14.7-44.4-38.6s17.2-38.6,45-38.6,31.2,7.7,38,18.1l-11.7,5.8c-5.4-9-14.7-12.9-26.5-12.9-19.3,0-32.1,9.4-32.1,27.6s12.8,27.6,32.1,27.6,21.2-3.9,26.8-12.9Z"/><path d="M778.2,519.5h-46.7l-9.3,17.6h-13.5l39.5-72.9h13.7l39.3,72.9h-13.6l-9.4-17.6ZM772.6,508.9l-17.8-33.7-17.8,33.7h35.6Z"/><path d="M882,537.1l-22.6-26.4h-30.7v26.4h-12.5v-72.9h49.5c17,0,29.5,8.1,29.5,23.2s-8.7,20.3-21.4,22.6l23.6,27.1h-15.4ZM865,500c10.4,0,17.5-3.3,17.5-12.4s-7.1-12.4-17.5-12.4h-36.3v24.8h36.3Z"/><path d="M988.5,526.2v10.9h-72.6v-72.9h71.5v10.9h-59.1v19.5h49.8v10.9h-49.8v20.6h60.2Z"/>' },
  hub: { name: "Lalu Hub", vb: "-130 455 1035 140", word: '<path d="M612.4,464h12v30.2h55.1V464h12v71.9h-12v-30.7h-55.1v30.7h-12Z"/><path d="M714.9,464h12v40c0,14 8,21.8 27.3,21.8s27.3-7.8 27.3-21.8v-40h12v40.5c0,21-14,33.7-39.3,33.7s-39.3-12.7-39.3-33.7Z"/><path fill-rule="evenodd" d="M816.9,464H869c10,0 16.4,5.6 16.4,14.6c0,8.2-5,13.6-12.4,15.6c12,1.4 23.9,7.6 23.9,17.4c0,14.3-10.3,24.3-24.9,24.3H816.9ZM828.9,475.4H867.6c6.2,0 9.6,3.4 9.6,9.4s-3.4,9.4-9.6,9.4H828.9ZM828.9,505.6H875c7,0 10.6,3.6 10.6,9.45s-3.6,9.45-10.6,9.45H828.9Z"/>' },
};
const logoSvg = (b, fill) => '<svg viewBox="' + BIZ[b].vb + '" role="img" aria-label="' + BIZ[b].name + '" fill="' + fill + '">' + LOGO_MARK + LOGO_LALU + BIZ[b].word + "</svg>";

/* ---------- access and workspace ---------- */
let ACCESS = { email: "", admin: false, access: [] }, WS = { biz: "care", team: "commercial" };
const accBiz = () => [...new Set(ACCESS.access.map(a => a.business))];
const accTeams = (b) => ACCESS.access.filter(a => a.business === b);
const myRole = (b, t) => { const a = ACCESS.access.find(x => x.business === b && x.team === t); return a ? a.role : null; };
const canAdminArea = () => ACCESS.admin || ACCESS.access.some(a => a.role === "lead");
const tabAllowed = (t) => (t === "data" || t === "admin" || t === "settings") ? canAdminArea() : (TEAM_TABS[WS.team] || []).includes(t) && (!BIZ_ONLY[t] || BIZ_ONLY[t] === WS.biz);
async function loadAccess() {
  try { const { data, error } = await db.rpc("my_access"); if (!error && data && Array.isArray(data.access) && data.access.length) ACCESS = data; } catch (e) { /* before the migration: everyone is Lalu Care · Commercial */ }
  if (!ACCESS.access.length) ACCESS = { email: "", admin: false, access: [{ business: "care", business_name: "Lalu Care", team: "commercial", team_name: "Commercial", role: "member" }] };
  const u = new URLSearchParams(location.search); let saved = {}; try { saved = JSON.parse(localStorage.getItem("atlas.ws") || "{}"); } catch (e) { saved = {}; }
  const want = { biz: u.get("b") || saved.biz, team: u.get("t") || saved.team };
  WS = myRole(want.biz, want.team) ? want : { biz: ACCESS.access[0].business, team: ACCESS.access[0].team };
  renderWs();
}
function setWs(biz, team) {
  if (!myRole(biz, team)) { const t = accTeams(biz)[0]; if (!t) return; team = t.team; }
  WS = { biz, team }; try { localStorage.setItem("atlas.ws", JSON.stringify(WS)); } catch (e) { /* private mode */ }
  renderWs(); showTab("dashboards");   // a new product or team always opens on its Dashboards
}
function renderWs() {
  document.getElementById("biz-logo").innerHTML = logoSvg(WS.biz, "#ffffff");
  if (!ACCESS.access.length) return;   // access not loaded yet (before sign-in): just the logo
  const bizList = accBiz(), teams = accTeams(WS.biz), tm = teams.find(t => t.team === WS.team) || teams[0];
  document.getElementById("biz-btn").disabled = bizList.length < 2;
  document.getElementById("biz-panel").innerHTML = '<p class="px-3 pt-2 pb-1 text-xs text-slate-500">Product</p>' + bizList.map(b => '<button type="button" class="nav-item biz-opt" role="menuitem" data-biz="' + b + '">' + logoSvg(b, "#232a42") + (b === WS.biz ? '<span class="ck">✓</span>' : "") + "</button>").join("");
  document.getElementById("team-dot").style.background = TEAM_COLOR[tm.team] || "#30b0c0";
  document.getElementById("team-label").textContent = tm.team_name;
  document.getElementById("team-btn").disabled = teams.length < 2;
  document.getElementById("team-panel").innerHTML = '<p class="px-3 pt-2 pb-1 text-xs text-slate-500">Team</p>' + teams.map(t => '<button type="button" class="nav-item" role="menuitem" data-team="' + t.team + '"><span class="team-dot" style="background:' + (TEAM_COLOR[t.team] || "#30b0c0") + ';align-self:center"></span><span><span class="t">' + t.team_name + '</span><span class="d">' + (t.role === "admin" ? "Admin" : t.role === "lead" ? "Team lead" : "Member") + "</span></span>" + (t.team === WS.team ? '<span class="ck">✓</span>' : "") + "</button>").join("");
  document.querySelectorAll("#biz-panel [data-biz]").forEach(b => b.onclick = () => { navClose(); setWs(b.dataset.biz, WS.team); });
  document.querySelectorAll("#team-panel [data-team]").forEach(b => b.onclick = () => { navClose(); setWs(WS.biz, b.dataset.team); });
  document.querySelectorAll("#topnav [data-team-only]").forEach(e => e.classList.toggle("hidden", e.dataset.teamOnly !== WS.team || (!!e.dataset.bizOnly && e.dataset.bizOnly !== WS.biz)));
  document.getElementById("admin-btn").classList.toggle("hidden", !canAdminArea());
  document.title = BIZ[WS.biz].name + " Atlas";
  if (typeof dbRenderMenus === "function") dbRenderMenus();
}

/* ---------- menus ---------- */
const navTop = () => document.getElementById("topnav");
function navClose(except) {
  document.querySelectorAll("#topnav [aria-expanded=true][aria-controls]").forEach(b => { if (b === except || b.id === "nav-burger") return; b.setAttribute("aria-expanded", "false"); document.getElementById(b.getAttribute("aria-controls")).classList.add("hidden"); });
}
function navActive(which) {
  for (const t of TABS) { const b = document.getElementById("tab-" + t); if (!b || !b.classList.contains("nav-item") && !b.classList.contains("nav-link")) continue; const on = t === which || (t === "signals" && which === "audiences"); on ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"); }
  document.querySelectorAll("#topnav .nav-trigger").forEach(b => b.classList.toggle("is-active", (NAV_GROUPS[b.dataset.group] || []).includes(which)));
  document.querySelectorAll("#topnav [data-db]").forEach(b => (which === "dashboards" && b.dataset.db === dbCurrent) ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
  const adm = which === "data" || which === "admin" || which === "settings"; document.getElementById("admin-btn")[adm ? "setAttribute" : "removeAttribute"]("aria-current", "page");
  document.body.classList.toggle("in-admin", adm); document.body.classList.toggle("in-dash", which === "dashboards" || (typeof dbAliasOn === "function" && dbAliasOn(which))); document.body.classList.toggle("in-tasks", which === "tasks"); document.getElementById("admin-side").classList.toggle("hidden", !adm);
  if (adm && typeof adminSideRender === "function") adminSideRender();
  navClose(); navTop().classList.remove("nav-open"); document.getElementById("nav-burger").setAttribute("aria-expanded", "false");
}
function navUser(session) {
  const em = session && session.user && session.user.email; if (!em) return;
  document.getElementById("user-email").textContent = em;
  const parts = em.split("@")[0].split(/[._-]+/).filter(Boolean); document.getElementById("user-btn").textContent = ((parts[0] || "?")[0] + ((parts[1] || "")[0] || "")).toUpperCase();
}
(function scrollbarWidth() {   // the browser's scrollbar width (0 for overlay scrollbars), used to keep the bars still on full-bleed pages
  const d = document.createElement("div"); d.style.cssText = "position:absolute;top:-999px;width:100px;height:100px;overflow:scroll"; document.body.appendChild(d);
  document.documentElement.style.setProperty("--sbw", (d.offsetWidth - d.clientWidth) + "px"); d.remove();
})();
(function navInit() {
  document.addEventListener("click", e => {
    const t = e.target.closest("#topnav .nav-trigger, #user-btn, #biz-btn, #team-btn");
    if (!t) { if (!e.target.closest(".nav-panel")) navClose(); return; }
    if (t.disabled) return;
    if (t.classList.contains("nav-single")) { navClose(); const d = typeof dbMine === "function" ? dbMine()[0] : null; if (d) setDashboard(d.id); showTab("dashboards"); return; }   // a single dashboard opens straight away
    const open = t.getAttribute("aria-expanded") !== "true"; navClose(open ? t : null);
    t.setAttribute("aria-expanded", String(open)); document.getElementById(t.getAttribute("aria-controls")).classList.toggle("hidden", !open);
  });
  document.addEventListener("keydown", e => {
    const trig = document.querySelector("#topnav [aria-expanded=true][aria-controls]:not(#nav-burger)");
    if (e.key === "Escape" && trig) { navClose(); trig.focus(); return; }
    const t = e.target.closest && e.target.closest("#topnav .nav-trigger, #biz-btn, #team-btn, #topnav .nav-panel .nav-item");
    if (!t || !["ArrowDown", "ArrowUp"].includes(e.key)) return; e.preventDefault();
    if (!t.classList.contains("nav-item")) { if (t.getAttribute("aria-expanded") !== "true") t.click(); const f = document.querySelector("#" + t.getAttribute("aria-controls") + " .nav-item"); if (f) f.focus(); return; }
    const items = [...t.closest(".nav-panel").querySelectorAll(".nav-item")], i = items.indexOf(t); items[(i + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length].focus();
  });
  document.getElementById("nav-burger").addEventListener("click", () => { const o = !navTop().classList.contains("nav-open"); navTop().classList.toggle("nav-open", o); document.getElementById("nav-burger").setAttribute("aria-expanded", String(o)); });
  document.getElementById("admin-btn").addEventListener("click", () => {   // the gear opens Admin, and closes it again
    if (["data", "admin", "settings"].includes(currentTab)) { showTab(lastPage); return; }
    if (typeof openAdmin === "function") openAdmin(ACCESS.admin ? (typeof adminSec !== "undefined" ? adminSec : "data") : "data");
  });
  if (db.auth.getSession) db.auth.getSession().then(r => navUser(r && r.data && r.data.session));
  if (db.auth.onAuthStateChange) db.auth.onAuthStateChange((_e, s) => navUser(s));
  renderWs();
})();
