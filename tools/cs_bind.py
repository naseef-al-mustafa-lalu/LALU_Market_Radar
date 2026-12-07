"""Customer Success pages: the tools that separate the design's pages from their data.

The design pages (.dc.html) were drawn with the sample practices' October 2026 figures written into them. tools/build_cs_dashboard.py keeps
their layout, wording and behaviour and takes the figures out: each written figure becomes a hole ({{ name }}) or a loop filled from the
synced datasets (window.CS: meta, overview, practices, conversion, settings and the open practice's profile), and each page's script is
replaced by tools/cs_pages/<Page>.js or patched to read those datasets.
The rules that name the design's own text (and so quote the sample practices' figures) are NOT in this public repository: they travel with
the private design, as cs_design_bind.py in the same folder as the .dc.html pages, and use the helpers below. Every rule asserts that the
design text it replaces is there, so a changed design stops the build; check_no_figures() then refuses a bundle that still carries one."""
import pathlib
import re

PAGES = pathlib.Path(__file__).resolve().parent / "cs_pages"
NUM = r"-?\d+(?:\.\d+)?"


def sub(t, old, new, n=1, page=""):
    c = t.count(old)
    assert c == n, f"{page}: expected {n}× {old[:90]!r}, found {c}"
    return t.replace(old, new)


def resub(t, pat, new, n=1, page="", flags=0):
    out, c = re.subn(pat, new, t, flags=flags)
    assert c == n, f"{page}: expected {n}× /{pat[:90]}/, found {c}"
    return out


def loop(t, after, item, lst, var="x", page="", holes=None, min_items=2):
    """Consecutive copies of one element (a regex with named groups, one per varying part) after the text `after` become one
    <template data-sc="for"> whose item has holes {{var.group}} (or holes[group])."""
    start = t.index(after) if after else 0
    rx = re.compile(item)
    m = rx.search(t, start)
    assert m, f"{page}: no item for loop {lst} after {after[:40]!r}"
    first, end, k = m, m.end(), 1
    while True:
        nx = rx.match(t, end)
        if not nx:
            ws = re.match(r"\s+", t[end:])
            nx = rx.match(t, end + ws.end()) if ws else None
        if not nx:
            break
        end, k = nx.end(), k + 1
    assert k >= min_items, f"{page}: loop {lst} found {k} items"
    proto = first.group(0)
    spans = sorted(((first.start(g) - first.start(), first.end(g) - first.start(), g) for g in rx.groupindex if first.start(g) >= 0), reverse=True)
    for a, b, g in spans:
        proto = proto[:a] + "{{" + var + "." + (holes or {}).get(g, g) + "}}" + proto[b:]
    return t[:first.start()] + f'<template data-sc="for" list="{{{{{lst}}}}}" as="{var}">' + proto + "</template>" + t[end:]


def wrap_if(t, marker, cond, tag, page=""):
    """Wrap the <tag> element that contains `marker` (the innermost one) in <template data-sc="if" value="{{cond}}">."""
    i = t.index(marker)
    s = t.rfind("<" + tag, 0, i)
    while s >= 0:
        e = balanced(t, s, tag)
        if e > i:
            return t[:s] + f'<template data-sc="if" value="{{{{{cond}}}}}">' + t[s:e] + "</template>" + t[e:]
        s = t.rfind("<" + tag, 0, s)
    raise AssertionError(f"{page}: no <{tag}> around {marker[:40]!r}")


def drop(t, marker, tag, page=""):
    """Remove the innermost <tag> element containing `marker`."""
    i = t.index(marker)
    s = t.rfind("<" + tag, 0, i)
    while s >= 0:
        e = balanced(t, s, tag)
        if e > i:
            return t[:s] + t[e:]
        s = t.rfind("<" + tag, 0, s)
    raise AssertionError(f"{page}: no <{tag}> around {marker[:40]!r}")


def balanced(t, start, tag):
    depth, i = 0, start
    while True:
        o, c = t.find("<" + tag, i), t.find("</" + tag + ">", i)
        if o != -1 and o < c:
            depth += 1
            i = o + 1
        else:
            depth -= 1
            i = c + len(tag) + 3
            if depth == 0:
                return i


def script(name):
    return (PAGES / f"{name}.js").read_text()


