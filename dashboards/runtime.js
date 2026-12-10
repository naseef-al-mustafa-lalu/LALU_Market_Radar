/* Dashboard runtime for Atlas.
   The Sales performance dashboard was written against a small host API (window.dash): named draw functions that fill
   [data-draw] elements, shared filter params, and datasets by id. This file provides that API inside Atlas, reading the
   datasets from Supabase (table dashboard_datasets) through the signed-in session of the parent Atlas page.
   Contract (kept identical to the original host so the dashboard code runs unchanged):
     dash.data(id)       -> { status: 'ok' | 'loading' | 'missing', data, columns }
     dash.calc(id, {inputs, fn})  derived dataset computed from other datasets
     dash.draw(name, fn | {mount, update})  fills every element with data-draw="name"
     dash.onData(fn)     called before every redraw (re-derives module level state)
     dash.params() / setParams(obj) / resetParams()   shared filter state; setting a param redraws everything
     dash.setLink, dash.loader, dash.refresh, dash.colors
   Nothing here talks to HubSpot: the sync publishes the datasets, this page only reads them. */
(function () {
  'use strict';
  const DATA = {}, CALCS = {}, DRAWS = {}, ONDATA = [], MOUNTS = new WeakMap();
  let P = {}, ready = false, queued = false;
  const DASHBOARD = document.documentElement.dataset.dashboard || 'sales';

  // a dataset stored as { rows|data|results: [objects] } is exposed as just those rows (as the original host did)
  const flat = (v) => {
    if (v && typeof v === 'object' && !Array.isArray(v)) for (const k of ['rows', 'data', 'results']) {
      const a = v[k]; if (Array.isArray(a) && a.length && a[0] && typeof a[0] === 'object' && !Array.isArray(a[0])) return a;
    }
    return v;
  };
  const el = (id) => document.getElementById(id);
  const status = (html, kind) => { const s = el('dx-status'); if (!s) return; s.className = 'dx-status ' + (kind || ''); s.innerHTML = html; s.hidden = !html; };
  const post = (msg) => { try { if (window.parent !== window) window.parent.postMessage(Object.assign({ source: 'atlas-dashboard', dashboard: DASHBOARD }, msg), location.origin); } catch (e) { /* standalone */ } };

  function runAll() {
    ONDATA.forEach((f) => { try { f(); } catch (e) { console.error('onData', e); } });
    document.querySelectorAll('[data-draw]').forEach((node) => {
      const d = DRAWS[node.dataset.draw]; if (!d) return;
      try {
        if (typeof d === 'function') d(node);
        else { if (!MOUNTS.has(node)) MOUNTS.set(node, d.mount ? d.mount(node) : undefined); if (d.update) d.update(node, MOUNTS.get(node)); }
      } catch (e) {
        console.error('draw ' + node.dataset.draw, e);
        node.innerHTML = '<div class="lx-empty" title="' + String(e.message || e).replace(/"/g, '&quot;') + '">This part could not be drawn.</div>';
      }
    });
    postView();
  }
  // tell Atlas which pages this dashboard has and which is open, so Atlas shows them in its own second row
  let lastView = '';
  function postView() {
    const nav = document.querySelector('.lx > nav.lx-tabs[data-seg=tab]'); if (!nav) return;
    const tabs = [...nav.querySelectorAll('button[data-v]')].filter((b) => !b.hidden).map((b) => ({ v: b.dataset.v, label: b.textContent.trim() }));
    const on = nav.querySelector('button.on'), v = JSON.stringify([tabs, on ? on.dataset.v : '']);
    if (v !== lastView) { lastView = v; post({ type: 'view', tabs, tab: on ? on.dataset.v : '' }); }
  }
  function redraw() { if (!ready || queued) return; queued = true; requestAnimationFrame(() => { queued = false; runAll(); }); }

  window.dash = {
    params: () => Object.assign({}, P),
    setParams(o) { let ch = false; for (const k in o) { if (o[k] === null || o[k] === undefined) { if (k in P) { delete P[k]; ch = true; } } else if (P[k] !== o[k]) { P[k] = o[k]; ch = true; } } if (ch) { post({ type: 'params', params: P }); redraw(); } },
    resetParams() { P = {}; post({ type: 'params', params: P }); redraw(); },
    setLink() {},
    data(id) {
      if (id in DATA) return { status: 'ok', data: DATA[id], columns: Array.isArray(DATA[id]) && DATA[id][0] ? Object.keys(DATA[id][0]) : [] };
      if (CALCS[id]) return { status: 'ok', data: CALCS[id]() };
      return { status: ready ? 'missing' : 'loading', data: [] };
    },
    onData: (f) => { ONDATA.push(f); },
    draw(name, f) { if (f) DRAWS[name] = f; },
    calc(id, o) { CALCS[id] = () => o.fn(...o.inputs.map((i) => window.dash.data(i).data)); },
    refresh: redraw,
    loader() {},
    colors: ['#3a6fd8', '#e07b39', '#2a9d8f', '#9b5de5', '#e63946', '#6c757d'],
    version: 'atlas-1',
  };

  // starting params from the address (#p=<json>), so a shared Atlas link reopens the same view
  try { const m = /[#&]p=([^&]+)/.exec(location.hash); if (m) { const o = JSON.parse(decodeURIComponent(m[1])); if (o && typeof o === 'object') P = o; } } catch (e) { P = {}; }

  async function load() {
    status('<span class="dx-spin" aria-hidden="true"></span> Loading dashboard data…');
    let sb = null; try { sb = window.parent !== window && window.parent.atlasDb; } catch (e) { sb = null; }   // Atlas's signed-in client (same origin only)
    if (!sb) { status('Open this dashboard from <b>Atlas → Dashboards</b>. It reads its data with your Atlas sign-in.', 'err'); return; }
    const { data, error } = await sb.from('dashboard_datasets').select('name,payload,updated_at').eq('dashboard', DASHBOARD);
    if (error) { status('Could not load the dashboard data: ' + (error.message || error) + ' <button type="button" id="dx-retry">Try again</button>', 'err'); const b = el('dx-retry'); if (b) b.onclick = load; return; }
    if (!data || !data.length) { status('No data has been published for this dashboard yet. It appears after the next dashboard sync.', 'err'); return; }
    let newest = '';
    for (const r of data) { DATA[r.name] = flat(r.payload); if (r.updated_at > newest) newest = r.updated_at; }
    // the dashboard's own markup and scripts are stored with the data (never in the public repo): mount them, in order
    const pg = DATA._page;
    if (pg && pg.html) {
      el('dash-root').innerHTML = pg.html;
      try { for (const code of pg.scripts || []) { const s = document.createElement('script'); s.textContent = code; document.body.appendChild(s); } }
      catch (e) { console.error(e); status('The dashboard code could not start: ' + (e.message || e), 'err'); return; }
    }
    { const nav = document.querySelector('.lx > nav.lx-tabs[data-seg=tab]'); if (nav && P.tab && !['fc', 'vel'].includes(P.tab) && !nav.querySelector('button[data-v="' + P.tab + '"]')) delete P.tab; }   // a tab this dashboard does not have (an old link, another dashboard's page) opens its first page, not a blank one
    ready = true; status('');
    window.dash.loadedAt = newest;
    runAll(); post({ type: 'ready', datasets: data.length, updated: newest });
  }
  window.addEventListener('load', load);   // the dashboard scripts register their draws synchronously before this fires
})();
/* the Atlas page can push params in (back/forward buttons, shared links) */
window.addEventListener('message', (e) => {
  if (e.origin !== location.origin || !e.data) return;
  if (e.data.type === 'merge-params' && e.data.params) { window.dash.setParams(e.data.params); return; }
  if (e.data.type !== 'set-params') return;
  P = e.data.params && typeof e.data.params === 'object' ? e.data.params : {}; redraw();
});
