/* Customer Success › Tasks: The CS team's HubSpot tasks (sales portal) as a list or a board.
   Data: dashboard_datasets row 'tasks' of dashboard 'cs' (readable by the Customer Success team only), synced from HubSpot by the Customer Success sync (src/cs_sync.py) after the Sales sync; earlier built from a HubSpot
   task export by tools/build_cs_tasks.py. Read-only for now: nothing here changes HubSpot.
   List: choose, reorder and sort columns. Board: group by a field, choose and reorder the lanes, sort the cards.
   Each person's choices are remembered in this browser. */
const TK_KEY = "atlas.tasks.v1";
const TK_COLS = [
  ["practice", "Practice"], ["step", "Task"], ["product", "Product"], ["flow", "Workflow"], ["type", "Type"], ["priority", "Priority"],
  ["due", "Due"], ["owner", "Owner"], ["status", "Status"], ["contact", "Contact"], ["email", "Contact email"], ["postcode", "Postcode"],
  ["completed", "Completed"], ["phone", "Phone"], ["created", "Created"], ["created_by", "Created by"], ["modified", "Last modified"], ["notes", "Notes"], ["id", "Record ID"],
];
const TK_DEFAULT_COLS = ["practice", "step", "flow", "type", "due", "completed", "owner", "status"];
const TK_GROUPS = { status: "Status", priority: "Priority", owner: "Owner", due: "Due", type: "Type", flow: "Workflow" };
const TK_STANDARD = {      // lanes that exist even when no task is in them yet (HubSpot's own values)
  status: ["Not Started", "In Progress", "Waiting", "Completed", "Deferred"], priority: ["High", "Medium", "Low", "None"],
  due: ["Overdue", "Today", "This week", "Next week", "Later", "Earlier", "No date"], type: ["To Do", "Email", "Call", "LinkedIn"],
};
const TK_PRI = { High: 3, Medium: 2, Low: 1, None: 0 };
const TK_SORTS = [["due", "Due date"], ["completed", "Recently completed"], ["priority", "Priority"], ["practice", "Practice"], ["created", "Created"]];
const TK_PAGE = { lane: 20, list: 100 }; let tkMore = {};   // long lanes and lists show more on request
let TK = { all: [], exported: "", loaded: false, error: "" };
let tkState = { view: "board", cols: TK_DEFAULT_COLS.slice(), sort: ["due", 1], group: "status", lanes: {}, cardSort: "due", f: { q: "", owner: "", status: "", priority: "", type: "", flow: "", due: "" } };
try { Object.assign(tkState, JSON.parse(localStorage.getItem(TK_KEY) || "{}")); } catch (e) { /* defaults */ }
const tkSave = () => { try { localStorage.setItem(TK_KEY, JSON.stringify(tkState)); } catch (e) { /* private mode */ } };
const tkEsc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const tkDay = (d) => { const x = new Date(d); x.setHours(0, 0, 0, 0); return x; };
function tkDueBucket(t) {
  if (!t.due) return "No date"; const today = tkDay(new Date()), d = tkDay(t.due), diff = Math.round((d - today) / 864e5);
  if (diff < 0) return t.open ? "Overdue" : "Earlier"; if (diff === 0) return "Today";
  const dow = (today.getDay() + 6) % 7; if (diff <= 6 - dow) return "This week"; if (diff <= 13 - dow) return "Next week"; return "Later";
}
const tkVal = (t, k) => k === "due" ? tkDueBucket(t) : (t[k] || (k === "priority" ? "None" : ""));
const tkFmt = (iso, time) => { if (!iso) return "–"; const d = new Date(iso), yr = d.getFullYear() !== new Date().getFullYear() ? { year: "numeric" } : {};   // the year shows for other years
  return d.toLocaleString("en-GB", Object.assign(time ? { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" } : { weekday: "short", day: "numeric", month: "short" }, yr)); };
const tkInitials = (n) => (n || "?").split(/\s+/).map((p) => p[0]).slice(0, 2).join("").toUpperCase();
const tkNoteTag = (t) => (t.contactSrc === "notes" ? "from task notes" : "");   // a contact read from the task's notes (its Practice line matches the practice from the links) is labelled
const tkMe = () => { const em = (ACCESS && ACCESS.email) || ""; const nm = em.split("@")[0].split(/[._-]+/).map((p) => p.charAt(0).toUpperCase() + p.slice(1)).join(" "); return TK.all.some((t) => t.owner === nm) ? nm : ""; };

let tkPendingOpen = "";
function tkOpenTask(id) {   // from a profile's Tasks tile: Tasks, with that task's side panel open (once the tasks are loaded)
  tkPendingOpen = String(id); showTab("tasks");
  if (TK.loaded) { renderTasks(); tkOpenPending(); }
}
function tkOpenPending() { if (!tkPendingOpen) return; const id = tkPendingOpen; tkPendingOpen = ""; if (TK.all.some((x) => x.id === id)) tkDetail(id); }   // opens the panel (never toggles it): a repeated message leaves it open
async function loadTasks() {
  if (TK.loaded) { renderTasks(); return tkOpenPending(); }
  document.getElementById("tk-body").innerHTML = '<div class="tk-empty">Loading tasks…</div>';
  try {
    const { data, error } = await db.from("dashboard_datasets").select("name,payload,updated_at").eq("dashboard", "cs");
    if (error) throw error;
    const row = (data || []).find((r) => r.name === "tasks");
    TK.all = row ? row.payload.tasks || [] : []; TK.exported = row ? row.payload.exported : ""; TK.synced = row ? row.payload.synced || "" : ""; TK.loaded = true;
    if (!row) TK.error = "No tasks have been published yet.";
  } catch (e) { TK.error = "Could not load tasks: " + (e.message || e); }
  renderTasks(); tkOpenPending();
}
function tkFiltered() {
  const f = tkState.f, q = (f.q || "").toLowerCase(), me = tkMe();
  return TK.all.filter((t) => (!q || [t.practice, t.step, t.product, t.contact, t.email, t.postcode, t.title].join(" ").toLowerCase().includes(q))
    && (!f.owner || (f.owner === "@me" ? t.owner === me : t.owner === f.owner)) && (!f.status || t.status === f.status) && (!f.priority || t.priority === f.priority)
    && (!f.type || t.type === f.type) && (!f.flow || t.flow === f.flow) && (!f.due || tkDueBucket(t) === f.due));
}
function tkCompare(k, dir) {
  return (a, b) => {
    let x = k === "priority" ? TK_PRI[a.priority] || 0 : a[k] || "", y = k === "priority" ? TK_PRI[b.priority] || 0 : b[k] || "";
    if (k === "due" || k === "created" || k === "modified" || k === "completed") { x = x || "9999"; y = y || "9999"; }
    return (x < y ? -1 : x > y ? 1 : 0) * dir || (a.due || "").localeCompare(b.due || "");
  };
}
const tkOpts = (k) => [...new Set(TK.all.map((t) => tkVal(t, k)).filter(Boolean))].sort();

/* ---------- filter bar ---------- */
function tkBar() {
  const ALL = { owner: "All owners", status: "All statuses", priority: "All priorities", due: "Any due date", type: "All types", flow: "All workflows" };   // the label is the first option
  const f = tkState.f, sel = (k, label, vals, extra) => '<select data-f="' + k + '" aria-label="' + label + '"' + (f[k] ? ' class="on"' : "") + '><option value="">' + ALL[k] + "</option>" + (extra || "") + vals.map((v) => '<option' + (f[k] === v ? " selected" : "") + ">" + tkEsc(v) + "</option>").join("") + "</select>";
  const me = tkMe(), right = tkState.view === "list"
    ? '<button type="button" class="tk-btn" data-pop="cols">Columns</button>'
    : '<button type="button" class="tk-btn tk-view" data-pop="view" title="' + TK_GROUPS[tkState.group] + " · " + (TK_SORTS.find((x) => x[0] === tkState.cardSort) || TK_SORTS[0])[1] + '">View <span class="tk-view-sum">' + TK_GROUPS[tkState.group] + " · " + (TK_SORTS.find((x) => x[0] === tkState.cardSort) || TK_SORTS[0])[1] + "</span> ▾</button>";
  return '<div class="tk-bar" role="group" aria-label="Filters"><input type="search" class="tk-q" placeholder="Search tasks" value="' + tkEsc(f.q) + '" aria-label="Search tasks">'
    + sel("owner", "Owner", tkOpts("owner"), me ? '<option value="@me"' + (f.owner === "@me" ? " selected" : "") + ">My tasks</option>" : "")
    + sel("status", "Status", tkOpts("status")) + sel("priority", "Priority", tkOpts("priority")) + sel("due", "Due", TK_STANDARD.due) + sel("type", "Type", tkOpts("type")) + sel("flow", "Workflow", tkOpts("flow"))
    + '<button type="button" class="tk-reset" data-reset="1">Reset</button><span class="tk-right">' + right + "</span></div>";
}

/* ---------- list ---------- */
function tkCell(t, k) {
  if (k === "practice" && t.practice) return '<a href="#" class="tk-plink" data-practice="' + tkEsc(t.practice) + '"><b>' + tkEsc(t.practice) + "</b></a>" + (t.postcode ? ' <span class="tk-mute">' + tkEsc(t.postcode) + "</span>" : "");
  if (k === "priority") return tkPri(t.priority);
  if (k === "due") return tkDueChip(t);
  if (k === "owner") return '<span class="tk-av" title="' + tkEsc(t.owner) + '">' + tkInitials(t.owner) + "</span> " + tkEsc(t.owner);
  if (k === "created" || k === "modified" || k === "completed") return t[k] ? tkFmt(t[k], true) : "–";
  if (k === "practice" && !t.practice) return '<span class="tk-mute">Not named</span>';
  if (k === "notes") { const first = (t.notes || "").split("\n")[0]; return '<span class="tk-note-cell" title="' + tkEsc(t.notes) + '">' + tkEsc(first.length > 70 ? first.slice(0, 70) + "…" : first || "–") + "</span>"; }
  if (k === "email") return t.email ? '<a href="mailto:' + tkEsc(t.email) + '">' + tkEsc(t.email) + "</a>" + (tkNoteTag(t) ? ' <span class="tk-mute" title="' + tkNoteTag(t) + '">(notes)</span>' : "") : "–";
  if (k === "contact") return t.contact ? tkEsc(t.contact) + (tkNoteTag(t) ? ' <span class="tk-mute" title="' + tkNoteTag(t) + '">(notes)</span>' : "") : "–";
  return tkEsc(t[k] || "–");
}
function tkList(rows) {
  const [sk, dir] = tkState.sort, byKey = tkCompare(sk, dir), byDone = tkCompare("completed", -1);
  rows = rows.slice().sort((a, b) => (b.open ? 1 : 0) - (a.open ? 1 : 0) || (sk === "due" && !a.open && !b.open ? byDone(a, b) : byKey(a, b)));   // the list: open tasks first, by the chosen sort (due date by default); completed tasks last, the latest completed first when sorting by due date
  const cols = tkState.cols.map((k) => TK_COLS.find((c) => c[0] === k)).filter(Boolean);
  const head = cols.map(([k, l]) => '<th scope="col" aria-sort="' + (k === sk ? (dir > 0 ? "ascending" : "descending") : "none") + '"><button type="button" data-sort="' + k + '">' + l + (k === sk ? (dir > 0 ? " ▲" : " ▼") : "") + "</button></th>").join("");
  const n = tkMore.list || TK_PAGE.list, more = rows.length - n; rows = rows.slice(0, n);
  return '<div class="tk-card tk-scroll"><table class="tk-table"><thead><tr>' + head + "</tr></thead><tbody>" + (rows.length ? rows.map((t) => '<tr tabindex="0" data-task="' + t.id + '">' + cols.map(([k]) => "<td>" + tkCell(t, k) + "</td>").join("") + "</tr>").join("") : '<tr><td colspan="' + cols.length + '" class="tk-empty">No tasks match these filters</td></tr>') + "</tbody></table>" + (more > 0 ? '<button type="button" class="tk-more" data-more="list">Show ' + Math.min(more, TK_PAGE.list) + " more of " + more.toLocaleString("en-GB") + "</button>" : "") + "</div>";
}

/* ---------- board ---------- */
function tkLaneOrder() {
  const g = tkState.group, have = tkOpts(g), std = TK_STANDARD[g] || [];
  let lanes = tkState.lanes[g];
  if (!lanes) lanes = (std.length ? std.filter((v) => have.includes(v) || (g === "status" && ["Not Started", "In Progress", "Waiting", "Completed"].includes(v)) || (g === "priority" && v !== "None") || g === "due") : have);
  for (const v of have) if (!lanes.includes(v) && !(tkState.lanes[g] || []).includes("!" + v)) lanes = lanes.concat(v);   // a new value always gets a lane unless hidden
  return lanes.filter((v) => !v.startsWith("!"));
}
function tkCardHtml(t) {
  const who = t.practice ? "<b>" + tkEsc(t.practice) + "</b>" : '<b class="tk-mute">' + tkEsc(t.email || "Practice not named") + "</b>";
  return '<article class="tk-kcard" tabindex="0" data-task="' + t.id + '"><div class="tk-kc-top">' + who + (t.priority && t.priority !== "None" ? tkPri(t.priority) : "") + '</div><p class="tk-kc-step">' + tkEsc(t.step) + "</p>"
    + (t.product || t.flow ? '<p class="tk-kc-meta">' + tkEsc([t.product, t.flow].filter(Boolean).join(" · ")) + "</p>" : "")
    + (t.contact ? '<p class="tk-kc-meta"' + (tkNoteTag(t) ? ' title="' + tkNoteTag(t) + '"' : "") + ">" + tkIcon("user") + tkEsc(t.contact) + (tkNoteTag(t) ? ' <span class="tk-mute">(notes)</span>' : "") + "</p>" : "")
    + '<div class="tk-kc-foot">' + (t.open ? tkDueChip(t) : '<span class="tk-done">' + tkIcon("check") + "Done " + tkFmt(t.completed || t.modified) + "</span>") + '<span class="tk-kc-type">' + tkIcon(t.type === "Email" ? "mail" : t.type === "Call" ? "phone" : "check") + tkEsc(t.type) + '</span><span class="tk-av" title="' + tkEsc(t.owner) + '">' + tkInitials(t.owner) + "</span></div></article>";
}
function tkBoard(rows) {
  const g = tkState.group, lanes = tkLaneOrder();
  const sorterFor = (k) => tkCompare(k, k === "priority" || k === "completed" ? -1 : 1);
  return '<div class="tk-board">' + lanes.map((v) => {
    const cards = rows.filter((t) => tkVal(t, g) === v).sort(sorterFor(tkState.cardSort)), n = tkMore["lane:" + v] || TK_PAGE.lane, more = cards.length - n;
    return '<section class="tk-lane" aria-label="' + tkEsc(v) + '"><header><span>' + tkEsc(v) + '</span><span class="tk-count">' + cards.length.toLocaleString("en-GB") + "</span></header>" + '<div class="tk-lane-cards">' + (cards.length ? cards.slice(0, n).map(tkCardHtml).join("") : '<p class="tk-lane-empty">No tasks</p>') + (more > 0 ? '<button type="button" class="tk-more" data-more="lane:' + tkEsc(v) + '">Show ' + Math.min(more, TK_PAGE.lane) + " more of " + more.toLocaleString("en-GB") + "</button>" : "") + "</div></section>";
  }).join("") + "</div>";
}

/* ---------- pieces ---------- */
function tkPri(p) { const c = p === "High" ? "pill-warn" : p === "Low" ? "tk-pri-low" : "tk-pri-mid"; return '<span class="tk-pill ' + c + '">' + tkEsc(p || "None") + "</span>"; }
function tkDueChip(t) { const b = tkDueBucket(t), c = b === "Overdue" ? "tk-due-bad" : b === "Today" ? "tk-due-warn" : "tk-due"; return '<span class="' + c + '" title="' + tkEsc(b) + '">' + tkIcon("cal") + (t.due ? tkFmt(t.due) : "No date") + "</span>"; }
function tkIcon(k) { const d = { cal: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>', mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>', phone: '<path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2"/>', check: '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="m8 12 3 3 5-6"/>', user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-4 4-6 8-6s7 2 8 6"/>' }[k]; return '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + d + "</svg>"; }

/* ---------- popovers: columns (list) and lanes (board) ---------- */
function tkPop(kind, anchor) {
  document.querySelectorAll(".tk-pop").forEach((p) => p.remove());
  const pop = document.createElement("div"); pop.className = "tk-pop"; pop.setAttribute("role", "dialog");
  let items;
  if (kind === "cols") items = tkState.cols.concat(TK_COLS.map((c) => c[0]).filter((k) => !tkState.cols.includes(k))).map((k) => [k, TK_COLS.find((c) => c[0] === k)[1], tkState.cols.includes(k)]);
  else { const g = tkState.group, shown = tkLaneOrder(), all = [...new Set(shown.concat(TK_STANDARD[g] || [], tkOpts(g)))]; items = all.map((v) => [v, v + (tkOpts(g).includes(v) ? "" : " (empty)"), shown.includes(v)]); }
  const head = kind === "cols" ? "" : '<div class="tk-pop-sel"><label>Group by <select data-g="1">' + Object.entries(TK_GROUPS).map(([k, l]) => '<option value="' + k + '"' + (tkState.group === k ? " selected" : "") + ">" + l + "</option>").join("") + '</select></label><label>Sort cards <select data-cs="1">' + TK_SORTS.map(([k, l]) => '<option value="' + k + '"' + (tkState.cardSort === k ? " selected" : "") + ">" + l + "</option>").join("") + "</select></label></div>";
  pop.innerHTML = head + '<p class="tk-pop-h">' + (kind === "cols" ? "Columns: tick to show, arrows to reorder" : "Lanes: tick to show, arrows to reorder") + "</p>" + items.map(([k, l, on], i) => '<div class="tk-pop-row"><label><input type="checkbox" data-k="' + tkEsc(k) + '"' + (on ? " checked" : "") + "> " + tkEsc(l) + '</label><span><button type="button" data-mv="-1" data-k="' + tkEsc(k) + '" aria-label="Move up"' + (i ? "" : " disabled") + '>↑</button><button type="button" data-mv="1" data-k="' + tkEsc(k) + '" aria-label="Move down"' + (i < items.length - 1 ? "" : " disabled") + ">↓</button></span></div>").join("");
  anchor.parentElement.appendChild(pop);
  const order = () => [...pop.querySelectorAll("input[data-k]")].map((c) => [c.dataset.k, c.checked]);
  const apply = () => {
    const o = order();
    if (kind === "cols") tkState.cols = o.filter((x) => x[1]).map((x) => x[0]);
    else tkState.lanes[tkState.group] = o.map(([k, on]) => (on ? k : "!" + k));
    tkSave(); renderTasks(true);
    tkPop(kind, document.querySelector('[data-pop="' + kind + '"]'));   // keep the chooser open while adjusting
  };
  pop.addEventListener("change", (e) => { if (e.target.dataset.g || e.target.dataset.cs) return; apply(); });   // group and sort are handled by the page
  pop.addEventListener("click", (e) => { const b = e.target.closest("[data-mv]"); if (!b) return; const rows = [...pop.querySelectorAll(".tk-pop-row")], r = b.closest(".tk-pop-row"), i = rows.indexOf(r), j = i + +b.dataset.mv; if (j < 0 || j >= rows.length) return; if (+b.dataset.mv < 0) r.parentNode.insertBefore(r, rows[j]); else r.parentNode.insertBefore(rows[j], r); apply(); });
}

/* ---------- detail panel ---------- */
function tkDetail(id) {
  const t = TK.all.find((x) => x.id === id); if (!t) return;
  const row = (l, v) => v ? "<dt>" + l + "</dt><dd>" + v + "</dd>" : "";
  const p = document.getElementById("tk-detail");
  const plink = t.practice ? '<a href="#" class="tk-plink" data-practice="' + tkEsc(t.practice) + '" title="Open this practice\'s profile">' + tkEsc(t.practice) + ' <span aria-hidden="true">›</span></a>' : '<span class="tk-mute">Practice not named</span>';
  p.innerHTML = '<div class="tk-d-head"><div class="tk-d-title"><h3>' + plink + '</h3><p class="tk-d-sub">' + tkEsc([t.flow, t.step].filter(Boolean).join(" · ")) + '</p></div><button type="button" class="tk-x" aria-label="Close" title="Close (Esc)">✕</button></div><div class="tk-d-body"><dl>'
    + row("Status", tkEsc(t.status)) + row("Priority", tkPri(t.priority)) + row("Due", tkDueChip(t)) + row("Type", tkEsc(t.type)) + row("Owner", tkEsc(t.owner)) + row("Product", tkEsc(t.product))
    + row("Service", tkEsc(t.service)) + row("Completed", t.completed ? tkFmt(t.completed, true) : "") + row("Created by", tkEsc(t.created_by))
    + row("Contact", tkEsc(t.contact) + (t.contact && tkNoteTag(t) ? ' <span class="tk-mute">' + tkNoteTag(t) + "</span>" : "")) + row("Phone", t.phone ? '<a href="tel:' + tkEsc(t.phone.replace(/[^0-9+]/g, "")) + '">' + tkEsc(t.phone) + "</a>" : "") + row("Email", t.email ? '<a href="mailto:' + tkEsc(t.email) + '">' + tkEsc(t.email) + "</a>" + (tkNoteTag(t) ? ' <span class="tk-mute">' + tkNoteTag(t) + "</span>" : "") : "") + row("Created", tkFmt(t.created, true)) + row("Last modified", tkFmt(t.modified, true)) + row("HubSpot record", tkEsc(t.id))
    + '</dl><h4>Task notes</h4><p class="tk-notes">' + (t.notes ? tkEsc(t.notes) : '<span class="tk-mute">No notes</span>') + "</p></div>";   // the full notes, as written in HubSpot
  p.hidden = false; p.querySelector(".tk-x").onclick = () => { p.hidden = true; }; p.querySelector(".tk-x").focus();
  const pl = p.querySelector("[data-practice]"); if (pl) pl.onclick = (e) => { e.preventDefault(); p.hidden = true; csOpenPractice(pl.dataset.practice); };
}

/* ---------- render and events ---------- */
function renderTasks(keepPop) {
  const body = document.getElementById("tk-body"); if (!body) return;
  document.querySelectorAll("#tasks-sub [data-tv]").forEach((b) => { const on = b.dataset.tv === tkState.view; b.className = "px-3 py-1 rounded-md " + (on ? "bg-white shadow-sm" : "text-slate-500"); on ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"); });
  const fr = document.getElementById("tk-fresh"); if (fr) fr.textContent = TK.synced ? "Synced from HubSpot " + new Date(TK.synced).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Europe/London" }) : TK.exported ? "From the HubSpot export of " + new Date(TK.exported).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "";
  if (typeof WS !== "undefined" && WS.biz !== "care") { body.innerHTML = '<div class="tk-card tk-empty"><b>No tasks for ' + tkEsc(BIZ[WS.biz] ? BIZ[WS.biz].name : WS.biz) + ' yet</b><br>Tasks appear here once this product\'s HubSpot tasks are connected.</div>'; if (fr) fr.textContent = ""; return; }   // the task data is Lalu Care's
  if (TK.error) { body.innerHTML = '<div class="tk-card tk-empty">' + tkEsc(TK.error) + "</div>"; return; }
  if (!TK.loaded) return;
  const rows = tkFiltered();
  const nf = (x) => x.toLocaleString("en-GB");
  body.innerHTML = tkBar() + '<p class="tk-sum">' + nf(rows.length) + " of " + nf(TK.all.length) + " tasks · " + nf(rows.filter((t) => t.open).length) + " open · " + nf(rows.filter((t) => tkDueBucket(t) === "Overdue").length) + " overdue</p>" + (tkState.view === "list" ? tkList(rows) : tkBoard(rows));
  if (keepPop) { /* popover is rebuilt by its own handler */ }
}
(function tasksInit() {
  const body = document.getElementById("tk-body");
  body.addEventListener("input", (e) => { if (e.target.classList.contains("tk-q")) { tkState.f.q = e.target.value; tkSave(); const pos = e.target.selectionStart; renderTasks(); const q = body.querySelector(".tk-q"); q.focus(); q.setSelectionRange(pos, pos); } });
  body.addEventListener("change", (e) => {
    const t = e.target;
    if (t.dataset.f) tkState.f[t.dataset.f] = t.value; else if (t.dataset.g) tkState.group = t.value; else if (t.dataset.cs) tkState.cardSort = t.value; else return;
    tkMore = {}; tkSave(); renderTasks();
    if (t.dataset.g || t.dataset.cs) tkPop("view", document.querySelector('[data-pop="view"]'));   // keep the View menu open
  });
  body.addEventListener("click", (e) => {
    const mo = e.target.closest("[data-more]"); if (mo) { const k = mo.dataset.more; tkMore[k] = (tkMore[k] || (k === "list" ? TK_PAGE.list : TK_PAGE.lane)) + (k === "list" ? TK_PAGE.list : TK_PAGE.lane); renderTasks(); return; }
    const s = e.target.closest("[data-sort]"); if (s) { const k = s.dataset.sort; tkState.sort = [k, tkState.sort[0] === k ? -tkState.sort[1] : 1]; tkSave(); renderTasks(); return; }
    const p = e.target.closest("[data-pop]"); if (p) { if (document.querySelector(".tk-pop")) document.querySelectorAll(".tk-pop").forEach((x) => x.remove()); else tkPop(p.dataset.pop, p); return; }
    if (e.target.closest("[data-reset]")) { tkState.f = { q: "", owner: "", status: "", priority: "", type: "", flow: "", due: "" }; tkSave(); renderTasks(); return; }
    const pl = e.target.closest("[data-practice]"); if (pl) { e.preventDefault(); csOpenPractice(pl.dataset.practice); return; }
    const row = e.target.closest("[data-task]"); if (row && !e.target.closest("a")) tkDetail(row.dataset.task);
  });
  body.addEventListener("keydown", (e) => { const row = e.target.closest && e.target.closest("[data-task]"); if (row && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); tkDetail(row.dataset.task); } });
  document.addEventListener("click", (e) => { if (!e.target.closest(".tk-pop, [data-pop]")) document.querySelectorAll(".tk-pop").forEach((x) => x.remove()); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") { document.querySelectorAll(".tk-pop").forEach((x) => x.remove()); const d = document.getElementById("tk-detail"); if (d) d.hidden = true; } });
  document.querySelectorAll("#tasks-sub [data-tv]").forEach((b) => (b.onclick = () => { tkState.view = b.dataset.tv; tkSave(); renderTasks(); }));
})();