def check_no_figures(pages, figures):
    """Refuse a bundle that still carries one of the design's figures or sample practices (the data lives in the datasets only)."""
    left = []
    for name, pg in pages.items():
        for part in ("tpl", "script"):
            for f in figures:
                if f in pg[part]:
                    left.append(f"{name}.{part}: {f}")
    assert not left, "design figures left in the pages: " + "; ".join(left[:20])


def fit_month_chart(tpl, title="Reports submitted by month"):
    """The design lays the monthly bars and their labels out in exactly 10 grid columns, so the 11th month (November) wrapped under January and every later month would too.
    Both grids (bars, then labels) flow into as many equal columns as there are months."""
    at = tpl.index(title)
    fixed = "grid-template-columns: repeat(10, minmax(0, 1fr))"
    new = "grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr)"
    out, n = tpl[:at], 0
    rest = tpl[at:]
    while n < 2 and fixed in rest:
        rest = rest.replace(fixed, new, 1)
        n += 1
    if n != 2:
        raise AssertionError("the monthly chart's two 10-column grids were not found")
    return out + rest


_ATTN_PILL = re.compile(r'(<button type="button" style="height: 32px; padding: 0 12px; border-radius: 999px;[^>]*>(?:All|Notice date soon|Volume drop|Backlog|Breaching freemium|Pilot|CSM sentiment)</button>\s*){7}')


def wire_attention_filters(tpl):
    """The Overview's seven 'Practices needing attention' pills were static design buttons with no handler: the script built the filter but nothing called it.
    They become one loop over attnFilters (label, pressed, colours, pick)."""
    new = ('<template data-sc="for" list="{{attnFilters}}" as="f"><button type="button" aria-pressed="{{f.pressed}}" onClick="{{f.pick}}" '
           'style="height: 32px; padding: 0 12px; border-radius: 999px; border: 1px solid {{f.border}}; background: {{f.bg}}; color: {{f.fg}}; font: inherit; font-size: 13px; font-weight: {{f.weight}}; cursor: pointer">{{f.label}}</button></template>\n')
    out, n = _ATTN_PILL.subn(lambda m: new, tpl, count=1)
    if n != 1:
        raise AssertionError("the seven attention pills were not found")
    return out


def label_report_type_columns(tpl):
    """The report-type mix header said 'Oct' and 'vs Sep' whatever the period; the figures are the period month and its change on the month before."""
    old = '<span style="text-align: right">Oct</span><span style="text-align: right">vs Sep</span>'
    if tpl.count(old) != 1:
        raise AssertionError("the report-type mix column headers were not found")
    return tpl.replace(old, '<span style="text-align: right">{{tx.curShort}}</span><span style="text-align: right">{{tx.prevLabel}}</span>')


_CSV_LINK = re.compile(r'<a href="https://app\.hubspot\.com" class="cs-dl"( style="[^"]*")>Download table \(CSV\)</a>')
_CSV_TAIL = "showMoreRows: function () { self.setState({ limit: st.limit + 25 }); }"
_CSV_CODE = r"""showMoreRows: function () { self.setState({ limit: st.limit + 25 }); },
    downloadCsv: function () {
      const cell = function (v) { const s = v === null || v === undefined ? '' : String(v); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
      const month = CSM.monthShort ? CSM.monthShort[CSM.monthShort.length - 1] : '';
      const head = ['Practice', 'Code', 'Reports (' + month + ')', 'Reports (' + (CSM.prevShort || 'previous month') + ')', 'Change', 'Fee paying %', 'Avg turnaround (days)', 'Open now', 'Amount (' + month + ')', 'Commercial model', 'Service stage', 'CSM sentiment', 'Needs attention'];
      const lines = [head].concat(rows.map(function (r) {
        return [r.n, r.c, r.o, r.s, r.s ? Math.round((r.o - r.s) / r.s * 100) + '%' : '', r.f, r.t === undefined ? '' : r.t.toFixed(1), r.op, r.a, r.m, r.st, r.se, (r.fl || []).join('; ')];
      })).map(function (l) { return l.map(cell).join(','); });
      const blob = new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'practices-' + (CSM.month || 'table') + '.csv';
      document.body.appendChild(a); a.click(); document.body.removeChild(a); setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000);
    }"""


