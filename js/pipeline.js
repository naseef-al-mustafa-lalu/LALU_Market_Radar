/* Customer Success › Conversion › Conversion pipeline: the Conversion (CS) pipeline in HubSpot (ops portal).
   Data: dashboard_datasets row 'pipeline' of dashboard 'cs' (Customer Success team only), synced from HubSpot by the Customer Success sync (src/cs_sync.py) after the Sales sync; earlier built from a HubSpot deal report
   by tools/build_cs_pipeline.py. Won and lost deals follow the Period (by signed / lost date); open deals are as of today. */
let CP = { all: [], stages: [], exported: "", loaded: false, error: "" };
let cpState = { range: "all", owner: "", model: "", q: "", stage: "", sort: ["won", -1] };
try { Object.assign(cpState, JSON.parse(localStorage.getItem("atlas.pipeline.v1") || "{}")); } catch (e) { /* defaults */ }
const cpSave = () => { try { localStorage.setItem("atlas.pipeline.v1", JSON.stringify(cpState)); } catch (e) { /* private mode */ } };
const cpEsc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const cpN = (v) => v == null ? "–" : Math.round(v).toLocaleString("en-GB");
const cpGBP = (v) => v == null ? "–" : "£" + Math.round(v).toLocaleString("en-GB");
const cpDate = (d) => d ? new Date(d).toLocaleDateString("en-GB", Object.assign({ day: "numeric", month: "short" }, new Date(d).getFullYear() !== new Date().getFullYear() ? { year: "numeric" } : {})) : "–";
const CP_RANGES = [["all", "All time"], ["thisfy", "This financial year"], ["lastfy", "Last financial year"], ["l12", "Last 12 months"], ["thisq", "This quarter"], ["thismonth", "This month"], ["lastmonth", "Last month"]];
function cpRange() {
  const t = new Date(), y = t.getFullYear(), m = t.getMonth(), iso = (d) => d.toISOString().slice(0, 10), fy = m >= 3 ? y : y - 1;
  switch (cpState.range) {
    case "thisfy": return [fy + "-04-01", (fy + 1) + "-03-31"];
    case "lastfy": return [(fy - 1) + "-04-01", fy + "-03-31"];
    case "l12": return [iso(new Date(y - 1, m, t.getDate() + 1)), iso(t)];
    case "thisq": { const q = Math.floor(m / 3) * 3; return [iso(new Date(Date.UTC(y, q, 1))), iso(new Date(Date.UTC(y, q + 3, 0)))]; }
    case "thismonth": return [iso(new Date(Date.UTC(y, m, 1))), iso(new Date(Date.UTC(y, m + 1, 0)))];
    case "lastmonth": return [iso(new Date(Date.UTC(y, m - 1, 1))), iso(new Date(Date.UTC(y, m, 0)))];
    default: return null;
  }
}
const cpIn = (d, r) => !r || (d && d >= r[0] && d <= r[1]);

async function loadPipeline() {
  if (CP.loaded) return renderPipeline();
  document.getElementById("cp-body").innerHTML = '<div class="tk-empty">Loading the conversion pipeline…</div>';
  try {
    const { data, error } = await db.from("dashboard_datasets").select("name,payload").eq("dashboard", "cs");
    if (error) throw error;
    const row = (data || []).find((r) => r.name === "pipeline");
    CP.all = row ? row.payload.deals || [] : []; CP.exported = row ? row.payload.exported : ""; CP.synced = row ? row.payload.synced || "" : ""; CP.stages = row ? row.payload.stages || [] : []; CP.loaded = true;
    if (!row) CP.error = "The conversion pipeline has not been published yet.";
  } catch (e) { CP.error = "Could not load the conversion pipeline: " + (e.message || e); }
  renderPipeline();
}

function cpData() {
  const r = cpRange(), q = cpState.q.toLowerCase();
  const base = CP.all.filter((d) => (!cpState.owner || d.owner === cpState.owner) && (!cpState.model || d.model === cpState.model));
  const won = base.filter((d) => d.stage === "Closed Won" && cpIn(d.won, r)), lost = base.filter((d) => d.stage === "Closed Lost" && cpIn(d.lost, r)), open = base.filter((d) => d.open);
  const rows = won.concat(lost, open).filter((d) => (!cpState.stage || d.stage === cpState.stage) && (!q || [d.name, d.owner, d.model, d.contacts].join(" ").toLowerCase().includes(q)));
  return { base, won, lost, open, rows };
}
const cpSum = (a, k) => a.reduce((s, d) => s + (d[k] || 0), 0);

