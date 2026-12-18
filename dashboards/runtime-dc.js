/* Design-component runtime for Atlas (used by the Customer Success dashboard).
   The CS dashboard pages were designed as .dc.html design components: an HTML template with {{ holes }}, <sc-for> loops,
   <sc-if> branches and event bindings (onClick="{{ fn }}"), plus a `class Component extends DCLogic` with renderVals(),
   state and setState(). This file renders those pages unchanged, reading them (and their data) from Supabase
   (table dashboard_datasets, dashboard 'cs', row '_dc') through the signed-in Atlas client of the parent page.
   From v3.0.0 the pages carry no data: they read the datasets the Customer Success sync publishes (window.CS: meta, overview,
   practices, conversion, settings, monthly: the month by month figures behind the Period dropdown, month: the month chosen there) and, for a practice profile or practice report, that practice's own row p_<ODS code>,
   fetched when the practice is opened. A bundle without "version": 2 (the v2.0.0 mockup) still renders as before.
   Links between pages (<a href="Practices.dc.html">) switch pages in place; Atlas shows the top-level pages in its second row. */
(function () {
  'use strict';
  const DASHBOARD = document.documentElement.dataset.dashboard || 'cs';
  const HOLE = /\{\{\s*([^}]*?)\s*\}\}/g, WHOLE = /^\s*\{\{\s*([^}]*?)\s*\}\}\s*$/;
  const $ = (id) => document.getElementById(id);
  const status = (html, kind) => { const s = $('dx-status'); if (!s) return; s.className = 'dx-status ' + (kind || ''); s.innerHTML = html; s.hidden = !html; };
  const post = (msg) => { try { if (window.parent !== window) window.parent.postMessage(Object.assign({ source: 'atlas-dashboard', dashboard: DASHBOARD }, msg), location.origin); } catch (e) { /* standalone */ } };

  /* ---------- values ---------- */
  function lookup(scope, expr) {
    if (expr === '' || expr === 'undefined') return undefined;
    if (/^-?\d+(\.\d+)?$/.test(expr)) return +expr;
    if (expr === 'true') return true; if (expr === 'false') return false; if (expr === 'null') return null;
    const q = /^(['"])(.*)\1$/.exec(expr); if (q) return q[2];
    const parts = expr.split('.'); let v = scope[parts[0]];
    for (let i = 1; i < parts.length && v != null; i++) v = v[parts[i]];
    return v;
  }
  const text = (v) => (v == null || v === false || v === true || typeof v === 'object' || typeof v === 'function' ? '' : String(v));
  const interp = (s, scope) => s.replace(HOLE, (_, e) => text(lookup(scope, e)));

  /* ---------- component base ---------- */
  let current = null;
  class DCLogic {
    constructor(props) { this.props = props || {}; this.state = {}; }
    setState(p, cb) { const prev = this.state; this.state = Object.assign({}, prev, typeof p === 'function' ? p(prev, this.props) : p); schedule(this, prev, cb); }
    forceUpdate(cb) { schedule(this, this.state, cb); }
  }
  window.DCLogic = DCLogic;
  let queued = null;
  function schedule(inst, prevState, cb) {
    if (!queued) { queued = { inst, prevState, cbs: [] }; Promise.resolve().then(() => { const q = queued; queued = null; if (q.inst !== current) return; render(); if (q.inst.componentDidUpdate) try { q.inst.componentDidUpdate(q.inst.props, q.prevState); } catch (e) { console.error(e); } q.cbs.forEach((f) => f()); }); }
    if (cb) queued.cbs.push(cb);
  }

  /* ---------- template → DOM ---------- */
  let H = new Map(), R = new Map(), hid = 0;
  const textLike = (el) => el.localName === 'textarea' || (el.localName === 'input' && !/^(checkbox|radio|button|submit|reset|file|range|color)$/i.test(el.type || el.getAttribute('type') || ''));
  function build(node, scope, out) {
    if (node.nodeType === 3) { out.push(document.createTextNode(node.nodeValue.indexOf('{{') < 0 ? node.nodeValue : interp(node.nodeValue, scope))); return; }
    if (node.nodeType !== 1) return;
    if (node.localName === 'template' && node.dataset.sc) {
      const kind = node.dataset.sc, kids = node.content.childNodes;
      if (kind === 'if') { const m = WHOLE.exec(node.getAttribute('value') || ''); if (m ? lookup(scope, m[1]) : false) for (const k of kids) build(k, scope, out); return; }
      const m = WHOLE.exec(node.getAttribute('list') || ''), list = m ? lookup(scope, m[1]) : null, as = node.getAttribute('as') || 'item';
      if (list && typeof list.forEach === 'function') Array.from(list).forEach((item, i) => { const s = Object.create(scope); s[as] = item; s.$index = i; for (const k of kids) build(k, s, out); });
      return;
    }
    const el = document.createElementNS(node.namespaceURI, node.localName), props = {};
    for (const a of node.attributes) {
      const name = a.name, val = a.value, m = WHOLE.exec(val);
      if (name.startsWith('hint-')) continue;
      if (/^on[a-z]+$/.test(name)) {
        const f = m ? lookup(scope, m[1]) : null; if (typeof f !== 'function') continue;
        let ev = name.slice(2); if (ev === 'change' && textLike(node)) ev = 'input'; if (ev === 'doubleclick') ev = 'dblclick';
        const id = String(++hid); H.set(id, f); el.setAttribute('data-dc-on-' + ev, id); continue;
      }
      if (name === 'ref') { const r = m ? lookup(scope, m[1]) : null; if (r) { const id = String(++hid); R.set(id, r); el.setAttribute('data-dc-ref', id); } continue; }
      if (m) {
        const v = lookup(scope, m[1]);
        if (name === 'value' || name === 'checked' || name === 'selected' || name === 'disabled') props[name] = v;
        if (v == null || v === false) continue;
        el.setAttribute(name, v === true ? '' : name === 'style' && typeof v === 'object' ? Object.entries(v).map(([k, x]) => k.replace(/[A-Z]/g, (c) => '-' + c.toLowerCase()) + ':' + x).join(';') : String(v));
      } else el.setAttribute(name, val.indexOf('{{') < 0 ? val : interp(val, scope));
    }
    const kids = [];
    for (const k of (node.localName === 'template' ? node.content.childNodes : node.childNodes)) build(k, scope, kids);
    for (const k of kids) el.appendChild(k);
    if (Object.keys(props).length) { el.__dcp = props; applyProps(el, props); }
    out.push(el);
  }
  function applyProps(el, p) {
    if ('value' in p && document.activeElement !== el) { const v = p.value == null ? '' : String(p.value); if (el.value !== v) el.value = v; }
    if ('checked' in p) el.checked = !!p.checked;
    if ('selected' in p) el.selected = !!p.selected;
    if ('disabled' in p) el.disabled = !!p.disabled;
  }
  /* patch the live DOM to match the new render (keeps focus, scroll and typed text) */
  function patch(parent, nodes) {
    for (let i = 0; i < nodes.length; i++) {
      const n = nodes[i], o = parent.childNodes[i];
      if (!o) { parent.appendChild(n); continue; }
      if (o.nodeType !== n.nodeType || (o.nodeType === 1 && (o.namespaceURI !== n.namespaceURI || o.localName !== n.localName))) { parent.replaceChild(n, o); continue; }
      if (o.nodeType !== 1) { if (o.nodeValue !== n.nodeValue) o.nodeValue = n.nodeValue; continue; }
      for (const a of Array.from(o.attributes)) if (!n.hasAttribute(a.name)) o.removeAttribute(a.name);
      for (const a of Array.from(n.attributes)) if (o.getAttribute(a.name) !== a.value) o.setAttribute(a.name, a.value);
      patch(o, Array.from(n.childNodes));
      if (n.__dcp) applyProps(o, n.__dcp);
    }
    while (parent.childNodes.length > nodes.length) parent.removeChild(parent.lastChild);
  }

  /* ---------- pages ---------- */
  let BUNDLE = null, page = '', tpl = null, root = null;
  // solo: one page shown on its own inside Atlas (Admin › Settings › Customer Success); it does not drive Atlas's menus
  const START = window.__DC_START || (() => { try { const m = /[#&]p=([^&]+)/.exec(location.hash); return m ? JSON.parse(decodeURIComponent(m[1])) : null; } catch (e) { return null; } })();
  const SOLO = !!(START && START.solo);
  const postHeight = () => { if (SOLO && root) post({ type: 'height', solo: true, h: Math.ceil(root.getBoundingClientRect().height) }); };   // the content's height, not the window's
  if (SOLO) document.documentElement.classList.add('solo');
  // solo settings: the page's section menu becomes Atlas's tabs; only the chosen section shows
  let SECTION = (START && START.section) || null, SECTIONS = null;
  function applySolo() {
    if (!SOLO || !root) return;
    const nav = root.querySelector('nav[aria-label="Settings sections"]');
    if (nav) {
      if (!SECTIONS) { SECTIONS = [...nav.querySelectorAll('a[href^="#"]')].map((a) => ({ id: a.getAttribute('href').slice(1), label: a.textContent.trim() })); if (!SECTION && SECTIONS[0]) SECTION = SECTIONS[0].id; post({ type: 'sections', solo: true, list: SECTIONS, current: SECTION }); }
      nav.style.display = 'none';
    }
    if (SECTIONS) for (const s of SECTIONS) { const el = root.querySelector('#' + CSS.escape(s.id)); if (el) el.style.display = s.id === SECTION ? '' : 'none'; }
    postHeight();
  }
  function render() {
    H = new Map(); R = new Map(); hid = 0;
    let vals; try { vals = current.renderVals ? current.renderVals() : {}; } catch (e) { console.error(e); status('This page could not be drawn: ' + String(e.message || e), 'err'); return; }
    const out = []; for (const k of tpl.content.childNodes) build(k, Object.assign({}, vals), out);
    patch(root, out);
    root.querySelectorAll('[data-dc-ref]').forEach((el) => { const r = R.get(el.getAttribute('data-dc-ref')); if (typeof r === 'function') r(el); else if (r && typeof r === 'object') r.current = el; });
    pillMeaning(); applySolo(); pageSections(); findState();
  }
  /* Overview: Open profile only works once something is typed in the practice search */
  function findState() {
    const box = root.querySelector('.cs-find'); if (!box) return;
    const q = box.querySelector('input'), a = box.querySelector('a'); if (!q || !a) return;
    const empty = !q.value.trim(); a.setAttribute('aria-disabled', String(empty)); a.tabIndex = empty ? -1 : 0; a.title = empty ? 'Type a practice name or code first' : '';
  }
  /* a page's own section tabs (e.g. Overview: Summary, Reports …) move to Atlas's second row: report them, hide them here */
  let lastSec = '';
  function sectionNav() { return SOLO ? null : root.querySelector('nav[aria-label="Overview sections"], nav[aria-label="Profile sections"]'); }
  function pageSections() {
    const nav = sectionNav(); if (!nav) { if (lastSec) { lastSec = ''; post({ type: 'sections', list: [], current: -1 }); } return; }
    const profile = nav.getAttribute('aria-label') === 'Profile sections', items = [...nav.querySelectorAll('button, a')];
    const badges = items.map((b) => { const x = b.querySelector('span'); return x ? x.textContent.trim() : ''; });
    const list = items.map((b, i) => b.textContent.replace(badges[i], '').replace(/\s+/g, ' ').trim());
    const cur = profile ? items.findIndex((a) => a.getAttribute('href') === page + '.dc.html') : items.findIndex((b) => b.getAttribute('aria-pressed') === 'true');
    if (!profile) { const holder = nav.parentElement && nav.parentElement.children.length === 1 ? nav.parentElement : nav; holder.style.display = 'none'; }
    const sel = root.querySelector('.cs-sample-src select');   // the mockup's sample switcher: shown in Atlas's second row
    const sample = sel ? { options: [...sel.options].map((o) => ({ v: o.value, l: o.textContent.trim() })), value: sel.value } : null;
    const key = page + '|' + list.join('|') + '|' + cur + '|' + (sample ? sample.value : '');
    if (key !== lastSec) { lastSec = key; post({ type: 'sections', kind: profile ? 'profile' : 'page', list, badges, current: cur, page, sample }); }
  }
  /* pills by meaning (as in the Sales dashboard): blue = follows the Period filter, green = live as of today, grey = a fixed window */
  function pillMeaning() {
    root.querySelectorAll('span[style*="#E8EFFC"]').forEach((sp) => {
      const t = sp.textContent.trim(); if (!t || t.length > 24) return;
      if (t === 'Period') { sp.title = 'Follows the Period filter'; return; }
      const live = /^(Today|As of now|Live|Now)$/i.test(t);
      sp.style.background = live ? '#E7F5EE' : '#EEF2F6'; sp.style.color = live ? '#0F7A4B' : '#475467';
      sp.title = live ? 'Live: as of today, ignores the Period filter' : 'A fixed window, not the Period filter';
    });
  }
  /* ---------- the open practice (v3.0.0): its own profile row, fetched when it is opened ---------- */
  const PRACTICE_PAGES = /^(Portfolio|ReportMix|Finance|Account|Export\w*)$/;
  let SB = null, CODE = (START && START.code) || (() => { try { return localStorage.getItem('csmPractice') || ''; } catch (e) { return ''; } })();
  const profileCache = {};
  async function loadPractice(code) {
    if (!code) return null;
    if (profileCache[code]) return profileCache[code];
    const { data, error } = await SB.from('dashboard_datasets').select('name,payload').eq('dashboard', DASHBOARD).eq('name', 'p_' + code);
    if (error) throw error;
    const row = (data || []).find((r) => r.name === 'p_' + code);
    if (row) profileCache[code] = row.payload;
    return row ? row.payload : null;
  }
  let lastTask = { id: '', at: 0 };
  window.__csOpenTask = function (id) { const now = Date.now(); if (lastTask.id === String(id) && now - lastTask.at < 800) return; lastTask = { id: String(id), at: now }; post({ type: 'open-task', id: String(id) }); };   // once per click: a repeat inside a moment is ignored   // a task title on a profile opens that task's side panel in Atlas › Tasks
  window.__csPractice = function (code) { CODE = code; try { localStorage.setItem('csmPractice', code); } catch (e) { /* private mode */ } };
  const V2 = () => BUNDLE && BUNDLE.version >= 2;
  const EXPORT_OF = { free: 'ExportFreemium', payg: 'ExportPayg', all: 'Export', sar: 'ExportSar', none: 'Export' };
  async function show(name, fromAtlas) {
    if (V2() && PRACTICE_PAGES.test(name)) {
      if (!CODE) { name = 'Practices'; }
      else if (!window.CS.profile || window.CS.profile.code !== CODE) {
        status('<span class="dx-spin" aria-hidden="true"></span> Loading the practice…');
        let p = null; try { p = await loadPractice(CODE); } catch (e) { status('Could not load the practice: ' + (e.message || e), 'err'); return; }
        if (!p) { status('No data for practice ' + CODE.replace(/</g, '&lt;') + ' in the last sync.', 'err'); name = 'Practices'; } else { window.CS.profile = p; status(''); }
      }
    }
    showNow(name, fromAtlas);
  }
  function showNow(name, fromAtlas) {
    const def = BUNDLE.pages[name]; if (!def) return;
    if (current && current.componentWillUnmount) try { current.componentWillUnmount(); } catch (e) { console.error(e); }
    page = name; current = null; root.innerHTML = '';
    let st = $('dc-helmet'); st.textContent = def.css || '';
    tpl = document.createElement('template'); tpl.innerHTML = def.tpl;
    try { const Comp = new Function('DCLogic', def.script + '\n;return Component;')(DCLogic); current = new Comp(Object.assign({}, def.props)); current.props = current.props || Object.assign({}, def.props); current.state = current.state || {}; }
    catch (e) { console.error(e); status('This page could not start: ' + String(e.message || e), 'err'); return; }
    render(); window.scrollTo(0, 0);
    if (current.componentDidMount) try { current.componentDidMount(); } catch (e) { console.error(e); }
    document.title = def.title || 'Customer Success';
    const top = BUNDLE.nav.find((t) => t.v === name) ? name : (BUNDLE.parent[name] || BUNDLE.nav[0].v);
    if (SOLO) { postHeight(); return; }
    post({ type: 'view', tabs: BUNDLE.nav, tab: top, page: name });   // page: the page itself, when it is a sub page of the top-level one
    if (!fromAtlas) post({ type: 'params', params: name === BUNDLE.nav[0].v ? {} : (V2() && PRACTICE_PAGES.test(name) && CODE ? { tab: name, code: CODE } : { tab: name }) });
  }

  /* ---------- report pages (Export*.dc.html) → A4 PDF download ---------- */
  const PDF_LIBS = ['../../assets/vendor/html2canvas-1.4.1.min.js', '../../assets/vendor/jspdf-2.5.1.umd.min.js'];
  const loadLib = (src) => new Promise((ok, no) => { const s = document.createElement('script'); s.src = src; s.onload = ok; s.onerror = () => no(new Error('could not load ' + src)); document.head.appendChild(s); });
  // the report opens in a new tab: the browser's PDF viewer, with the report's name and a Download PDF button above it
  const TAB_CSS = 'html,body{margin:0;min-height:100%;font-family:Montserrat,Inter,system-ui,sans-serif;background:#525659}'
    + 'header{position:sticky;top:0;z-index:2;display:flex;align-items:center;gap:10px;height:56px;padding:0 20px;background:#232a42;color:#fff;box-sizing:border-box;box-shadow:0 2px 8px rgba(0,0,0,.25)}'
    + 'header h1{flex:1;margin:0;font-size:15px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}'
    + 'header a,header button{display:inline-flex;align-items:center;height:36px;padding:0 16px;border-radius:8px;border:0;font:inherit;font-weight:700;font-size:13px;text-decoration:none;cursor:pointer}'
    + 'header a{background:#30b0c0;color:#232a42}header button{background:rgba(255,255,255,.12);color:#fff}'
    + 'main{display:flex;flex-direction:column;align-items:center;gap:20px;padding:24px 16px 48px}main img{display:block;width:min(794px,100%);height:auto;background:#fff;box-shadow:0 4px 18px rgba(0,0,0,.35)}'
    + '.wait{display:grid;place-items:center;min-height:60vh;color:#fff;font-size:14px}'
    + '@page{size:A4;margin:0}@media print{body{background:#fff}header{display:none}main{padding:0;gap:0}main img{width:210mm;height:297mm;box-shadow:none;break-after:page}}';
  function reportTab(w, title, body) { w.document.open(); w.document.write('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>' + title.replace(/</g, '&lt;') + '</title><style>' + TAB_CSS + '</style></head><body>' + body + '</body></html>'); w.document.close(); }
  async function exportPdf(name, win) {
    if (V2() && window.CS.profile) name = EXPORT_OF[window.CS.profile.key] || name;   // the practice's own report type, from its plan
    const def = BUNDLE.pages[name]; if (!def) return;
    const title = (def.title || name) + (V2() && window.CS.profile ? ' – ' + window.CS.profile.name + ', ' + ((window.CS.meta || {}).monthLabel || '') : ''), file = title.replace(/[\\/:*?"<>|]+/g, '-') + '.pdf', esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;');
    if (win) reportTab(win, title, '<header><h1>' + esc(title) + '</h1></header><div class="wait">Preparing the report…</div>');
    status('<span class="dx-spin" aria-hidden="true"></span> Making the PDF…');
    let box = null, st = null;
    try {
      if (!window.html2canvas) await loadLib(PDF_LIBS[0]);
      if (!window.jspdf) await loadLib(PDF_LIBS[1]);
      st = document.createElement('style'); st.textContent = def.css || ''; document.head.appendChild(st);
      box = document.createElement('div'); box.style.cssText = 'position:fixed;left:-10000px;top:0;width:794px;background:#fff';
      const t = document.createElement('template'); t.innerHTML = def.tpl;
      const Comp = new Function('DCLogic', def.script + '\n;return Component;')(DCLogic), inst = new Comp(Object.assign({}, def.props));
      const vals = inst.renderVals ? inst.renderVals() : {}, keepH = H, keepR = R; H = new Map(); R = new Map();
      const out = []; for (const k of t.content.childNodes) build(k, Object.assign({}, vals), out); out.forEach((n) => box.appendChild(n));
      H = keepH; R = keepR;
      document.body.appendChild(box); if (document.fonts && document.fonts.ready) await document.fonts.ready; await new Promise((r) => setTimeout(r, 200));
      const sheets = [...box.children].filter((el) => el.offsetHeight > 0);   // each A4 sheet in the report is a page
      const pdf = new window.jspdf.jsPDF({ unit: 'mm', format: 'a4', orientation: 'portrait', compress: true }), pages = [];
      for (const sheet of sheets.length ? sheets : [box]) {
        const canvas = await window.html2canvas(sheet, { scale: 2, backgroundColor: '#ffffff', useCORS: true, logging: false });
        const perPage = Math.round(canvas.width * 297 / 210);        // a sheet taller than A4 continues on further pages
        for (let y = 0; y < canvas.height - 2; y += perPage) {
          const c = document.createElement('canvas'); c.width = canvas.width; c.height = Math.min(perPage, canvas.height - y);
          c.getContext('2d').drawImage(canvas, 0, y, canvas.width, c.height, 0, 0, canvas.width, c.height);
          const img = c.toDataURL('image/jpeg', 0.92);
          if (pages.length) pdf.addPage();
          pages.push(img); pdf.addImage(img, 'JPEG', 0, 0, 210, c.height * 210 / canvas.width);
        }
      }
      pdf.setProperties({ title });
      if (win && !win.closed) {
        // the tab shows the report pages itself (no reliance on the browser's PDF viewer, which a restricted page may not be allowed
        // to use: that showed as "file not found"), and carries the PDF file for Download PDF; Print gives A4 pages too
        const pdfUri = pdf.output('datauristring');
        reportTab(win, title, '<header><h1>' + esc(title) + '</h1><button type="button" onclick="window.print()">Print</button><a id="dl" href="' + pdfUri + '" download="' + esc(file).replace(/"/g, '&quot;') + '">Download PDF</a></header>'
          + '<main>' + pages.map((src, i) => '<img src="' + src + '" alt="' + esc(title).replace(/"/g, '&quot;') + ', page ' + (i + 1) + '">').join('') + '</main>');
      } else pdf.save(file);   // no tab (blocked): download instead
      status('');
    } catch (e) { console.error(e); status('Could not make the PDF: ' + (e.message || e), 'err'); if (win && !win.closed) reportTab(win, title, '<header><h1>' + esc(title) + '</h1></header><div class="wait">Could not make the PDF: ' + esc(String(e.message || e)) + '</div>'); }
    finally { if (box) box.remove(); if (st) st.remove(); }
  }
  window.__dcExportPdf = exportPdf;   // for tests

  /* open a practice's profile by name (from Atlas Tasks): search All practices and open the match, as a click would */
  async function openPractice(name) {
    if (!BUNDLE.pages.Practices) return;
    if (page !== 'Practices') show('Practices');
    await new Promise((r) => setTimeout(r, 60));
    const q = root.querySelector('section[aria-label="Search and filters"] input[type="search"], section[aria-label="Search and filters"] input[type="text"]');
    if (q) { q.value = name; q.dispatchEvent(new Event('input', { bubbles: true })); await new Promise((r) => setTimeout(r, 120)); }
    const norm = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim(), want = norm(name);
    const links = [...root.querySelectorAll('a[href="Portfolio.dc.html"]')];
    const hit = links.find((a) => norm(a.textContent) === want) || links.find((a) => norm(a.textContent).includes(want) || want.includes(norm(a.textContent)));
    if (hit) hit.click();   // otherwise the list stays filtered to the closest matches
  }

  /* ---------- events, links ---------- */
  function wire() {
    root.addEventListener('input', (e) => { if (e.target.closest && e.target.closest('.cs-find')) findState(); });
    root.addEventListener('click', (e) => {   // a disabled Open profile does nothing (mouse or keyboard)
      const a = e.target.closest && e.target.closest('.cs-find a[aria-disabled="true"]');
      if (a) { e.preventDefault(); e.stopPropagation(); const q = a.closest('.cs-find').querySelector('input'); if (q) q.focus(); }
    }, true);
    for (const type of ['click', 'input', 'change', 'keydown', 'keyup', 'submit', 'dblclick', 'focusin', 'focusout']) root.addEventListener(type, (e) => {
      for (let el = e.target; el && el !== root.parentNode; el = el.parentElement) {
        const id = el.getAttribute && el.getAttribute('data-dc-on-' + type);
        if (id) { const f = H.get(id); if (f) try { f(e); } catch (x) { console.error(x); } if (e.cancelBubble) break; }
      }
      if (type === 'click' && !e.defaultPrevented) {
        const a = e.target.closest && e.target.closest('a[href]'); if (!a) return;
        const m = /^(?:\.\/)?([A-Za-z0-9_-]+)\.dc\.html(?:#.*)?$/.exec(a.getAttribute('href'));
        if (m && /^Export/.test(m[1]) && BUNDLE.pages[m[1]]) { e.preventDefault(); exportPdf(m[1], window.open('', '_blank')); return; }   // reports open as PDFs in a new tab (opened now, while the click allows it)
        if (m && m[1] === 'Settings' && !SOLO) { e.preventDefault(); post({ type: 'open-settings', scope: 'care:cs' }); return; }   // settings live in Atlas › Admin
        if (m && BUNDLE.pages[m[1]]) { e.preventDefault(); show(m[1]); }
      }
    });
  }
  window.addEventListener('message', (e) => {
    if (e.origin !== location.origin || !e.data || !BUNDLE) return;
    if (e.data.type === 'open-practice' && !SOLO) { openPractice(e.data.name); return; }
    if (e.data.type === 'section-click' && !SOLO) { const nav = sectionNav(), b = nav && nav.querySelectorAll('button, a')[e.data.i]; if (b) b.click(); return; }
    if (e.data.type === 'sample-set' && !SOLO) { const sel = root.querySelector('.cs-sample-src select'); if (sel) { sel.value = e.data.value; sel.dispatchEvent(new Event('change', { bubbles: true })); } return; }
    if (e.data.type === 'cs-save' && SOLO) { if (typeof window.__csDoSave === 'function') window.__csDoSave(); return; }   // Atlas's Save settings button
    if (e.data.type === 'section' && SOLO) { SECTION = e.data.id; applySolo(); window.scrollTo(0, 0); return; }
    const p = e.data.params; if ((e.data.type === 'merge-params' || e.data.type === 'set-params') && p) { if (p.code) CODE = String(p.code); show(p.tab && BUNDLE.pages[p.tab] ? p.tab : BUNDLE.nav[0].v, true); }
  });

  async function load() {
    status('<span class="dx-spin" aria-hidden="true"></span> Loading dashboard…');
    let sb = null; try { sb = window.parent !== window && window.parent.atlasDb; } catch (e) { sb = null; }   // Atlas's signed-in client (same origin only)
    if (!sb) { status('Open this dashboard from <b>Atlas → Dashboards</b>. It reads its data with your Atlas sign-in.', 'err'); return; }
    SB = sb;
    // every dataset but the per-practice rows (p_<code>: fetched one at a time when a practice is opened)
    const { data, error } = await sb.from('dashboard_datasets').select('name,payload,updated_at').eq('dashboard', DASHBOARD).not('name', 'like', 'p\\_%');
    if (error) { status('Could not load the dashboard: ' + (error.message || error), 'err'); return; }
    const row = (data || []).find((r) => r.name === '_dc');
    if (!row) { status('This dashboard has not been published yet.', 'err'); return; }
    BUNDLE = row.payload; root = $('dash-root');
    const ds = {}; (data || []).forEach((r) => { if (r.name !== '_dc') ds[r.name] = r.payload; });
    window.CS = { meta: ds.meta || {}, overview: ds.overview || {}, practices: ds.practices || [], conversion: ds.conversion || {}, settings: ds.settings || {}, monthly: ds.monthly || {}, expansion: ds.expansion || {}, month: null, profile: null, canEditSettings: false };
    if (V2() && !ds.meta && !SOLO) { status('The Customer Success data has not been synced yet. It appears after the next Customer Success sync.', 'err'); return; }
    try { const a = await sb.rpc('my_access'); window.CS.canEditSettings = !!(a && a.data && a.data.admin); } catch (e) { /* read-only */ }
    window.__csSaveSettings = async function (value) {   // admins only (the database checks): the next sync builds with these settings
      try { const r = await sb.rpc('cs_save_settings', { p_value: value }); if (r.error) return { error: r.error.message || String(r.error) }; window.CS.settings = value; return { ok: true }; }
      catch (e) { return { error: String(e.message || e) }; }
    };
    wire(); status('');
    if (!SOLO) post({ type: 'ready', updated: V2() ? (window.CS.meta.dataTo || row.updated_at) : (BUNDLE.dataTo || row.updated_at), synced: V2() ? window.CS.meta.synced : undefined });
    show(START && START.tab && BUNDLE.pages[START.tab] ? START.tab : BUNDLE.nav[0].v, true);
    if (SOLO && window.ResizeObserver) new ResizeObserver(postHeight).observe(root);
  }
  window.addEventListener('load', load);
})();