def wire_practice_csv(tpl, script):
    """'Download table (CSV)' was a link to app.hubspot.com, so it sent the dashboard to HubSpot and downloaded nothing. It now saves the table as it stands (every practice
    the search and filters leave, in the chosen order, not only the rows shown)."""
    if len(_CSV_LINK.findall(tpl)) != 1 or script.count(_CSV_TAIL) != 1:
        raise AssertionError("the practice table's download link or its row loader was not found")
    tpl = _CSV_LINK.sub(lambda m: '<button type="button" class="cs-dl" onClick="{{downloadCsv}}"' + m.group(1).replace('text-decoration: none', 'text-decoration: none; cursor: pointer; font-family: inherit') + '>Download table (CSV)</button>', tpl)
    return tpl, script.replace(_CSV_TAIL, _CSV_CODE)


PROFILE_FIXES = {
    "Portfolio": [("Math.round(P.comp[o] / oct * 100) + '% of submitted", "(oct ? Math.round(P.comp[o] / oct * 100) : 0) + '% of submitted"),
                  ("(P.rej[o] / oct * 100).toFixed(1) + '% of submitted", "(oct ? P.rej[o] / oct * 100 : 0).toFixed(1) + '% of submitted")],   # a practice with no reports this month showed NaN%
    "Account": [("P.notice + (dn !== null && dn < 60", "(P.notice || '\\u2013') + (dn !== null && dn < 60"),                                   # no notice date printed "null"
                ("tile('Contract renewal', P.renewal,", "tile('Contract renewal', P.renewal || '\\u2013',")],
    "Finance": [("cv.contract + ' \\u00b7 ' + cv.nonfee + '% non-fee (limit 40%)'", "cv.contract + ' \\u00b7 ' + (cv.nonfee === null || cv.nonfee === undefined ? '\\u2013' : cv.nonfee + '%') + ' non-fee (limit 40%)'")],   # no non-fee share printed "null%"
}


def fix_profile_figures(pages):
    """Empty values on a practice profile printed NaN% (no reports this month), 'null' (no notice or renewal date) and 'null%' (no non-fee share). Each becomes a dash or 0%."""
    for page, pairs in PROFILE_FIXES.items():
        s = pages[page]["script"]
        for old, new in pairs:
            if s.count(old) != 1:
                raise AssertionError("profile script text not found once in " + page + ": " + old[:50])
            s = s.replace(old, new)
        pages[page]["script"] = s


_PERIOD_SELECT = re.compile(r'(<select id="ov-period") (style="[^"]*")><option>\{\{tx\.period\}\}</option></select>')


def bind_period_select(tpl):
    """The Overview's Period dropdown held one option, the latest month. It lists every month of the sync window (periodOpts) and switches the page to the month chosen."""
    new = lambda m: m.group(1) + ' value="{{selectedPeriod}}" onChange="{{onPeriod}}" ' + m.group(2) + '><template data-sc="for" list="{{periodOpts}}" as="o" hint-placeholder-count="13"><option value="{{o.v}}">{{o.l}}</option></template></select>'   # noqa: E731
    out, n = _PERIOD_SELECT.subn(new, tpl, count=1)
    if n != 1:
        raise AssertionError("the Overview's Period dropdown was not found")
    return out