function cpTile(label, pill, body, sub) {
  const cls = pill === "Today" ? "cp-pill live" : "cp-pill";
  return '<div class="cp-tile"><div class="cp-tl"><span>' + label + '</span><span class="' + cls + '">' + pill + '</span></div>' + body + '<div class="cp-sub">' + sub + "</div></div>";
}
const cpOne = (v) => '<div class="cp-v">' + v + "</div>";
const cpPair = (a, al, b, bl) => '<div class="cp-pair"><div><div class="cp-v">' + a + '</div><div class="cp-cap">' + al + '</div></div><div><div class="cp-v">' + b + '</div><div class="cp-cap">' + bl + "</div></div></div>";

function cpMonths(won) {   // conversions by month: PuM as bars, the number of conversions above each
  const r = cpRange(), end = r ? new Date(r[1]) : new Date(), months = [];
  let start = r && cpState.range !== "all" ? new Date(r[0]) : new Date(end.getFullYear(), end.getMonth() - 13, 1);
  if (!r) { const first = won.map((d) => d.won).filter(Boolean).sort()[0]; if (first && new Date(first) < start) start = new Date(first.slice(0, 7) + "-01"); }
  for (let d = new Date(start.getFullYear(), start.getMonth(), 1); d <= end; d = new Date(d.getFullYear(), d.getMonth() + 1, 1)) months.push(d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0"));
  const by = months.map((m) => { const ds = won.filter((d) => (d.won || "").startsWith(m)); return { m, n: ds.length, pum: cpSum(ds, "pum"), val: cpSum(ds, "amount") }; });
  const max = Math.max(1, ...by.map((b) => b.pum)), W = 760, H = 190, bw = Math.max(8, Math.min(40, (W - 20) / by.length - 8)), step = (W - 20) / by.length;
  const bars = by.map((b, i) => { const h = b.pum ? Math.max(3, b.pum / max * (H - 50)) : 0, x = 10 + i * step + (step - bw) / 2, y = H - 24 - h;
    const lab = new Date(b.m + "-01").toLocaleDateString("en-GB", { month: "short" }) + (b.m.endsWith("-01") || i === 0 ? " " + b.m.slice(2, 4) : "");
    return '<g><title>' + lab + ": " + b.n + " conversions · " + cpN(b.pum) + " PuM · " + cpGBP(b.val) + "</title>" + (h ? '<rect x="' + x + '" y="' + y + '" width="' + bw + '" height="' + h + '" rx="3" fill="#30b0c0"/>' : "")
      + (b.n ? '<text x="' + (x + bw / 2) + '" y="' + (y - 5) + '" text-anchor="middle" font-size="11" font-weight="600" fill="#232a42">' + b.n + "</text>" : "")
      + '<text x="' + (x + bw / 2) + '" y="' + (H - 8) + '" text-anchor="middle" font-size="10" fill="#6b7689">' + lab + "</text></g>"; }).join("");
  return '<svg viewBox="0 0 ' + W + " " + H + '" width="100%" role="img" aria-label="Conversions by month: PuM converted, with the number of conversions above each bar">' + bars + '<line x1="10" x2="' + (W - 10) + '" y1="' + (H - 24) + '" y2="' + (H - 24) + '" stroke="#e3e8ef"/></svg>';
}
const CP_STAGE_TIP = "Connected, Awaiting Conversion Decision and Contract Sent (the open stages) show the deals in that stage today. Closed Won and Closed Lost follow the selected Period (by signed / lost date). Click a stage to filter the deals list below; click it again to clear.";
function cpStageChart(won, lost, open) {   // every stage of the pipeline in HubSpot's order (stored by the sync), including stages with no deals: deals and contract value per stage
  if (!CP.stages.length) return '<p class="tk-mute">The stage order is saved with the next Customer Success sync; the chart appears then.</p>';
  const rows = CP.stages.map((s) => { const closed = /^Closed (Won|Lost)$/.test(s), ds = s === "Closed Won" ? won : s === "Closed Lost" ? lost : open.filter((d) => d.stage === s);
    return { s, closed, n: ds.length, val: cpSum(ds, "amount"), pum: cpSum(ds, "pum") }; });
  const max = Math.max(1, ...rows.map((r) => r.n)), tot = rows.reduce((a, r) => a + r.n, 0);
  const head = '<div class="cp-sg cp-sg-h" aria-hidden="true"><span>Stage</span><span>Deals</span><span></span><span class="cp-num">Contract value</span></div>';
  return '<div class="cp-sg-box" role="list" aria-label="Deals by stage">' + head + rows.map((r) => {
    const tip = r.s + ": " + r.n + (r.n === 1 ? " deal" : " deals") + " · " + cpGBP(r.val) + " contract value" + (r.pum ? " · " + cpN(r.pum) + " PuM" : "") + (r.closed ? " (follows the Period)" : " (today)");
    return '<button type="button" role="listitem" class="cp-sg' + (cpState.stage === r.s ? " on" : "") + (r.n ? "" : " zero") + '" data-cp-stage="' + cpEsc(r.s) + '" title="' + cpEsc(tip) + '" aria-pressed="' + (cpState.stage === r.s) + '" aria-label="' + cpEsc(tip) + '">'
      + '<span class="cp-sg-l">' + cpEsc(r.s) + (r.closed ? ' <span class="cp-pill">Period</span>' : ' <span class="cp-pill live">Today</span>') + '</span>'
      + '<span class="cp-sg-t"><span style="width:' + Math.round(r.n / max * 100) + '%"></span></span>'
      + '<span class="cp-sg-v"><b>' + r.n + "</b>" + (tot ? ' <span class="cp-share">' + Math.round(r.n / tot * 100) + "%</span>" : "") + "</span>"
      + '<span class="cp-num cp-sg-m">' + (r.n ? cpGBP(r.val) : "–") + "</span></button>"; }).join("") + "</div>";
}
function cpBars(rows, valueKey, fmt) {   // a simple ranked bar list
  const max = Math.max(1, ...rows.map((r) => r[valueKey] || 0));
  return '<div class="cp-bars">' + rows.map((r) => '<div class="cp-bar-row"><span class="cp-bar-l">' + cpEsc(r.label) + '</span><span class="cp-bar-t"><span style="width:' + Math.round((r[valueKey] || 0) / max * 100) + '%"></span></span><span class="cp-bar-v">' + fmt(r) + "</span></div>").join("") + "</div>";
}

function renderPipeline() {
  const body = document.getElementById("cp-body"); if (!body) return;
  const fr = document.getElementById("cp-fresh"); if (fr) fr.textContent = CP.synced ? "Synced from HubSpot " + new Date(CP.synced).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Europe/London" }) : CP.exported ? "From the HubSpot deal report of " + new Date(CP.exported).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "";
  if (CP.error) { body.innerHTML = '<div class="tk-card tk-empty">' + cpEsc(CP.error) + "</div>"; return; }
  if (!CP.loaded) return;
  const { won, lost, open, rows } = cpData(), owners = [...new Set(CP.all.map((d) => d.owner))].sort(), models = [...new Set(CP.all.map((d) => d.model))].sort();
  const sel = (k, all, vals) => '<select data-cp="' + k + '" aria-label="' + all + '"' + (cpState[k] ? ' class="on"' : "") + '><option value="">' + all + "</option>" + vals.map((v) => "<option" + (cpState[k] === v ? " selected" : "") + ">" + cpEsc(v) + "</option>").join("") + "</select>";
  const bar = '<div class="tk-bar" role="group" aria-label="Filters"><label>Period <select data-cp="range" aria-label="Period">' + CP_RANGES.map(([k, l]) => '<option value="' + k + '"' + (cpState.range === k ? " selected" : "") + ">" + l + "</option>").join("") + "</select></label>"
    + sel("owner", "All owners", owners) + sel("model", "All models", models) + '<input type="search" class="tk-q" data-cp="q" placeholder="Search deals" value="' + cpEsc(cpState.q) + '" aria-label="Search deals"><button type="button" class="tk-reset" data-cp-reset="1">Reset</button></div>';
  const wonPum = cpSum(won, "pum"), wonVal = cpSum(won, "amount"), days = won.map((d) => d.days).filter((d) => d != null).sort((a, b) => a - b);
  const avgDays = days.length ? days.reduce((a, b) => a + b, 0) / days.length : null, med = days.length ? days[Math.floor((days.length - 1) / 2)] : null;
  const openPum = cpSum(open, "pum"), nextClose = open.map((d) => d.close).filter(Boolean).sort()[0];
  const tiles = '<section class="cp-tiles" aria-label="Headline figures">'
    + cpTile("Converted", "Period", cpPair(cpN(won.length), "Conversions", cpN(wonPum), "PuM"), cpGBP(wonVal) + " contract value")
    + cpTile("Contract value won", "Period", cpOne(cpGBP(wonVal)), (wonPum ? "£" + (wonVal / wonPum).toFixed(2) + " per patient · " : "") + won.filter((d) => d.term === 1).length + " of " + won.length + " on 1-year terms")
    + cpTile("In the pipeline", "Today", cpPair(cpN(open.length), "Deals", openPum ? cpN(openPum) : "–", "PuM"), open.length ? "Awaiting conversion decision" + (nextClose ? " · next expected " + cpDate(nextClose) : "") + (openPum ? "" : " · no list size yet") : "Nothing open")
    + cpTile("Win rate", "Period", cpOne(won.length + lost.length ? Math.round(won.length / (won.length + lost.length) * 100) + "%" : "–"), won.length + " won · " + lost.length + " lost")
    + cpTile("Days to close", "Period", cpOne(avgDays == null ? "–" : avgDays.toFixed(1) + " days"), med == null ? "No closed deals" : "Median " + med + " · longest " + days[days.length - 1])
    + "</section>";
  const byOwner = [...new Set(won.concat(open).map((d) => d.owner))].map((o) => { const w = won.filter((d) => d.owner === o); return { label: o, n: w.length, pum: cpSum(w, "pum"), val: cpSum(w, "amount"), open: open.filter((d) => d.owner === o).length }; }).sort((a, b) => b.pum - a.pum || b.open - a.open);
  const byModel = [...new Set(won.map((d) => d.model))].map((m) => { const w = won.filter((d) => d.model === m); return { label: m, n: w.length, pum: cpSum(w, "pum"), val: cpSum(w, "amount") }; }).sort((a, b) => b.pum - a.pum);
  const cards = '<div class="cp-grid"><section class="tk-card cp-card"><div class="cp-h"><h2>Conversions by month</h2><span class="cp-pill">Period</span><span class="tk-mute">PuM converted; the number of conversions above each bar</span></div>' + cpMonths(won) + "</section>"
    + '<section class="tk-card cp-card"><div class="cp-h"><h2>Pipeline by stage</h2><span class="cp-i" tabindex="0" role="img" aria-label="' + cpEsc(CP_STAGE_TIP) + '" data-tip="' + cpEsc(CP_STAGE_TIP) + '">i</span></div>' + cpStageChart(won, lost, open) + "</section>"
    + '<section class="tk-card cp-card"><div class="cp-h"><h2>By owner</h2><span class="cp-pill">Period</span></div>' + (byOwner.length ? cpBars(byOwner, "pum", (r) => r.n + " won · " + cpN(r.pum) + " PuM" + (r.open ? " · " + r.open + " open" : "")) : '<p class="tk-mute">No deals in this period</p>') + "</section>"
    + '<section class="tk-card cp-card"><div class="cp-h"><h2>By commercial model</h2><span class="cp-pill">Period</span></div>' + (byModel.length ? cpBars(byModel, "pum", (r) => r.n + " won · " + cpN(r.pum) + " PuM · " + cpGBP(r.val)) : '<p class="tk-mute">No conversions in this period</p>') + "</section></div>";
  const COLS = [["name", "Practice"], ["stage", "Stage"], ["owner", "Owner"], ["model", "Model"], ["pum", "PuM"], ["amount", "Value"], ["term", "Term"], ["created", "Created"], ["won", "Signed / closed"], ["days", "Days to close"]];
  const [sk, dir] = cpState.sort, val = (d, k) => k === "won" ? (d.won || d.lost || d.close || "") : d[k];
  const sorted = rows.slice().sort((a, b) => { const x = val(a, sk), y = val(b, sk); return ((x == null || x === "") - (y == null || y === "")) || (x < y ? -1 : x > y ? 1 : 0) * dir; });
  const stagePill = (s) => '<span class="tk-pill ' + (s === "Closed Won" ? "cp-won" : s === "Closed Lost" ? "cp-lost" : "cp-open") + '">' + s.replace("Closed ", "") + "</span>";
  const cell = (d, k) => k === "name" ? '<a href="#" class="tk-plink" data-practice="' + cpEsc(d.company || d.name) + '"><b>' + cpEsc(d.name) + "</b></a>" : k === "stage" ? stagePill(d.stage) : k === "pum" ? cpN(d.pum) : k === "amount" ? cpGBP(d.amount) : k === "term" ? (d.term ? d.term + (d.term === 1 ? " year" : " years") : "–") : k === "created" ? cpDate(d.created) : k === "won" ? cpDate(d.won || d.lost || (d.open ? d.close : null)) + (d.open && d.close ? ' <span class="tk-mute">expected</span>' : "") : k === "days" ? (d.open ? "–" : cpN(d.days)) : cpEsc(d[k]);
  const table = '<section class="tk-card"><div class="cp-h" style="padding:14px 16px 0"><h2>Conversion deals</h2><span class="tk-mute">' + rows.length + " deals: won and lost in the period, and every open deal</span>" + (cpState.stage ? '<button type="button" class="tk-reset" data-cp-stage-clear="1">Stage: ' + cpEsc(cpState.stage) + " ✕</button>" : "") + "</div><div class=\"tk-scroll\"><table class=\"tk-table\"><thead><tr>"
    + COLS.map(([k, l]) => '<th scope="col" aria-sort="' + (k === sk ? (dir > 0 ? "ascending" : "descending") : "none") + '"' + (["pum", "amount", "days"].includes(k) ? ' class="cp-num"' : "") + '><button type="button" data-cp-sort="' + k + '">' + l + (k === sk ? (dir > 0 ? " ▲" : " ▼") : "") + "</button></th>").join("") + "</tr></thead><tbody>"
    + (sorted.length ? sorted.map((d) => "<tr>" + COLS.map(([k]) => "<td" + (["pum", "amount", "days"].includes(k) ? ' class="cp-num"' : "") + ">" + cell(d, k) + "</td>").join("") + "</tr>").join("") : '<tr><td colspan="' + COLS.length + '" class="tk-empty">No deals match these filters</td></tr>') + "</tbody></table></div></section>";
  body.innerHTML = bar + tiles + cards + table;
}
(function pipelineInit() {
  const body = document.getElementById("cp-body"); if (!body) return;
  body.addEventListener("change", (e) => { const k = e.target.dataset.cp; if (!k || k === "q") return; cpState[k] = e.target.value; cpSave(); renderPipeline(); });
  body.addEventListener("input", (e) => { if (e.target.dataset.cp !== "q") return; cpState.q = e.target.value; cpSave(); const pos = e.target.selectionStart; renderPipeline(); const q = body.querySelector('[data-cp="q"]'); q.focus(); q.setSelectionRange(pos, pos); });
  body.addEventListener("click", (e) => {
    const s = e.target.closest("[data-cp-sort]"); if (s) { const k = s.dataset.cpSort; cpState.sort = [k, cpState.sort[0] === k ? -cpState.sort[1] : (["name", "stage", "owner", "model"].includes(k) ? 1 : -1)]; cpSave(); renderPipeline(); return; }
    const sg = e.target.closest("[data-cp-stage]"); if (sg) { cpState.stage = cpState.stage === sg.dataset.cpStage ? "" : sg.dataset.cpStage; cpSave(); renderPipeline(); return; }
    if (e.target.closest("[data-cp-stage-clear]")) { cpState.stage = ""; cpSave(); renderPipeline(); return; }
    if (e.target.closest("[data-cp-reset]")) { cpState = { range: "all", owner: "", model: "", q: "", stage: "", sort: ["won", -1] }; cpSave(); renderPipeline(); return; }
    const pl = e.target.closest("[data-practice]"); if (pl) { e.preventDefault(); csOpenPractice(pl.dataset.practice); }
  });
})();