_TOP_END = re.compile(r'(<tfoot>.*?</tfoot>\s*</table>\s*</div>\s*</section>)(\s*</template>)', re.S)
_OTHER = """
<template data-sc="if" value="{{hasTopOther}}"><section aria-label="Other senders" style="background: #FFFFFF; border: 1px solid #E3E8EF; border-radius: 14px; box-shadow: 0 1px 2px rgba(16,24,40,.05), 0 1px 3px rgba(16,24,40,.04); padding: 20px; display: flex; flex-direction: column; gap: 10px">
<h2 style="margin: 0; font-family: Montserrat, Inter, system-ui, 'Segoe UI', sans-serif; font-size: 18px">Other senders</h2>
<p style="margin: 0; font-size: 13px; color: #5B6678">{{tx.otherNote}}</p>
<div style="overflow-x: auto"><table style="width: 100%; border-collapse: collapse; font-size: 14px; min-width: 760px">
<thead><tr style="text-align: left; color: #5B6678; font-size: 12px"><th scope="col" style="padding: 8px 12px; border-bottom: 1px solid #E3E8EF">Sender</th><th scope="col" style="padding: 8px 12px; border-bottom: 1px solid #E3E8EF; text-align: right">{{tx.curShort}}</th><th scope="col" style="padding: 8px 12px; border-bottom: 1px solid #E3E8EF; text-align: right">{{tx.prevLabel}}</th><th scope="col" style="padding: 8px 12px; border-bottom: 1px solid #E3E8EF; text-align: right">Fee paying</th><th scope="col" style="padding: 8px 12px; border-bottom: 1px solid #E3E8EF; text-align: right">Avg turnaround</th><th scope="col" style="padding: 8px 12px; border-bottom: 1px solid #E3E8EF; text-align: right">In progress</th><th scope="col" style="padding: 8px 12px; border-bottom: 1px solid #E3E8EF; text-align: right">Amount</th></tr></thead>
<tbody><template data-sc="for" list="{{topOther}}" as="t" hint-placeholder-count="6"><tr>
<td style="padding: 10px 12px; border-bottom: 1px solid #EEF2F6">{{t.name}}</td>
<td style="padding: 10px 12px; border-bottom: 1px solid #EEF2F6; text-align: right; font-weight: 600; font-variant-numeric: tabular-nums">{{t.oct}}</td>
<td style="padding: 10px 12px; border-bottom: 1px solid #EEF2F6; text-align: right; font-variant-numeric: tabular-nums">{{t.sep}}</td>
<td style="padding: 10px 12px; border-bottom: 1px solid #EEF2F6; text-align: right; font-variant-numeric: tabular-nums">{{t.fee}}</td>
<td style="padding: 10px 12px; border-bottom: 1px solid #EEF2F6; text-align: right; font-variant-numeric: tabular-nums">{{t.tat}}</td>
<td style="padding: 10px 12px; border-bottom: 1px solid #EEF2F6; text-align: right; font-variant-numeric: tabular-nums">{{t.open}}</td>
<td style="padding: 10px 12px; border-bottom: 1px solid #EEF2F6; text-align: right; font-variant-numeric: tabular-nums">{{t.rev}}</td>
</tr></template></tbody></table></div>
</section></template>"""


def add_other_senders(tpl):
    """Practices by volume lists practices only; reports with no GP practice code (a company named Patient, PIP providers, insurers) get their own card under it."""
    at = tpl.index('aria-label="Practices by volume"')
    m = _TOP_END.search(tpl, at)
    if not m:
        raise AssertionError("the Practices by volume card was not found")
    return tpl[:m.end(1)] + _OTHER + tpl[m.start(2):]


_PRACTICES_HEAD = "renderVals() {\n  const self = this;\n  const st = this.state;"
_PRACTICES_MONTH = """
  // The month chosen in the Overview's Period dropdown (window.CS.month): its reports, fee share, turnaround, amount and report types replace the latest month's.
  var MOm = (window.CS && window.CS.monthly) || {}, SELm = window.CS && window.CS.month && (MOm.by || {})[window.CS.month] || null;
  if (SELm && window.CS.month === (window.CS.meta || {}).month) SELm = null;
  var NOPREV = !!SELm && !SELm.meta.prev;
  var CSM = SELm ? Object.assign({}, window.CS.meta, SELm.meta, { monthShort: ((window.CS.meta || {}).monthShort || []).slice(0, -1).concat([SELm.meta.selShort]) }) : (window.CS && window.CS.meta) || {};
  var PRACTICES = (window.CS && window.CS.practices) || [];
  if (SELm) {
    var PMP = SELm.meta.prev && MOm.by[SELm.meta.prev] ? MOm.by[SELm.meta.prev].pm : {};
    PRACTICES = PRACTICES.map(function (r) {
      var x = SELm.pm[r.c], y = PMP[r.c], n = Object.assign({}, r, { o: x ? x[0] : 0, s: y ? y[0] : 0, a: x ? x[3] : 0 });
      delete n.f; delete n.t; delete n.ty;
      if (x) { n.f = x[1]; if (x[2] !== null && x[2] !== undefined) n.t = x[2]; n.ty = x[4].map(function (i) { return MOm.tyNames[i]; }).sort(); }
      return n;
    });
  }"""


def month_aware_practices(script):
    """All practices follows the Overview's Period dropdown: its monthly columns come from the monthly figures of the month chosen."""
    if script.count(_PRACTICES_HEAD) != 1 or script.count("chgL: chg === null ?") != 1:
        raise AssertionError("the All practices script was not found as expected")
    script = script.replace(_PRACTICES_HEAD, _PRACTICES_HEAD + _PRACTICES_MONTH, 1)
    return script.replace("chgL: chg === null ?", "chgL: NOPREV ? '\u2013' : chg === null ?", 1)
