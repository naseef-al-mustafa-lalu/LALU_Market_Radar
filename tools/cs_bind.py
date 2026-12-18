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


def fix_cover_chart(tpl, script):
    """Finance: 'Covered each month' drew fixed 150px-per-100% bars in a fixed 180px box on a four-column grid: a month above 120% ran out of the box, a practice with fewer than four months since go-live left gaps,
    and a missing percentage printed 'null%'. The bars now scale to the highest month (at least 120%), the 100% line sits where 100% falls, the columns follow the number of months, and a missing month reads '-'."""
    for old, new in (("repeat(4, minmax(0, 1fr)); gap: 12px", "repeat(auto-fit, minmax(0, 1fr)); gap: 12px"),
                     ("bottom: 150px; border-top: 2px dashed #8A949E", "bottom: {{coverLine}}px; border-top: 2px dashed #8A949E"),
                     ("bottom: 154px; font-size: 11px", "bottom: {{coverLineLabel}}px; font-size: 11px")):
        n = tpl.count(old)
        if n != (2 if old.startswith("repeat(4") else 1):
            raise AssertionError("cover chart text not found as expected: " + old[:40])
        tpl = tpl.replace(old, new)
    old_h = "pct: m[1] + '%', h: Math.round(m[1] * 1.5)"
    new_h = "pct: (m[1] === null || m[1] === undefined ? '-' : m[1] + '%'), h: Math.round(Math.max(0, m[1] || 0) / coverMax * 130)"
    if script.count(old_h) != 1:
        raise AssertionError("cover chart script text not found once")
    script = script.replace(old_h, new_h)
    old_t = "v.coverTalk = 'fees from '"
    if script.count(old_t) != 1:
        raise AssertionError("cover talk text not found once")
    script = script.replace(old_t, "v.coverLine = Math.round(100 / coverMax * 130); v.coverLineLabel = v.coverLine + 4; " + old_t)
    old_m = "v.coverMonths = C.months.map("
    if script.count(old_m) != 1:
        raise AssertionError("cover months text not found once")
    script = script.replace(old_m, "var coverMax = Math.max(120, Math.max.apply(null, C.months.map(function (x) { return x[1] || 0; }))); " + old_m)
    return tpl, script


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


def expansion_page(conversion_tpl, html, script, main_script):
    """The Expansion page: the page chrome of the Conversion page (its header, which Atlas hides when the dashboard is embedded), the page's own template and its logic with
    the sorting helpers the other pages carry."""
    head = conversion_tpl[:conversion_tpl.index("<main")]
    i, j = main_script.index("function __sv"), main_script.index("class Component")
    if "/*SORT_HELPERS*/" not in script:
        raise AssertionError("Expansion.js has no helper marker")
    return {"title": "Expansion", "tpl": head + html + "</div>\n", "css": "\nbody{margin:0;background:#EEF2F6}\na{color:#1F4FB8}a:hover{color:#163A87}\n", "script": script.replace("/*SORT_HELPERS*/", main_script[i:j]), "props": {}}


_ACCOUNT_AFTER = '</template>\n</section>\n<template data-sc="if" value="{{isSub}}"'
_ACCOUNT_SECTION = """</template>
</section>
<template data-sc="if" value="{{hasExpansion}}"><section aria-label="Expansion" style="background: #FFFFFF; border: 1px solid #E3E8EF; border-radius: 14px; box-shadow: 0 1px 2px rgba(16,24,40,.05), 0 1px 3px rgba(16,24,40,.04); padding: 14px 20px; display: flex; flex-direction: column; gap: 12px">
<div style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px 16px">
<div style="display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px"><h2 style="margin: 0; font-family: Montserrat, Inter, system-ui, 'Segoe UI', sans-serif; font-size: 18px">Expansion</h2><span title="{{exVerdictTip}}" style="display: inline-flex; align-items: center; min-height: 24px; padding: 2px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; background: {{exVerdictBg}}; color: {{exVerdictFg}}">{{exVerdict}}</span></div>
<span style="font-size: 12px; color: #5B6678">{{exMeta}} <a href="{{exHref}}" style="font-weight: 600; text-decoration: none">Open on Expansion &rarr;</a></span>
</div>
<div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 12px">
<template data-sc="for" list="{{exPanels}}" as="p" hint-placeholder-count="2"><div style="border: {{p.border}}; background: {{p.bg}}; border-radius: 10px; padding: 10px 14px; display: flex; flex-direction: column; gap: 6px; min-width: 0">
<div style="display: flex; justify-content: space-between; align-items: center; gap: 8px"><span style="font-size: 12px; font-weight: 600; color: #475467">{{p.title}}</span><span style="display: inline-flex; align-items: center; height: 20px; padding: 0 8px; border-radius: 999px; font-size: 11px; font-weight: 600; white-space: nowrap; background: {{p.pillBg}}; color: {{p.pillFg}}">{{p.pill}}</span></div>
<div style="display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 10px; min-width: 0"><span style="font-family: Montserrat, Inter, system-ui, 'Segoe UI', sans-serif; font-size: 20px; font-weight: 700; line-height: 1.2; color: {{p.bigColor}}">{{p.big}}</span><span style="font-size: 12px; color: #5B6678">{{p.line}}</span></div>
<div style="position: relative; height: 6px; margin-bottom: 14px; border-radius: 3px; background: #EEF2F6"><div style="height: 6px; width: {{p.fill}}%; border-radius: 3px; background: {{p.fillColor}}"></div><template data-sc="for" list="{{p.marks}}" as="k" hint-placeholder-count="2"><div style="position: absolute; top: -3px; left: {{k.left}}%; width: 1px; height: 12px; background: #8A949E"></div><span style="position: absolute; top: 10px; left: {{k.left}}%; transform: translateX(-50%); font-size: 10px; color: #5B6678; white-space: nowrap">{{k.label}}</span></template></div>
</div></template>
</div>
</section></template>
""" + '<template data-sc="if" value="{{isSub}}"'
_ACCOUNT_SCRIPT_AT = "if (k === 'all' || k === 'sar') { var dn ="
_ACCOUNT_SCRIPT = r"""v.hasExpansion = false;
  if ((k === 'all' || k === 'sar') && P.expansion) {
    var exX = P.expansion, EXS = (CSS_.expand || {}), off1 = Number(EXS.off1) || 150, off2 = Number(EXS.off2) >= 100 && Number(EXS.off2) < off1 ? Number(EXS.off2) : 125, fee = exX.fee || null, exFd = function (s) { if (!s) return ''; var q = String(s).slice(0, 10).split('-'), m = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']; return Number(q[2]) + ' ' + m[Number(q[1]) - 1] + ' ' + q[0]; };
    var exN = function (x) { return Math.round(x).toLocaleString('en-GB'); }, exGbp = function (x) { return '\u00a3' + exN(x); }, GREY = ['#EEF2F6', '#3D4752'], GREEN = ['#E3F4EE', '#0F5B45'], AMBER = ['#FBE7D5', '#8A3B00'], RED = ['#FBE3E1', '#8F1D1A'];
    var dRate = function (r) { return r && r > 0 ? [Number(r), false] : [k === 'sar' ? 0.05 : 0.08, true]; };   // the practice's own monthly rate, else the default (5p SAR only, 8p All reports), marked as such
    var pumOf = function (up, r) { var q = dRate(r); return [up ? Math.round(up / (q[0] * 12)) : null, q[1]]; };
    var listRate = exX.rate || (exX.arr && exX.base ? exX.arr / exX.base / 12 : null);   // data built before the engine carried these: derived here from the contract figures
    if (exX.status === 'due' && exX.uplift && (exX.pumUp === undefined || exX.pumUp === null)) { var lq = pumOf(exX.uplift, listRate); exX = Object.assign({}, exX, { pumUp: lq[0], rateDefault: lq[1] }); }
    if (!fee && P.cover && P.cover.since !== null && P.cover.since !== undefined) {
      var cvT = P.cover.since >= off1 ? 1 : P.cover.since >= off2 ? 2 : P.cover.since >= 100 ? 3 : null, cvU = cvT ? Number(EXS['up' + cvT]) || 0 : 0, cvUp = cvT && P.acv ? Math.round(P.acv * cvU / 100) : 0;
      var cvRate = P.acv && (exX.now || exX.base) ? P.acv / 12 / (exX.now || exX.base) : null, cq = pumOf(cvUp, cvRate);
      fee = { since: P.cover.since, fees: P.cover.sinceFees, cost: P.cover.sinceCost, off1: off1, off2: off2, tier: cvT, upPct: cvU, uplift: cvUp, pumUp: cq[0], rateDefault: cq[1] };
    }
    if (k === 'sar') fee = null;   // Fee offset is for All reports only: a SAR only practice gets the upgrade panel instead
    var upOut = 0, upTot = 0, upN = 0, upDiff = null, upOpp = false;
    if (k === 'sar') {
      var othL = (P.oth || []).slice(-12), totL = (P.tot || []).slice(-12), sum12 = function (a, x) { return a + (x || 0); };
      upOut = othL.reduce(sum12, 0); upTot = totL.reduce(sum12, 0); upN = othL.length;
      upDiff = P.subAll !== null && P.subAll !== undefined && P.subSar !== null && P.subSar !== undefined ? P.subAll - P.subSar : null; upOpp = upOut > 0 && upDiff > 0;
    }
    var opps = [];
    if (exX.status === 'due' && exX.uplift) opps.push({ type: 'list size growth', up: exX.uplift, pum: exX.pumUp, dflt: exX.rateDefault });
    if (fee && fee.tier && fee.uplift) opps.push({ type: 'fee offset', up: fee.uplift, pum: fee.pumUp, dflt: fee.rateDefault });
    if (upOpp) opps.push({ type: 'upgrade to All reports', up: upDiff * 12, pum: null, dflt: false });   // an upgrade adds no patients, so no PuM equivalent
    var listOpp = exX.status === 'due' && !!exX.uplift, feeOpp = !!(fee && fee.tier && fee.uplift);
    var tot = opps.reduce(function (a, o) { return a + o.up; }, 0), pum = opps.reduce(function (a, o) { return a + (o.pum || 0); }, 0), anyD = opps.some(function (o) { return o.dflt; });
    v.exVerdict = opps.length ? opps.length + (opps.length > 1 ? ' opportunities' : ' opportunity') + ' \u00b7 ' + opps.map(function (o) { return o.type; }).join(' + ') + ' \u00b7 +' + exGbp(tot) + ' a year' + (opps.some(function (o) { return o.pum !== null; }) ? ' (\u2248 ' + exN(pum) + ' PuM' + (anyD ? ', ' + (k === 'sar' ? '5p' : '8p') + ' default rate' : '') + ')' : '') : 'No expansion opportunity';
    v.exVerdictBg = opps.length ? GREEN[0] : GREY[0]; v.exVerdictFg = opps.length ? GREEN[1] : GREY[1];
    v.exVerdictTip = opps.length ? 'Extra ACV as patients under management: extra ACV / (the practice\u2019s monthly rate x 12); ' + (k === 'sar' ? '5p' : '8p') + ' where the practice has no rate' : 'No review is due and no fee offset group applies';
    var rate = exX.rate || (fee && fee.rate) || listRate || null;
    v.exMeta = (exX.arr ? exGbp(exX.arr) + ' a year \u00b7 ' : '') + (exX.base ? exN(exX.base) + ' signed \u00b7 ' : '') + (rate ? '\u00a3' + Number(rate).toFixed(2) + ' per patient a month \u00b7 ' : '');
    v.exHref = feeOpp && !listOpp ? 'ExpansionOffset.dc.html' : 'Expansion.dc.html';
    var mk = function (left, label) { return { left: Math.max(0, Math.min(100, left)), label: label }; };
    var panel = function (title, pill, pc, big, bigColor, line, fill, fillColor, marks, hl) { return { title: title, pill: pill, pillBg: pc[0], pillFg: pc[1], big: big, bigColor: bigColor, line: line, fill: Math.max(0, Math.min(100, fill)), fillColor: fillColor, marks: marks, border: hl ? '1.5px solid #2A9D8F' : '1px solid #E3E8EF', bg: hl ? '#F3FBF8' : '#FFFFFF' }; };
    var lp;
    if (!exX.base || !exX.now || exX.pct === null || exX.pct === undefined) lp = panel('List size growth', 'Can\u2019t assess', GREY, '\u2013', '#232A42', exX.base ? 'No NHS list size' : 'No contracted list size', 0, '#9AA3AE', [], false);
    else {
      var th = exX.pctLimit || 5, lo = exX.base * (1 - th * 2 / 100), hi = exX.base * (1 + th * 2 / 100), pos = function (x) { return (x - lo) / (hi - lo) * 100; };
      var st = exX.status === 'due' ? ['Review due', RED, '#C2410C'] : exX.status === 'waiting' ? ['Not yet: from ' + exFd(exX.from), AMBER, '#E8A33D'] : ['Not due', GREY, '#9AA3AE'];
      lp = panel('List size growth', st[0], st[1], (exX.pct > 0 ? '+' : exX.pct < 0 ? '\u2212' : '') + Math.abs(exX.pct) + '%', exX.pct >= th ? '#8A3B00' : '#232A42', exN(exX.now) + ' now vs ' + exN(exX.base) + ' signed', pos(exX.now), st[2], [mk(pos(exX.base), 'signed'), mk(pos(exX.base * (1 + th / 100)), '+' + th + '% review')], listOpp);
    }
    var fp;
    if (k === 'sar') {
      var lsz = exX.now || exX.base || P.patients || 0;
      fp = panel('Upgrade to All reports', upOut > 0 ? exN(upOut) + ' of ' + exN(upTot) + ' (' + Math.round(upOut / (upTot || 1) * 100) + '%) outside the plan, ' + upN + ' mo' : 'None outside the plan', upOpp ? GREEN : GREY, upDiff !== null ? '+' + exGbp(upDiff * 12) + ' a year' : '\u2013', '#232A42',
        'All reports ' + (P.subAll !== null && P.subAll !== undefined ? exGbp(P.subAll) : '\u2013') + ' vs SAR only ' + (P.subSar !== null && P.subSar !== undefined ? exGbp(P.subSar) : '\u2013') + ' a month' + (lsz ? ' at ' + exN(lsz) + ' patients' : ''),
        upTot ? upOut / upTot * 100 : 0, upOpp ? '#2A9D8F' : '#9AA3AE', [mk(0, '0%'), mk(50, '50%'), mk(100, '100%')], upOpp);   // the bar is the share of requests outside the plan
    } else if (!fee || fee.since === null || fee.since === undefined) fp = panel('Fee offset', 'Can\u2019t assess', GREY, '\u2013', '#232A42', 'No subscription cost to cover yet', 0, '#9AA3AE', [], false);
    else {
      var fhi = Math.max((fee.off1 || 150) + 10, fee.since + 5), fpos = function (x) { return x / fhi * 100; };
      fp = panel('Fee offset', fee.tier ? 'Priority ' + fee.tier + (fee.upPct ? ' \u00b7 +' + fee.upPct + '%' : '') : fee.since >= 100 ? 'Covered' : 'Below 100%', fee.tier ? GREEN : GREY, Math.round(fee.since) + '% covered', '#232A42', exGbp(fee.fees || 0) + ' fees vs ' + exGbp(fee.cost || 0) + ' since go-live', fpos(fee.since), fee.tier ? '#2A9D8F' : '#9AA3AE', [mk(fpos(100), '100%'), mk(fpos(fee.off2 || 125), (fee.off2 || 125) + '%'), mk(fpos(fee.off1 || 150), (fee.off1 || 150) + '%')], feeOpp);
    }
    v.exPanels = [lp, fp];
    v.hasExpansion = true;
  }
  if (k === 'all' || k === 'sar') { var dn ="""


def add_expansion_to_account(tpl, script):
    """The practice profile's Account & health tab: the contract size and expansion block (contracted size, size now, change, review status, contracted ARR)."""
    if tpl.count(_ACCOUNT_AFTER) != 1 or script.count(_ACCOUNT_SCRIPT_AT) != 1:
        raise AssertionError("the Account tab anchors were not found once")
    return tpl.replace(_ACCOUNT_AFTER, _ACCOUNT_SECTION, 1), script.replace(_ACCOUNT_SCRIPT_AT, _ACCOUNT_SCRIPT, 1)


_FEE_LABELS_OLD = ('<div style="display: grid; grid-template-columns: repeat({{tx.nMonths}}, minmax(0, 1fr)); gap: 8px"><template data-sc="for" list="{{feeBars}}" as="b" hint-placeholder-count="10">'
                   '<span style="font-size: 12px; text-align: center; color: #5B6678">{{b.label}}</span></template></div>\n')
_FEE_LABELS_NEW = ('<div style="display: grid; grid-template-columns: repeat({{tx.nMonths}}, minmax(0, 1fr)); gap: 8px; margin-top: -8px"><template data-sc="for" list="{{feeBars}}" as="b" hint-placeholder-count="10">'
                   '<div style="text-align: center; line-height: 1.3"><div style="font-size: 12px; color: #5B6678">{{b.label}}</div><div style="font-size: 13px; font-weight: 700">{{b.v}}</div></div></template></div>\n'
                   '<div style="display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 12px; color: #5B6678"><span style="display: inline-flex; align-items: center; gap: 6px">'
                   '<span style="width: 12px; height: 12px; border-radius: 3px; background: #1F4FB8"></span>Fee-paying share of reports (number under each month)</span></div>\n')
_FEE_VALUE_OLD = '<span style="font-size: 11px; text-align: center; font-weight: 600">{{b.v}}</span><div style="height: {{b.h}}px; background: {{b.color}}; border-radius: 4px 4px 0 0"></div>'
_FEE_VALUE_NEW = '<div style="height: {{b.h}}px; background: {{b.color}}; border-radius: 4px 4px 0 0"></div>'
_FEE_PLOT_OLD = '<div style="position: relative"><div role="img" aria-label="Fee-paying share by month against'
_FEE_PLOT_NEW = '<div style="position: relative; padding-top: 16px"><div role="img" aria-label="Fee-paying share by month against'
_COMBO_LABELS_OLD = '<div style="display: grid; grid-template-columns: repeat({{tx.nMonths}}, minmax(0, 1fr))"><template data-sc="for" list="{{comboBars}}" as="b" hint-placeholder-count="10"><div style="text-align: center; line-height: 1.3">'
_COMBO_LABELS_NEW = '<div style="display: grid; grid-template-columns: repeat({{tx.nMonths}}, minmax(0, 1fr)); margin-top: -8px"><template data-sc="for" list="{{comboBars}}" as="b" hint-placeholder-count="10"><div style="text-align: center; line-height: 1.3">'
PROFILE_CHART_FIXES = [(_FEE_LABELS_OLD, _FEE_LABELS_NEW), (_FEE_VALUE_OLD, _FEE_VALUE_NEW), (_FEE_PLOT_OLD, _FEE_PLOT_NEW), (_COMBO_LABELS_OLD, _COMBO_LABELS_NEW)]


_FEE_SCALE_OLD = "v.feeBars = bars(P.fee, 100, 160, function (x) { return x + '%'; }, '#7F9BD8', '#1F4FB8'); v.minLine = Math.round((CSS_.minShare || 60) / 100 * 160) + 24;"
_FEE_SCALE_NEW = ("var feeTop = Math.min(100, Math.ceil((Math.max.apply(null, P.fee.concat([CSS_.minShare || 60])) + 5) / 10) * 10);\n"
                  "  v.feeBars = bars(P.fee, feeTop, 160, function (x) { return x + '%'; }, '#7F9BD8', '#1F4FB8'); v.minLine = Math.round((CSS_.minShare || 60) / feeTop * 160) + 24;")


def fee_chart_scale(pages):
    """Fee-paying share by month: the bars scale to the data and the minimum line (rounded up to the next ten, at most 100%), so a practice at 40 to 60% does not get a half-empty chart."""
    for name in ("Portfolio", "ReportMix"):
        s = pages[name]["script"]
        if s.count(_FEE_SCALE_OLD) != 1:
            raise AssertionError("the fee chart scale was not found once in " + name)
        pages[name]["script"] = s.replace(_FEE_SCALE_OLD, _FEE_SCALE_NEW)


_CHART_ROW_OPEN_OLD = '<section style="display: flex; flex-wrap: wrap; gap: 16px"><template data-sc="if" value="{{isFreeOrPayg}}"'
_CHART_ROW_OPEN_NEW = '<section style="display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px"><div style="grid-column: span 3; display: flex; flex-wrap: wrap; gap: 16px; min-width: 0"><template data-sc="if" value="{{isFreeOrPayg}}"'
_REJ_OLD = '</template><div style="background: #FFFFFF; border: 1px solid #E3E8EF; border-radius: 14px; box-shadow: 0 1px 2px rgba(16,24,40,.05), 0 1px 3px rgba(16,24,40,.04); padding: 20px; display: flex; flex-direction: column; gap: 14px; min-width: 0; flex: 1 1 320px"><div style="display: flex; align-items: center; gap: 10px"><h2 style="margin: 0; font-family: Montserrat, Inter, system-ui, \'Segoe UI\', sans-serif; font-size: 18px">Rejections by reason'
_REJ_NEW = _REJ_OLD.replace('</template><div style=', '</template></div><div style=', 1).replace('min-width: 0; flex: 1 1 320px', 'min-width: 0; grid-column: 4', 1)


def chart_row_columns(pages):
    """Portfolio's chart row sits on the same four columns as the tiles above it: the charts share the first three, Rejections by reason is exactly the fourth column."""
    t = pages["Portfolio"]["tpl"]
    if t.count(_CHART_ROW_OPEN_OLD) != 1 or t.count(_REJ_OLD) != 1:
        raise AssertionError("the Portfolio chart row was not found once")
    pages["Portfolio"]["tpl"] = t.replace(_CHART_ROW_OPEN_OLD, _CHART_ROW_OPEN_NEW, 1).replace(_REJ_OLD, _REJ_NEW, 1)


_SNAP_HEAD_OLD = 'Internal \u00b7 Today</span></div></div><template data-sc="for" list="{{snapshot}}" as="s" hint-placeholder-count="6"><div style="display: flex; justify-content: space-between; gap: 12px; font-size: 14px; padding: 7px 0; border-bottom: 1px solid #EEF2F6">'
_SNAP_HEAD_NEW = 'Internal \u00b7 Today</span></div><a href="Account.dc.html" style="font-size: 13px; font-weight: 600; white-space: nowrap">Open Account &amp; health</a></div><template data-sc="for" list="{{snapshot}}" as="s" hint-placeholder-count="6"><div style="display: flex; justify-content: space-between; gap: 12px; font-size: 13px; padding: 4px 0; border-bottom: 1px solid #EEF2F6">'
_SNAP_LINK_OLD = '<a href="Account.dc.html" style="font-size: 14px; font-weight: 600; padding: 8px 0; align-self: flex-start">Open Account &amp; health</a><p style="margin: 0; font-size: 12px; color: #5B6678">Not included'
_SNAP_LINK_NEW = '<p style="margin: 0; font-size: 12px; color: #5B6678">Not included'


def compact_snapshot(pages):
    """Account snapshot: tighter rows, and the link to Account & health at the top right, so the tile (and Report types beside it) is shorter."""
    t = pages["Portfolio"]["tpl"]
    if t.count(_SNAP_HEAD_OLD) != 1 or t.count(_SNAP_LINK_OLD) != 1:
        raise AssertionError("the Account snapshot tile was not found once")
    pages["Portfolio"]["tpl"] = t.replace(_SNAP_HEAD_OLD, _SNAP_HEAD_NEW, 1).replace(_SNAP_LINK_OLD, _SNAP_LINK_NEW, 1)


_TYPES_SCRIPT_OLD = "n: P.octTypes[x], w: (P.octTypes[x] / tm * 100) + '%' }; });"
_TYPES_SCRIPT_NEW = ("n: P.octTypes[x], w: (P.octTypes[x] / tm * 100) + '%', c: dash(P.octCompTypes, x), r: dash(P.octRejTypes, x) }; });\n"
                     "  function dash(o, x) { return o && o[x] != null ? o[x] : String.fromCharCode(8211); }")
_TYPES_TPL_OLD = ('<template data-sc="for" list="{{typeBars}}" as="t" hint-placeholder-count="7"><div style="display: grid; grid-template-columns: 190px minmax(0, 1fr) 36px; align-items: center; gap: 10px; font-size: 14px"><span>{{t.label}}</span>'
                  '<div style="height: 14px; background: #EEF2F6; border-radius: 4px; overflow: hidden"><div style="height: 14px; width: {{t.w}}; background: #1F4FB8"></div></div><span style="text-align: right; font-weight: 600">{{t.n}}</span></div></template>')
_TYPES_COLS = "grid-template-columns: 150px minmax(40px, 1fr) 72px 76px 68px; align-items: center; gap: 10px"
_TYPES_TPL_NEW = ('<div style="display: grid; ' + _TYPES_COLS + '; font-size: 12px; color: #5B6678"><span>Report type</span><span></span><span style="text-align: right">Submitted</span><span style="text-align: right">Completed</span><span style="text-align: right">Rejected</span></div>'
                  '<template data-sc="for" list="{{typeBars}}" as="t" hint-placeholder-count="7"><div style="display: grid; ' + _TYPES_COLS + '; font-size: 14px"><span>{{t.label}}</span>'
                  '<div style="height: 14px; background: #EEF2F6; border-radius: 4px; overflow: hidden"><div style="height: 14px; width: {{t.w}}; background: #1F4FB8"></div></div>'
                  '<span style="text-align: right; font-weight: 600">{{t.n}}</span><span style="text-align: right">{{t.c}}</span><span style="text-align: right">{{t.r}}</span></div></template>')


def report_type_columns(pages):
    """Portfolio's Report types tile: a header row and four counts per type (submitted, completed, rejected) beside the bar."""
    pg = pages["Portfolio"]
    if pg["script"].count(_TYPES_SCRIPT_OLD) != 1 or pg["tpl"].count(_TYPES_TPL_OLD) != 1:
        raise AssertionError("the Report types tile was not found once")
    pg["script"] = pg["script"].replace(_TYPES_SCRIPT_OLD, _TYPES_SCRIPT_NEW, 1)
    pg["tpl"] = pg["tpl"].replace(_TYPES_TPL_OLD, _TYPES_TPL_NEW, 1)


_TASKS_TILE = (
    '<div style="background: #FFFFFF; border: 1px solid #E3E8EF; border-radius: 14px; box-shadow: 0 1px 2px rgba(16,24,40,.05), 0 1px 3px rgba(16,24,40,.04); padding: 20px; display: flex; flex-direction: column; gap: 12px; min-width: 0; grid-column: {{taskCol}}">'
    '<div style="display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap"><h2 style="margin: 0; font-family: Montserrat, Inter, system-ui, \'Segoe UI\', sans-serif; font-size: 18px">Tasks</h2>'
    '<div role="group" aria-label="Which tasks" style="display: inline-flex; gap: 4px"><template data-sc="for" list="{{taskTabs}}" as="tb" hint-placeholder-count="2">'
    '<button type="button" onClick="{{tb.on}}" aria-pressed="{{tb.pressed}}" style="min-height: 28px; padding: 0 10px; border: 1px solid {{tb.bd}}; border-radius: 999px; background: {{tb.bg}}; color: {{tb.fg}}; font: inherit; font-size: 12px; font-weight: 600; cursor: pointer">{{tb.label}}</button></template></div></div>'
    '<template data-sc="if" value="{{hasTasks}}" hint-placeholder-val="{{ true }}"><div style="position: relative; flex: 1 1 auto; min-height: 232px"><div style="position: absolute; inset: 0; display: flex; flex-direction: column; overflow-y: auto; overscroll-behavior: contain">'
    '<template data-sc="for" list="{{taskRows}}" as="t" hint-placeholder-count="4"><div style="display: flex; flex-direction: column; gap: 2px; padding: 7px 0; border-bottom: 1px solid #EEF2F6">'
    '<div style="display: flex; justify-content: space-between; gap: 8px; font-size: 13px; font-weight: 600"><span style="min-width: 0"><a href="#" onClick="{{t.open}}" title="Open this task in Atlas \u203a Tasks" style="display: {{t.linkDisp}}; color: inherit; text-decoration: none">{{t.title}}</a><span style="display: {{t.textDisp}}">{{t.title}}</span> <a href="{{t.hs}}" target="_blank" rel="noopener" style="display: {{t.hsDisp}}; font-size: 11px; font-weight: 600; white-space: nowrap">HubSpot &nearr;</a></span><span style="white-space: nowrap; color: {{t.dueColor}}">{{t.due}}</span></div>'
    '<div style="font-size: 12px; color: #5B6678">{{t.sub}}</div></div></template></div></div></template>'
    '<template data-sc="if" value="{{noTasks}}" hint-placeholder-val="{{ false }}"><p style="margin: 0; font-size: 13px; color: #6B7689">{{taskEmpty}}</p></template>'
    '<span style="font-size: 12px; color: #6B7689">{{taskNote}}</span></div>')

_TASKS_SCRIPT = r"""

var __pv2 = Component.prototype.renderVals;
Component.prototype.renderVals = function () {
  var v = __pv2.call(this), P = PROFILES[this.state.key] || {}, self_ = this, all = !!this.state.taskAll, tk = P.tasks || [], open = tk.filter(function (t) { return t.x; });
  var MN = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'], today = new Date().toISOString().slice(0, 10);
  function day(d) { return d ? (+d.slice(8, 10)) + ' ' + MN[+d.slice(5, 7) - 1] : 'No due date'; }
  var shown = all ? tk : open;
  v.chartSpan = v.isAll ? 2 : 4; v.rejCol = v.isAll ? '3' : '1 / span 2'; v.taskCol = v.isAll ? '4' : '3 / span 2';
  v.taskTabs = [[false, 'Open (' + open.length + ')'], [true, 'All (' + tk.length + ')']].map(function (x) { var on = all === x[0]; return { label: x[1], pressed: on ? 'true' : 'false', bg: on ? '#1F4FB8' : '#FFFFFF', fg: on ? '#FFFFFF' : '#3D4752', bd: on ? '#1F4FB8' : '#CBD3DE', on: function () { self_.setState({ taskAll: x[0] }); } }; });
  v.taskRows = shown.map(function (t) { var late = t.x && t.d && t.d < today; return { title: t.t, open: function (e) { if (e && e.preventDefault) e.preventDefault(); if (t.i && window.__csOpenTask) window.__csOpenTask(t.i); }, linkDisp: t.i ? 'inline' : 'none', textDisp: t.i ? 'none' : 'inline', hs: t.u || '', hsDisp: t.u ? 'inline' : 'none', due: t.x ? day(t.d) : 'Done', dueColor: late ? '#C2410C' : '#5B6678', sub: [t.o, t.s, t.p && t.p !== 'None' ? t.p + ' priority' : '', t.c ? 'Contact: ' + t.c + (t.cs === 'notes' ? ' (from task notes)' : '') : ''].filter(Boolean).join(' \u00b7 ') }; });
  v.hasTasks = shown.length > 0; v.noTasks = !v.hasTasks;
  v.taskEmpty = tk.length ? 'No open tasks for this practice.' : 'No CS tasks are linked to this practice.';
  v.taskNote = 'Customer Success tasks linked in HubSpot to this practice\u2019s company, service, deal or contact.';
  return v;
};
"""

_ROW_SPAN_OLD = '<div style="grid-column: span 3; display: flex; flex-wrap: wrap; gap: 16px; min-width: 0">'
_ROW_SPAN_NEW = '<div style="grid-column: span {{chartSpan}}; display: flex; flex-wrap: wrap; gap: 16px; min-width: 0">'
_REJ_TAIL_OLD = '{{rejYtd}}</div></div></section>'


def practice_tasks_tile(pages):
    """Portfolio chart row: on the All reports layout the monthly chart takes two columns, Rejections by reason the third and a Tasks tile (open or all, on a toggle) the fourth; the other plans
    keep their charts on a full row with Rejections and Tasks beneath it, half a row each."""
    pg = pages["Portfolio"]
    t = pg["tpl"]
    if t.count(_ROW_SPAN_OLD) != 1 or t.count("min-width: 0; grid-column: 4") != 1 or t.count(_REJ_TAIL_OLD) != 1:
        raise AssertionError("the Portfolio chart row was not found once")
    t = t.replace(_ROW_SPAN_OLD, _ROW_SPAN_NEW, 1).replace("min-width: 0; grid-column: 4", "min-width: 0; grid-column: {{rejCol}}", 1)
    pg["tpl"] = t.replace(_REJ_TAIL_OLD, _REJ_TAIL_OLD[:-len("</section>")] + _TASKS_TILE + "</section>", 1)
    pg["script"] = pg["script"].rstrip("\n") + _TASKS_SCRIPT


_USAGE_A_OLD = "(P.usage || '').replace(' contract', '')"
_USAGE_A_NEW = "(P.usage === 'Adering to contact' ? 'Adhering to contract' : (P.usage || '').replace(' contract', ''))"
_USAGE_B_OLD = "v: P.usage || 'Not set'"
_USAGE_B_NEW = "v: P.usage === 'Adering to contact' ? 'Adhering to contract' : (P.usage || 'Not set')"


def usage_label(pages):
    """HubSpot's Freemium Usage option is spelled 'Adering to contact'; the profile pages show it as 'Adhering to contract' (the sync still matches the HubSpot spelling)."""
    for name in ("Portfolio", "Account"):
        s = pages[name]["script"]
        if _USAGE_A_OLD not in s and _USAGE_B_OLD not in s:
            raise AssertionError("no Freemium usage text found in " + name)
        pages[name]["script"] = s.replace(_USAGE_A_OLD, _USAGE_A_NEW).replace(_USAGE_B_OLD, _USAGE_B_NEW)


_BAR_OPEN = '<div class="cs-bar" role="group" aria-label="Filters">'
_BAR_CLOSE = '<option>Previous month</option></select></label>\n</div>'
_DATA_TAB = "tData: this.state.tab === 'data',"


def hide_period_on_data_quality(pages):
    """The Overview's Data quality tab is a snapshot of every record, so the Period and comparison bar is not shown there."""
    m = pages["Main"]
    t, sc = m["tpl"], m["script"]
    if t.count(_BAR_OPEN) != 1 or t.count(_BAR_CLOSE) != 1 or sc.count(_DATA_TAB) != 1:
        raise AssertionError("the Overview period bar was not found once")
    m["tpl"] = t.replace(_BAR_OPEN, '<template data-sc="if" value="{{notData}}" hint-placeholder-val="{{ true }}">' + _BAR_OPEN, 1).replace(_BAR_CLOSE, _BAR_CLOSE + "</template>", 1)
    m["script"] = sc.replace(_DATA_TAB, _DATA_TAB + " notData: this.state.tab !== 'data',", 1)


def fix_profile_charts(tpl):
    """Reports and time saved by month, and Fee-paying share by month, sit side by side: both put the month and its figure tight under the axis, then a legend, so the text under the two charts lines
    up (the fee chart's values move from above the bars to under the months, and its plot gets the same height as the other)."""
    if any(tpl.count(o) != 1 for o, _ in PROFILE_CHART_FIXES):
        return tpl   # a page without these charts (or with one of them only) is left alone
    for o, n in PROFILE_CHART_FIXES:
        tpl = tpl.replace(o, n, 1)
    return tpl


_PROFILE_PERIOD = re.compile(r'(<select id="pf-period") (style="[^"]*")><option>\{\{tx\.period\}\}</option></select>')
_PROFILE_HELPER = """var MON = CSM.monthShort || [];
var CSM_LATEST = CSM, PSEL = MON.length - 1;
var PMN = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
function pLabel(ym) { return PMN[+ym.slice(5, 7) - 1] + ' ' + ym.slice(0, 4); }
function pSync(P) {
  var n = (P.tot || []).length, ms = CSM_LATEST.months || [], i = ms.indexOf(window.CS && window.CS.month);
  if (i < 1 || i >= n) i = n - 1;
  PSEL = i; CSM = CSM_LATEST;
  var bm = (P.byM || [])[i]; if (bm) { for (var k in bm) P[k] = bm[k]; }   // the month's own report types, rejection reasons, fees and turnaround spread
  if (i !== n - 1 && ms[i]) { var m = +ms[i].slice(5, 7); CSM = Object.assign({}, CSM_LATEST, { monthName: PMN[m - 1], monthLabel: pLabel(ms[i]), prevName: PMN[(m + 10) % 12], prevShort: MON[i - 1] }); }
  return i;
}
function pOpts(n) { var ms = CSM_LATEST.months || [], out = []; for (var i = Math.min(n, ms.length) - 1; i >= 1; i--) out.push({ v: ms[i], l: pLabel(ms[i]) }); return out; }"""
PROFILE_PERIOD_PAIRS = [
    ("var MON = CSM.monthShort || [];", _PROFILE_HELPER),
    ("var v = headVals(this);", "var v = headVals(this); pSync(P);"),
    ("var o = (P.tot || []).length - 1", "var o = PSEL"),
    ("sh = CSM.monthShort || [];\n  v.tx = {", "sh = CSM_LATEST.monthShort || [], self_ = this;\n  v.periodOpts = pOpts((P.tot || []).length); v.selectedPeriod = (CSM_LATEST.months || [])[PSEL] || '';\n  v.onPeriod = function (e) { window.CS.month = e.target.value; self_.setState({ month: e.target.value }); };\n  v.tx = { month: CSM.monthName || '', prev: CSM.prevName || '',"),
]


def month_aware_profiles(pages):
    """The Period dropdown on the practice pages (Portfolio, Report mix, Revenue and invoicing, Account) listed one month. It lists every month the practice's series cover that has a month before it
    (the comparison is the previous month) and moves the page's figures, wording and highlighted bar to the month chosen. The choice is the same one the Overview and All practices use (window.CS.month).
    Today's snapshot (health, sentiment, open deals, contract dates) stays as at the last sync."""
    for name in ("Portfolio", "ReportMix", "Finance", "Account"):
        s = pages[name]["script"]
        for old, new in PROFILE_PERIOD_PAIRS:
            if s.count(old) != 1:
                raise AssertionError("profile script text not found once in " + name + ": " + old[:50])
            s = s.replace(old, new)
        s = s.replace("i === (P.tot || []).length - 1 ?", "i === PSEL ?").replace("i === vals.length - 1 ? last : col", "i === PSEL ? last : col")
        pages[name]["script"] = s
        pages[name]["tpl"], n = _PROFILE_PERIOD.subn(lambda m: m.group(1) + ' value="{{selectedPeriod}}" onChange="{{onPeriod}}" ' + m.group(2) + '><template data-sc="for" list="{{periodOpts}}" as="o" hint-placeholder-count="10"><option value="{{o.v}}">{{o.l}}</option></template></select>', pages[name]["tpl"], count=1)
        if n != 1:
            raise AssertionError("the Period dropdown was not found on " + name)


# The design's wording named October and September in the text; it now names the month chosen and the one before it.
PROFILE_MONTH_TEXT = {
    "Portfolio": [("October at a glance", "{{tx.month}} at a glance"), ("in October, up from {{sep}} in September", "in {{tx.month}}, up from {{sep}} in {{tx.prev}}"),
                  ("in October ({{sep}} in September)", "in {{tx.month}} ({{sep}} in {{tx.prev}})"), ("in October, {{diffText}} September", "in {{tx.month}}, {{diffText}} {{tx.prev}}"),
                  ("({{feeSep}}% in September)", "({{feeSep}}% in {{tx.prev}})")],
    "ReportMix": [("October turnaround spread", "{{tx.month}} turnaround spread")],
}


def month_names_in_text(pages):
    for name, pairs in PROFILE_MONTH_TEXT.items():
        t = pages[name]["tpl"]
        for old, new in pairs:
            if old not in t:
                raise AssertionError("profile text not found in " + name + ": " + old)
            t = t.replace(old, new)
        pages[name]["tpl"] = t


_FIN_TILES = re.compile(r'<section aria-label="Headline figures".*?</section>\n', re.S)
_FIN_COVER = '<template data-sc="if" value="{{isAll}}" hint-placeholder-val="{{ false }}"><section aria-label="Report fees vs subscription"'


def finance_tiles_first(tpl):
    """Revenue and invoicing: the headline tiles sit directly under the filters, above the charts, as on the other pages."""
    m = _FIN_TILES.search(tpl)
    if not m or tpl.count(_FIN_COVER) != 1 or tpl.index(_FIN_COVER) > m.start():
        raise AssertionError("the Revenue and invoicing layout was not found as expected")
    tpl = tpl[:m.start()] + tpl[m.end():]
    return tpl.replace(_FIN_COVER, m.group(0) + _FIN_COVER, 1)


_SEGS_GRID = '<template data-sc="if" value="{{k.hasSegs}}" hint-placeholder-val="{{ false }}"><div style="display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px">'


def segs_columns(tpl):
    """A tile's breakdown row had three columns (Healthy, Neutral, At-Risk). The pilot tile shows four health statuses, so the column count comes from the tile."""
    if tpl.count(_SEGS_GRID) < 1:
        raise AssertionError("the tile breakdown row was not found")
    tpl = tpl.replace(_SEGS_GRID, _SEGS_GRID.replace("repeat(3, minmax(0, 1fr))", "repeat(auto-fit, minmax(84px, 1fr))"))   # five CSM sentiment boxes wrap onto a second row instead of clipping
    old = 'display: inline-flex; align-items: center; gap: 5px; font-size: 12px; font-weight: 600; color: {{g.fg}}"><span style="width: 8px; height: 8px; border-radius: 999px; background: {{g.dot}}"></span>{{g.l}}'
    if tpl.count(old) != 1:
        raise AssertionError("the tile breakdown label was not found once")
    return tpl.replace(old, 'display: flex; align-items: center; gap: 5px; font-size: 12px; font-weight: 600; line-height: 1.2; overflow-wrap: anywhere; color: {{g.fg}}"><span style="flex: none; width: 8px; height: 8px; border-radius: 999px; background: {{g.dot}}"></span>{{g.l}}')


_SHADOW = "box-shadow: 0 1px 2px rgba(16,24,40,.05), 0 1px 3px rgba(16,24,40,.04)"
_LINK = 'style="color: inherit; text-decoration: underline; text-decoration-color: #9DB4E8; text-underline-offset: 3px"'


def _health_card(title, sub, rows):
    return ('<div style="min-width: 0; background: #FFFFFF; border: 1px solid #E3E8EF; border-radius: 14px; ' + _SHADOW + '; padding: 20px; display: flex; flex-direction: column; gap: 14px">\n'
            '<div style="display: flex; flex-direction: column; gap: 4px"><h2 style="margin: 0; font-family: Montserrat, Inter, system-ui, \'Segoe UI\', sans-serif; font-size: 18px">' + title + '</h2>'
            + ('<span style="font-size: 12px; color: #6B7689">' + sub + '</span>' if sub else '') + '</div>\n'
            '<template data-sc="for" list="{{' + rows + '}}" as="m" hint-placeholder-count="5">\n'
            '<div style="display: grid; grid-template-columns: 150px minmax(0, 1fr) 40px; align-items: center; gap: 10px; font-size: 14px">\n'
            '<span><a href="Practices.dc.html" onClick="{{m.go}}" ' + _LINK + '>{{m.label}}</a></span>\n'
            '<div style="height: 14px; background: #EEF2F6; border-radius: 4px; overflow: hidden"><div style="height: 14px; width: {{m.w}}; background: {{m.color}}"></div></div>\n'
            '<span style="text-align: right; font-weight: 600">{{m.n}}</span>\n</div>\n</template>\n</div>')


HEALTH_CARDS = '<div style="flex: 1 1 100%; min-width: 0; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px">\n' + "\n".join([_health_card("Customer Health Score status", "{{tx.hsSub}}", "hsRows"), _health_card("Customer Health Score", "{{tx.scSub}}", "scoreRows"),
                          _health_card("CSM sentiment", "", "sentiment"), _health_card("Customer engagement", "", "engagement")]) + "\n</div>"
_HEALTH_END = '\n</template>\n</section>\n\n<template data-sc="if" value="{{tSummary}}"'


def customer_health_cards(tpl):
    """Customers & health: the Customer health widget had a stacked bar, a small column chart and two bar lists in one card. It is four cards of the same bar rows as Services by commercial model."""
    h = tpl.index(">Customer health</h2>")
    start = tpl.rindex('<div style="flex: 1 1 100%', 0, h)
    end = tpl.index(_HEALTH_END, h)
    return tpl[:start] + HEALTH_CARDS + tpl[end:]


def profile_glance_full_width(pages):
    """The 'at a glance' text on a practice's Portfolio page stopped at 1040px, short of its card; it also said 'of 10 months' whatever the number of months."""
    t = pages["Portfolio"]["tpl"]
    if t.count("; max-width: 1040px") != 4 or t.count("{{belowN}} of 10 months") != 1:
        raise AssertionError("the Portfolio at a glance text was not found as expected")
    pages["Portfolio"]["tpl"] = t.replace("; max-width: 1040px", "").replace("{{belowN}} of 10 months", "{{belowN}} of {{tx.nMonths}} months")


COVER_TPL_PAIRS = [
    ('<span style="font-size: 12px; color: #6B7689">All report fees go to the practice; Lalu keeps only the subscription</span></div>\n<div style="display: flex; flex-wrap: wrap; gap: 24px">',
     '<span style="font-size: 12px; color: #6B7689">All report fees go to the practice; Lalu keeps only the subscription</span></div>\n<template data-sc="if" value="{{hasCover}}" hint-placeholder-val="{{ true }}">\n<div style="display: flex; flex-wrap: wrap; gap: 24px">'),
    ('{{coverCalc}}</p></details>\n</section></template>',
     '{{coverCalc}}</p></details></template>\n<template data-sc="if" value="{{noCover}}" hint-placeholder-val="{{ false }}"><p style="margin: 0; background: #F5F8FE; border-radius: 10px; padding: 14px 16px; font-size: 14px; line-height: 1.55; color: #3D4752">{{coverNone}}</p></template>\n</section></template>'),
]
COVER_JS_PAIRS = [
    ("var C = P.cover; if (C) {", "var C = P.cover; v.hasCover = !!C; v.noCover = !C; if (C) {"),
    ("value: C.oct + '%'", "value: (C.mrr ? Math.round(net[o] / C.mrr * 100) : C.oct) + '%'"),
    ("} else { v.cover = []; v.coverMonths = []; v.coverTalk = ''; v.coverCalc = ''; }",
     "} else { v.cover = []; v.coverMonths = []; v.coverTalk = ''; v.coverCalc = ''; v.coverNone = /pilot/i.test(P.stage || '') ? 'This practice is in its 90-day pilot. The subscription starts when the pilot ends, so there is no subscription cost to compare report fees against yet.' : 'There is nothing to compare yet: this service has no contract start date or monthly subscription fee (MRR) in HubSpot.'; }"),
]


def cover_empty_state(tpl, script):
    """Revenue and invoicing, Report fees vs subscription: a practice with no contract start or monthly fee (in its pilot, ceased, no service) got a header and nothing under it. It now says why; the month
    tile follows the month chosen in the Period dropdown instead of always showing the latest month's share."""
    for old, new in COVER_TPL_PAIRS:
        if tpl.count(old) != 1:
            raise AssertionError("Report fees vs subscription layout not found: " + old[:50])
        tpl = tpl.replace(old, new)
    for old, new in COVER_JS_PAIRS:
        if script.count(old) != 1:
            raise AssertionError("Report fees vs subscription script not found: " + old[:50])
        script = script.replace(old, new)
    return tpl, script



YEARLY_PORTFOLIO = [
    ("tile('Gross revenue', gbp(P.gross[o], 2), (CSM.prevShort || '') + ' ' + gbp(P.gross[o - 1], 2) + ' (' + sgn(chg(P.gross[o], P.gross[o - 1])) + '%)'",
     "tile('Net revenue', gbp(P.gross[o] + P.credit[o], 2), (CSM.prevShort || '') + ' ' + gbp(P.gross[o - 1] + P.credit[o - 1], 2) + ' (' + sgn(chg(P.gross[o] + P.credit[o], P.gross[o - 1] + P.credit[o - 1])) + '%)'"),
    ("var feeO = P.fee[o], feeS = P.fee[o - 1], k = P.key;",
     "var feeO = P.fee[o], feeS = P.fee[o - 1], k = P.key;\n"
     "  var YMS = CSM.months || [], YRL = (YMS[o] || '').slice(0, 4);\n"
     "  var yS = function (a) { var t = 0; (a || []).forEach(function (v, j) { if (YMS[j] && YMS[j].slice(0, 4) === YRL && j <= o) t += (v || 0); }); return t; };\n"
     "  var yFeeN = yS(P.feeN), yFee = yFeeN ? Math.round(yS(P.feeYes) / yFeeN * 100) : null;\n"
     "  var yTxt = function (v) { return YRL ? ' \\u00b7 ' + YRL + ': ' + (typeof v === 'number' ? v.toLocaleString('en-GB') : v) : ''; };"),
    ("+ ' (' + sgn(chg(oct, sep)) + '%)'), tile('Completed'", "+ ' (' + sgn(chg(oct, sep)) + '%)' + yTxt(yS(P.tot))), tile('Completed'"),
    ("+ ' ' + P.comp[o - 1]), tile('In progress'", "+ ' ' + P.comp[o - 1] + yTxt(yS(P.comp))), tile('In progress'"),
    ("+ ' ' + P.rej[o - 1])];", "+ ' ' + P.rej[o - 1] + yTxt(yS(P.rej)))];"),
    ("+ '%)'), tile('Fee paying', feeO + '%', '' + (CSM.prevShort || '') + ' ' + feeS + '%'), tatT",
     "+ '%)' + yTxt('\\u00a3' + Math.floor(yS(P.gross) + yS(P.credit) + 0.5 + 1e-9).toLocaleString('en-GB'))), tile('Fee paying', feeO + '%', '' + (CSM.prevShort || '') + ' ' + feeS + '%' + (yFee === null ? '' : yTxt(yFee + '%'))), tatT"),
]


def yearly_portfolio(pages):
    """A practice's Total reports, Completed, Rejected, Gross revenue and Fee paying tiles also give the calendar year so far (January to the month chosen)."""
    s = pages["Portfolio"]["script"]
    for old, new in YEARLY_PORTFOLIO:
        if s.count(old) != 1:
            raise AssertionError("Portfolio script text not found once: " + old[:60])
        s = s.replace(old, new)
    pages["Portfolio"]["script"] = s


_YEAR_BLOCK = r"""
  // The calendar year of the month chosen, January to that month: reports, fee-paying reports and amount from the monthly figures of every practice.
  var YM = MOm.months || [], CURM = (window.CS && window.CS.month) || (window.CS && window.CS.meta || {}).month || '', YR = CURM.slice(0, 4), YSUM = {};
  YM.forEach(function (m) { if (m.slice(0, 4) !== YR || m > CURM) return; var p = (MOm.by[m] || {}).pm || {}; for (var c in p) { var x = p[c], t = YSUM[c] || (YSUM[c] = [0, 0, 0, 0]); t[0] += x[0]; t[1] += (x[5] || 0); t[2] += (x[6] !== undefined ? x[6] : x[3]); if (x[5] === undefined) t[3] = 1; } });
  PRACTICES = PRACTICES.map(function (r) { var t = YSUM[r.c]; return Object.assign({}, r, { yr: t ? t[0] : 0, yf: t && t[0] && !t[3] ? Math.round(t[1] / t[0] * 100) : undefined, ya: t ? Math.floor(t[2] + 0.5 + 1e-9) : 0 }); });"""

YEARLY_PRACTICES = [
    ("['a','Amount (' + (CSM.monthShort ? CSM.monthShort[CSM.monthShort.length - 1] : '') + ')','right'],",
     "['a','Net (' + (CSM.monthShort ? CSM.monthShort[CSM.monthShort.length - 1] : '') + ')','right'],['yr','Reports (' + YR + ')','right'],['yf','Fee paying (' + YR + ')','right'],['ya','Net (' + YR + ')','right'],"),
    ("aL: r.a ? '\\u00a3' + r.a.toLocaleString('en-GB') : '\\u2013',",
     "aL: r.a ? '\\u00a3' + r.a.toLocaleString('en-GB') : '\\u2013', yrL: (r.yr || 0).toLocaleString('en-GB'), yfL: r.yf === undefined ? '\\u2013' : r.yf + '%', yaL: r.ya ? '\\u00a3' + r.ya.toLocaleString('en-GB') : '\\u2013',"),
    ("'Open now', 'Amount (' + month + ')', 'Commercial model'", "'Open now', 'Net (' + month + ')', 'Reports (' + YR + ')', 'Fee paying % (' + YR + ')', 'Net (' + YR + ')', 'Commercial model'"),
    ("r.op, r.a, r.m, r.st", "r.op, r.a, r.yr, r.yf === undefined ? '' : r.yf, r.ya, r.m, r.st"),
]
_AL_CELL = '<td style="padding: 10px 12px; border-bottom: 1px solid #EEF2F6; text-align: right; font-variant-numeric: tabular-nums">{{r.aL}}</td>\n'


def yearly_practices(tpl, script):
    """All practices: the year so far (Reports, Fee paying, Amount) beside the month's columns, in the table and in the CSV."""
    if script.count(_PRACTICES_MONTH) != 1 or tpl.count(_AL_CELL) != 1:
        raise AssertionError("the All practices table was not found as expected (the month-aware step runs first)")
    script = script.replace(_PRACTICES_MONTH, _PRACTICES_MONTH + _YEAR_BLOCK, 1)
    cell = lambda k: _AL_CELL.replace("{{r.aL}}", "{{r." + k + "}}")   # noqa: E731
    tpl = tpl.replace(_AL_CELL, _AL_CELL + cell("yrL") + cell("yfL") + cell("yaL"), 1)
    for old, new in YEARLY_PRACTICES:
        if script.count(old) != 1:
            raise AssertionError("All practices script text not found once: " + old[:60])
        script = script.replace(old, new)
    return tpl, script


# the figure above each revenue bar is net; the bar's full height is gross with the credit notes marked in orange, so those chart titles say Net
GROSS_LABELS = [   # (page, part, old, new): every revenue figure that is still gross says so (owner rule); each text must be found exactly once
    ("Main", "tpl", '<span style="text-align: right">Amount</span></div>', '<span style="text-align: right">Gross amount</span></div>'),
    ("Main", "tpl", 'border-bottom: 1px solid #E3E8EF; text-align: right">Amount</th></tr>', 'border-bottom: 1px solid #E3E8EF; text-align: right">Gross amount</th></tr>'),
    ("Main", "script", '["rev", "Amount (" + selShort + ")", "right"]', '["rev", "Gross amount (" + selShort + ")", "right"]'),
    ("Finance", "script", "v.typeTitle = '' + (CSM.monthName || '') + ' revenue by report type';", "v.typeTitle = '' + (CSM.monthName || '') + ' gross revenue by report type';"),
    ("Finance", "script", "k === 'free' ? 'Fee revenue to Lalu by month' : k === 'payg' ? 'Report fees by month' : 'Revenue by month'", "k === 'free' ? 'Net fee revenue to Lalu by month' : k === 'payg' ? 'Net report fees by month' : 'Net revenue by month'"),
    # the Freemium 'Fees to Lalu' tile is net of credit notes (owner rule)
    ("Finance", "script", "tile('Fees to Lalu', gbp(P.gross[o], 2), (CSM.prevShort || '') + ' ' + gbp(P.gross[o - 1], 2) + ' (' + sgn(chg(P.gross[o], P.gross[o - 1])) + '%)')",
     "tile('Net fees to Lalu', gbp(P.gross[o] + P.credit[o], 2), (CSM.prevShort || '') + ' ' + gbp(P.gross[o - 1] + P.credit[o - 1], 2) + ' (' + sgn(chg(P.gross[o] + P.credit[o], P.gross[o - 1] + P.credit[o - 1])) + '%)')"),
]
_HIST = 'Merged/Closed (historic)'


def gross_labels(pages):
    for page, part, old, new in GROSS_LABELS:
        s = pages[page][part]
        if s.count(old) != 1:
            raise AssertionError(f"{page} {part}: text not found once: " + old[:70])
        pages[page][part] = s.replace(old, new)


def historic_label(pages):
    """A practice whose code matches a sales-portal company at Merged/Closed is labelled 'Merged/Closed (historic)' in All practices (beside its name) and on its profile (beside its code)."""
    t, s = pages["Practices"]["tpl"], pages["Practices"]["script"]
    a = '{{r.n}}</a></td>'
    b = "aL: r.a ? '\\u00a3' + r.a.toLocaleString('en-GB') : '\\u2013',"
    if t.count(a) != 1 or s.count(b) != 1:
        raise AssertionError("the All practices name cell was not found as expected")
    pages["Practices"]["tpl"] = t.replace(a, '{{r.n}}</a> <span style="display: {{r.histDisplay}}; font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 999px; background: #EEF2F6; color: #5B6678; white-space: nowrap">' + _HIST + '</span></td>')
    pages["Practices"]["script"] = s.replace(b, b + " histDisplay: r.hist ? 'inline-block' : 'none',")
    t, s = pages["Portfolio"]["tpl"], pages["Portfolio"]["script"]
    a = '{{code}}</span></h1>'
    b = "var feeO = P.fee[o], feeS = P.fee[o - 1], k = P.key;"
    if t.count(a) != 1 or s.count(b) != 1:
        raise AssertionError("the profile heading was not found as expected")
    pages["Portfolio"]["tpl"] = t.replace(a, '{{code}}</span> <span style="display: {{histDisplay}}; font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 999px; background: #EEF2F6; color: #5B6678; vertical-align: middle; white-space: nowrap">' + _HIST + '</span></h1>')
    pages["Portfolio"]["script"] = s.replace(b, b + "\n  v.histDisplay = P.hist ? 'inline-block' : 'none';")


NO_REPORTS = [   # (page, part, old, new): a practice with no reports says so; months with no reports are not "below the minimum"; no breach or review warning without a breach
    ("Portfolio", "script", "var below = P.fee.filter(function (f) { return f < (CSS_.minShare || 60); }).length;",
     "var below = P.fee.filter(function (f, j) { return P.tot[j] > 0 && f < (CSS_.minShare || 60); }).length, withRep = P.tot.filter(function (t) { return t > 0; }).length;"),
    ("ReportMix", "script", "var below = P.fee.filter(function (f) { return f < (CSS_.minShare || 60); }).length;",
     "var below = P.fee.filter(function (f, j) { return P.tot[j] > 0 && f < (CSS_.minShare || 60); }).length, withRep = P.tot.filter(function (t) { return t > 0; }).length;"),
    ("Account", "script", "var below = P.fee.filter(function (f) { return f < (CSS_.minShare || 60); }).length;",
     "var below = P.fee.filter(function (f, j) { return P.tot[j] > 0 && f < (CSS_.minShare || 60); }).length, withRep = P.tot.filter(function (t) { return t > 0; }).length;"),
    ("Portfolio", "script", "v.belowN = below;",
     "v.belowN = below; v.noReports = !oct; v.freeReports = k === 'free' && !!oct; v.paygReports = k === 'payg' && !!oct; v.allReports = k === 'all' && !!oct; v.sarReports = k === 'sar' && !!oct;"
     " v.upDown = oct === sep ? 'the same as' : (oct > sep ? 'up from' : 'down from'); v.noRepPrev = sep ? ', down from ' + sep + ' in ' + (CSM.prevName || CSM.prevShort || 'the month before') : ' and none in ' + (CSM.prevName || CSM.prevShort || 'the month before');"
     " v.feeVs = feeO < (CSS_.minShare || 60) ? 'below' : 'at or above'; v.belowTail = below ? ', and the share has been under the minimum in ' + below + ' of ' + withRep + ' months with reports' : ', and it has not been under the minimum in any of the ' + withRep + ' months with reports';"),
    ("Portfolio", "script", "v.belowText = 'Below the ' + (CSS_.minShare || 60) + '% minimum in ' + below + ' of ' + P.fee.length + ' months. If it is not resolved within ' + (CSS_.review || 8) + ' weeks a formal service review takes place.';",
     "v.belowText = !withRep ? 'No reports in the year to date, so the minimum does not apply.' : (!below ? 'Not below the ' + (CSS_.minShare || 60) + '% minimum in any of the ' + withRep + ' months with reports.' : 'Below the ' + (CSS_.minShare || 60) + '% minimum in ' + below + ' of ' + withRep + ' months with reports. If it is not resolved within ' + (CSS_.review || 8) + ' weeks a formal service review takes place.');"),
    ("ReportMix", "script", "v.feeNote = k === 'free' ? 'Below the ' + (CSS_.minShare || 60) + '% minimum in ' + below + ' of ' + P.fee.length + ' months. If it is not resolved within ' + (CSS_.review || 8) + ' weeks a formal service review takes place.'",
     "v.feeNote = k === 'free' ? (!withRep ? 'No reports in the year to date, so the minimum does not apply.' : (!below ? 'Not below the ' + (CSS_.minShare || 60) + '% minimum in any of the ' + withRep + ' months with reports.' : 'Below the ' + (CSS_.minShare || 60) + '% minimum in ' + below + ' of ' + withRep + ' months with reports. If it is not resolved within ' + (CSS_.review || 8) + ' weeks a formal service review takes place.'))"),
    ("Account", "script", "'Fee-paying ' + P.fee[o] + '% against the ' + (CSS_.minShare || 60) + '% minimum', 'Today', '#8A3B00'), tile('Months below the minimum', below + ' of ' + P.fee.length, CSRANGE, 'Year to date', '#8A3B00')",
     "(P.tot[o] ? 'Fee-paying ' + P.fee[o] + '% against the ' + (CSS_.minShare || 60) + '% minimum' : 'No reports in ' + (CSM.monthName || 'the month')), 'Today', below ? '#8A3B00' : '#232A42'), tile('Months below the minimum', below + ' of ' + withRep, CSRANGE + ' (months with reports)', 'Year to date', below ? '#8A3B00' : '#232A42')"),
    ("Account", "script", "{ label: 'Fee-paying share, ' + (CSM.monthName || '') + '', v: P.fee[o] + '%', c: '#8A3B00' }", "{ label: 'Fee-paying share, ' + (CSM.monthName || '') + '', v: P.tot[o] ? P.fee[o] + '%' : 'No reports', c: P.tot[o] && P.fee[o] < (CSS_.minShare || 60) ? '#8A3B00' : '#232A42' }"),
    ("Account", "script", "{ label: 'Months below the minimum', v: below + ' of ' + P.fee.length, c: '#8A3B00' }", "{ label: 'Months below the minimum', v: below + ' of ' + withRep + ' months with reports', c: below ? '#8A3B00' : '#232A42' }"),
    ("Account", "tpl", "A formal service review follows if a breach is not resolved within {{tx.review}} weeks (Settings).", "{{reviewNote}}"),
    ("Account", "script", "v.hasExpansion = false;", "v.hasExpansion = false; v.reviewNote = below ? 'A formal service review follows if a breach is not resolved within ' + (CSS_.review || 8) + ' weeks (Settings).' : (withRep ? 'No breach: not below the minimum in any month with reports.' : 'No reports yet, so no breach and no review.');"),
    # the at-a-glance paragraph
    ("Portfolio", "tpl", '<template data-sc="if" value="{{isFree}}" hint-placeholder-val="{{ false }}"><p style="margin: 0; font-size: 16px; line-height: 1.6">{{name}} sent <strong>{{oct}} reports</strong> through ReportSure in {{tx.month}}, up from {{sep}} in {{tx.prev}}.',
     '<template data-sc="if" value="{{noReports}}" hint-placeholder-val="{{ false }}"><p style="margin: 0; font-size: 16px; line-height: 1.6">{{name}} sent <strong>no reports</strong> through ReportSure in {{tx.month}}{{noRepPrev}}.</p></template>\n'
     '<template data-sc="if" value="{{freeReports}}" hint-placeholder-val="{{ false }}"><p style="margin: 0; font-size: 16px; line-height: 1.6">{{name}} sent <strong>{{oct}} reports</strong> through ReportSure in {{tx.month}}, {{upDown}} {{sep}} in {{tx.prev}}.'),
    ("Portfolio", "tpl", "Only <strong>{{feeOct}}%</strong> of its reports were fee paying, below the {{tx.minShare}}% minimum, and the share has been under the minimum in <strong>{{belowN}} of {{tx.nMonths}} months</strong>.",
     "<strong>{{feeOct}}%</strong> of its reports were fee paying, {{feeVs}} the {{tx.minShare}}% minimum{{belowTail}}."),
    ("Portfolio", "tpl", '<template data-sc="if" value="{{isPayg}}" hint-placeholder-val="{{ false }}"><p style="margin: 0; font-size: 16px; line-height: 1.6">{{name}} sent <strong>{{oct}} reports</strong> in {{tx.month}} ({{sep}}',
     '<template data-sc="if" value="{{paygReports}}" hint-placeholder-val="{{ false }}"><p style="margin: 0; font-size: 16px; line-height: 1.6">{{name}} sent <strong>{{oct}} reports</strong> in {{tx.month}} ({{sep}}'),
    ("Portfolio", "tpl", '<template data-sc="if" value="{{isAll}}" hint-placeholder-val="{{ false }}"><p style="margin: 0; font-size: 16px; line-height: 1.6">{{name}} submitted <strong>{{oct}} reports</strong> in {{tx.month}}, {{diffText}}',
     '<template data-sc="if" value="{{allReports}}" hint-placeholder-val="{{ false }}"><p style="margin: 0; font-size: 16px; line-height: 1.6">{{name}} submitted <strong>{{oct}} reports</strong> in {{tx.month}}, {{diffText}}'),
    ("Portfolio", "tpl", '<template data-sc="if" value="{{isSar}}" hint-placeholder-val="{{ false }}"><p style="margin: 0; font-size: 16px; line-height: 1.6">{{name}} submitted <strong>{{oct}} reports</strong> in {{tx.month}} ({{sep}}',
     '<template data-sc="if" value="{{sarReports}}" hint-placeholder-val="{{ false }}"><p style="margin: 0; font-size: 16px; line-height: 1.6">{{name}} submitted <strong>{{oct}} reports</strong> in {{tx.month}} ({{sep}}'),
]


PUM_DRILL = [
    ("Main", "tpl", "Freemium Inactive, Modality and services with no commercial model are not counted.", "A service counts when its Live Service? field is Yes, whatever its stage. Modality and services with no commercial model are not counted."),   # (page, part, old, new): the PuM by product click opens All practices filtered to the practices that row counts (live service, same product): a 'Live service' filter chip
    ("Practices", "script", "    m: { label: 'Commercial model', none: 'No linked service' },",
     "    m: { label: 'Commercial model', none: 'No linked service' },\n    pm: { label: 'Live service', list: true },"),
]


def pum_drill(pages):
    for page, part, old, new in PUM_DRILL:
        s = pages[page][part]
        if s.count(old) != 1:
            raise AssertionError(f"{page} {part}: text not found once: " + old[:80])
        pages[page][part] = s.replace(old, new)


def practice_revenue(pages):
    """Profile pages for a subscription customer (All reports, SAR only): the report fees are the practice's revenue, not Lalu's, so their labels say practice revenue; Lalu's own money is the subscription,
    which gets its own tile (the period and the year to date) in place of the Fee paying tile. Freemium and PAYG keep their labels (there the report fees are Lalu's)."""
    def sub(page, part, old, new, n=1):
        s = pages[page][part]
        if s.count(old) != n:
            raise AssertionError(f"{page} {part}: expected {n} of {old[:70]!r}, found {s.count(old)}")
        pages[page][part] = s.replace(old, new)
    for page in ("Portfolio", "Account", "Finance", "ReportMix"):
        sub(page, "script", "all: 'Revenue & invoicing', sar: 'Revenue & invoicing' }", "all: 'Subscription & practice revenue', sar: 'Subscription & practice revenue' }")
    # Summary (Portfolio), All reports layout
    sub("Portfolio", "script", "tile('Net revenue', '', (CSM.prevShort || '') + ' ' + gbp(P.gross[o - 1] + P.credit[o - 1], 2)", "tile('Net practice revenue', '', (CSM.prevShort || '') + ' ' + gbp(P.gross[o - 1] + P.credit[o - 1], 2)")
    sub("Portfolio", "script", "'Report fees after credit notes. ' + ytdNote)", "'Report fees after credit notes. They are the practice\\u2019s revenue, not Lalu\\u2019s. ' + ytdNote)")
    s = pages["Portfolio"]["script"]
    a = s.index("withInfo(pairTile(tile('Fee paying', '', '' + (CSM.prevShort || '') + ' ' + feeS + '%')")
    if s.count("withInfo(pairTile(tile('Fee paying', '', '' + (CSM.prevShort || '') + ' ' + feeS + '%')") != 1:
        raise AssertionError("Portfolio: the Fee paying pair tile was not found once")
    b = s.index(", tatT, sentTile]);", a)
    tile_js = ("withInfo(pairTile(tile('Subscription (Lalu)', '', P.mrr ? 'MRR ' + gbp(P.mrr, 2) + ' a month' : 'No monthly fee in HubSpot'), P.subM ? gbp(P.subM[o], 2) : '\\u2013', MON[o], "
               "P.subM ? '\\u00a3' + Math.floor(yS(P.subM) + 0.5 + 1e-9).toLocaleString('en-GB') : '\\u2013', ytdLab), 'The subscription Lalu bills this practice: the monthly fee, pro-rata by day in the month the contract starts or ends. ' + ytdNote + ' Report fees are the practice\\u2019s revenue, not Lalu\\u2019s.')")
    pages["Portfolio"]["script"] = s[:a] + tile_js + s[b:]
    # Revenue & invoicing tab (Finance)
    sub("Finance", "script", "tile('Gross revenue',", "tile('Gross practice revenue',", 2)
    sub("Finance", "script", "tile('Net revenue', gbp(net[o], 2)", "tile('Net practice revenue', gbp(net[o], 2)", 2)
    sub("Finance", "script", "tile('Fee paying', P.feeSub + ' / ' + P.feeComp, 'Submitted / completed')",
        "tile('Subscription (Lalu)', P.subM ? gbp(P.subM[o], 2) : '\\u2013', P.subM ? 'Year to date \\u00a3' + Math.floor(P.subM.slice(0, o + 1).reduce(function (a, b) { return a + b; }, 0) + 0.5 + 1e-9).toLocaleString('en-GB') : 'No monthly fee in HubSpot')")
    sub("Finance", "script", "tile('SAR only subscription', gbp(P.mrr, 2), 'a month (MRR agreed)')", "tile('Lalu subscription (SAR only)', gbp(P.mrr, 2), 'a month (MRR agreed)')")
    sub("Finance", "script", ": 'Net revenue by month';", ": 'Net practice revenue by month';")
    sub("Finance", "script", ": 'Each bar is gross revenue: the blue part", ": 'Each bar is gross practice revenue (report fees the practice keeps): the blue part")
    sub("Finance", "script", "v.typeTitle = '' + (CSM.monthName || '') + ' gross revenue by report type';", "v.typeTitle = '' + (CSM.monthName || '') + (k === 'all' || k === 'sar' ? ' gross practice revenue by report type' : ' gross revenue by report type');")
    sub("Finance", "script", "label: 'Year-to-date gross',", "label: 'Year-to-date gross' + (k === 'all' || k === 'sar' ? ' practice revenue' : ''),")
    sub("Finance", "script", "label: 'Year-to-date net',", "label: 'Year-to-date net' + (k === 'all' || k === 'sar' ? ' practice revenue' : ''),")
    sub("Finance", "tpl", "</span>Net revenue</span>", "</span>Net practice revenue</span>")


def quick_wins(pages):
    """The first batch of the CS page feedback (text and layout only): two explanatory texts removed, the Services tile button on the same line as the others, the 'Covered each month' legend moved off the bars,
    the Fee-paying share chart filling its tile (bar heights and the minimum line as shares of the chart), and shorter Practice export rows."""
    def sub(page, part, old, new, n=1):
        s = pages[page][part]
        if s.count(old) != n:
            raise AssertionError(f"{page} {part}: expected {n} of {old[:70]!r}, found {s.count(old)}")
        pages[page][part] = s.replace(old, new)
    sub("Main", "tpl", '<p style="margin: 0; font-size: 12px; color: #5B6678">{{tx.noType}}</p>', '')
    sub("ReportMix", "tpl", '<p style="margin: 0; font-size: 12px; color: #5B6678">Grouped as in the freemium workbook. Click a bar on the live dashboard to filter the page.</p>', '')
    sub("Main", "tpl", 'align-self: flex-start; margin-top: 4px; height: 32px', 'align-self: flex-start; margin-top: auto; height: 32px')   # the button sits at the foot of its tile, so tiles in a row line up
    sub("Finance", "tpl", '<span style="position: absolute; right: 0; bottom: {{coverLineLabel}}px; font-size: 11px; font-weight: 600; color: #3D4752">100% = fully covered</span>', '')
    sub("Finance", "tpl", '<h3 style="margin: 0; font-size: 15px">Covered each month</h3>',
        '<h3 style="margin: 0; font-size: 15px">Covered each month</h3><span style="display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: #5B6678"><span style="display: inline-block; width: 18px; border-top: 2px dashed #8A949E"></span>100% = fully covered</span>')
    sub("Settings", "tpl", 'display: inline-flex; align-items: center; justify-content: center; width: 40px; height: 40px; cursor: pointer', 'display: flex; align-items: center; justify-content: center; margin: 0 auto; width: 32px; height: 32px; cursor: pointer')
    sub("Settings", "tpl", '<div style="overflow-x: auto"><table style="width: 100%; border-collapse: collapse; font-size: 13.5px; min-width: 520px">', '<div style="overflow-x: auto; align-self: flex-start; width: 100%"><table style="width: 100%; border-collapse: collapse; font-size: 13.5px; min-width: 520px">')   # rows keep their height beside the logo column
    sub("Settings", "tpl", '<tr><td style="padding: 4px 8px; border-bottom: 1px solid #EEF2F6">{{m.name}}</td>', '<tr><td class="cs-tight" style="padding: 4px 8px; border-bottom: 1px solid #EEF2F6">{{m.name}}</td>')
    sub("Settings", "tpl", '<td style="padding: 0; border-bottom: 1px solid #EEF2F6; text-align: center"><label style="display: flex;', '<td class="cs-tight" style="padding: 0; border-bottom: 1px solid #EEF2F6; text-align: center"><label style="display: flex;')
    # Fee-paying share by month: fills the tile; the bars and the minimum line are shares of the chart height (a 14px value label sits above each bar)
    sub("ReportMix", "tpl", '<div style="position: relative"><div role="img" aria-label="Fee-paying share by month"',
        '<div style="position: relative; flex: 1 1 auto; display: flex; flex-direction: column; min-height: 200px"><div role="img" aria-label="Fee-paying share by month"', 2)
    sub("ReportMix", "tpl", 'gap: 8px; align-items: end; height: 200px; border-bottom: 1px solid #E3E8EF"><template data-sc="for" list="{{feeBars}}"',
        'gap: 8px; align-items: stretch; flex: 1 1 auto; min-height: 200px; border-bottom: 1px solid #E3E8EF"><template data-sc="for" list="{{feeBars}}"', 2)
    sub("ReportMix", "tpl", '<span style="font-size: 11px; text-align: center; font-weight: 600">{{b.v}}</span><div style="height: {{b.h}}px; background: {{b.color}}; border-radius: 4px 4px 0 0"></div>',
        '<span style="font-size: 11px; line-height: 14px; height: 14px; text-align: center; font-weight: 600; align-self: center; position: relative; z-index: 1; background: #FFFFFF; padding: 0 3px">{{b.v}}</span><div style="height: calc({{b.pct}} * (100% - 17px) / 100); background: {{b.color}}; border-radius: 4px 4px 0 0"></div>', 2)
    sub("ReportMix", "tpl", 'bottom: {{minLine}}px; border-top: 2px dashed #8A3B00', 'bottom: calc({{minPct}} * (100% - 17px) / 100 + 1px); border-top: 2px dashed #8A3B00')
    sub("ReportMix", "tpl", 'bottom: {{minLabel}}px; font-size: 11px', 'bottom: calc({{minPct}} * (100% - 17px) / 100 + 4px); font-size: 11px')
    sub("ReportMix", "script", "v.minLabel = v.minLine + 3;", "v.minLabel = v.minLine + 3; v.feeBars.forEach(function (b, i) { b.pct = P.fee[i] ? Math.max(1, P.fee[i] / feeTop * 100) : 0; }); v.minPct = Math.min(100, (CSS_.minShare || 60) / feeTop * 100);")


def no_reports_wording(pages):
    for page, part, old, new in NO_REPORTS:
        s = pages[page][part]
        if s.count(old) != 1:
            raise AssertionError(f"{page} {part}: text not found once: " + old[:80])
        pages[page][part] = s.replace(old, new)


_INFO_DOT = ('<span class="cs-i" tabindex="0" role="img" aria-label="{INFO}" data-tip="{INFO}" style="display: {DISP}; align-items: center; justify-content: center; width: 16px; height: 16px; border-radius: 999px; border: 1.5px solid #8A949E; color: #5B6678; '
             'font-size: 10px; font-weight: 700; cursor: help">i</span>')
_YTD_NOTE = "ytdNote"
_INFO_TOT = "'Reports created in ' + (CSM.monthName || 'the month') + '. ' + ytdNote + ' Excludes cancelled, archived and handed-back reports; cancelled Finance deals still count.'"
_INFO_COMP = "'Completed reports created in ' + (CSM.monthName || 'the month') + '. ' + ytdNote"
_INFO_REJ = "'Rejected reports created in ' + (CSM.monthName || 'the month') + '. ' + ytdNote"
_INFO_FEE = "'Fee-paying reports as a share of reports marked fee paying or non-fee. ' + ytdLab + ' is calculated over all reports from 1 January to the end of ' + (CSM.monthName || 'the month') + ', not an average of months.'"

PROFILE_YTD = [   # (page, part, old, new): the profile's period tiles show the period and the calendar year to date side by side (the existing two-value tile), with the definitions in an (i)
    ("Portfolio", "script", "badge: badge || 'Period', color: color || '#232A42', hasPair: false, valueDisplay: 'block', pairColor: color || '#232A42' }; };",
     "badge: badge || 'Period', color: color || '#232A42', hasPair: false, valueDisplay: 'block', pairColor: color || '#232A42', info: '', infoDisplay: 'none' }; };"),
    ("Portfolio", "script", "t.p2n = b; t.p2l = bl; return t; };",
     "t.p2n = b; t.p2l = bl; return t; };\n"
     "  var withInfo = function (t, text) { t.info = text; t.infoDisplay = 'inline-flex'; return t; };\n"
     "  var ytdLab = YRL + ' YTD', ytdNote = ytdLab + ': 1 January to the end of ' + (CSM.monthName || 'the selected month') + ', on the same rules as the month.', fmtN = function (n) { return Number(n || 0).toLocaleString('en-GB'); };"),
    ("Portfolio", "script", "var r1 = [tile('Total reports', String(oct), sgn(oct - sep) + ' on '", "var r1 = [withInfo(pairTile(tile('Total reports', '', sgn(oct - sep) + ' on '"),
    ("Portfolio", "script", " + yTxt(yS(P.tot))), tile('Completed', String(P.comp[o]), ",
     "), String(oct), MON[o], fmtN(yS(P.tot)), ytdLab), " + _INFO_TOT + "), withInfo(pairTile(tile('Completed', '', "),
    ("Portfolio", "script", " + yTxt(yS(P.comp))), tile('In progress'", "), String(P.comp[o]), MON[o], fmtN(yS(P.comp)), ytdLab), " + _INFO_COMP + "), tile('In progress'"),
    ("Portfolio", "script", "tile('Rejected', String(P.rej[o]), (oct ?", "withInfo(pairTile(tile('Rejected', '', (oct ?"),
    ("Portfolio", "script", " + yTxt(yS(P.rej)))];", "), String(P.rej[o]), MON[o], fmtN(yS(P.rej)), ytdLab), " + _INFO_REJ + ")];"),
    ("Portfolio", "script", "tile('Net revenue', gbp(P.gross[o] + P.credit[o], 2), (CSM.prevShort || '')", "withInfo(pairTile(tile('Net revenue', '', (CSM.prevShort || '')"),
    ("Portfolio", "script", "+ yTxt('\\u00a3' + Math.floor(yS(P.gross) + yS(P.credit) + 0.5 + 1e-9).toLocaleString('en-GB'))), tile('Fee paying', feeO + '%', '' + (CSM.prevShort || '') + ' ' + feeS + '%' + (yFee === null ? '' : yTxt(yFee + '%'))), tatT, sentTile]);",
     "), gbp(P.gross[o] + P.credit[o], 2), MON[o], '\\u00a3' + Math.floor(yS(P.gross) + yS(P.credit) + 0.5 + 1e-9).toLocaleString('en-GB'), ytdLab), 'Report fees after credit notes. ' + ytdNote), "
     "withInfo(pairTile(tile('Fee paying', '', '' + (CSM.prevShort || '') + ' ' + feeS + '%'), feeO + '%', MON[o], yFee === null ? '\\u2013' : yFee + '%', ytdLab), " + _INFO_FEE + "), tatT, sentTile]);"),
    ("Portfolio", "script", "pairTile(tile('Fee-paying share', feeO + '%', 'Minimum '", "withInfo(pairTile(tile('Fee-paying share', '', 'Minimum '"),
    ("Portfolio", "script", "'Period', '#8A3B00'), feeO + '%', 'Fee paying', ((P.feeYes || [])[o] == null ? '–' : Number(P.feeYes[o]).toLocaleString('en-GB')), 'Reports'), tatT, sentTile]);",
     "'Period', '#8A3B00'), feeO + '%', MON[o], yFee === null ? '\\u2013' : yFee + '%', ytdLab), " + _INFO_FEE + "), tatT, sentTile]);"),
    ("Portfolio", "script", "var tatT = tile('Avg turnaround', tatA ? tatA.toFixed(1) + ' days' : '\\u2013', k === 'free' || k === 'all' ? 'Fee ' + tn(tatF) + ' \\u00b7 non-fee ' + tn(tatN) : 'Completed reports');",
     "var tatT = withInfo(pairTile(tile('Avg turnaround', '', ''), tatA ? tatA.toFixed(1) : '\\u2013', MON[o] + ' (days)', (P.ytdTatA || [])[o] ? P.ytdTatA[o].toFixed(1) : '\\u2013', ytdLab + ' (days)'), "
     "'Average days to complete, over completed reports in the period.' + (k === 'free' || k === 'all' ? ' ' + (CSM.monthName || 'Month') + ': fee ' + tn(tatF) + ' \\u00b7 non-fee ' + tn(tatN) + ' days. ' + ytdLab + ': fee ' + tn((P.ytdTatF || [])[o]) + ' \\u00b7 non-fee ' + tn((P.ytdTatN || [])[o]) + ' days, over all reports from 1 January.' : ' ' + ytdNote));"),
    # the (i) beside a tile's label
    ("Portfolio", "tpl", '<span style="font-size: 12px; font-weight: 600; color: #475467">{{k.label}}</span>',
     '<span style="display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 600; color: #475467">{{k.label}}' + _INFO_DOT.replace("{INFO}", "{{k.info}}").replace("{DISP}", "{{k.infoDisplay}}") + '</span>'),
    # where the reports are recorded: only when an ops company carries a branch code or a different name
    ("Portfolio", "tpl", "Merged/Closed (historic)</span></h1>",
     'Merged/Closed (historic)</span></h1><template data-sc="if" value="{{hasSources}}" hint-placeholder-val="{{ false }}"><div style="font-size: 12px; color: #5B6678">Reports recorded under: {{sourcesText}}</div></template>'),
    ("Portfolio", "script", "v.histDisplay = P.hist ? 'inline-block' : 'none';",
     "v.histDisplay = P.hist ? 'inline-block' : 'none'; v.hasSources = !!(P.sources && P.sources.length); v.sourcesText = (P.sources || []).map(function (x) { return x.n + ' (' + x.c + ')'; }).join('; ');"),
    # All practices: the same line about what a report count leaves out, in an (i)
    ("Practices", "tpl", "<span style=\"color: #5B6678\">Reports and amounts are for {{tx.period}}; “Open now” is today</span>",
     "<span style=\"display: inline-flex; align-items: center; gap: 6px; color: #5B6678\">Reports and amounts are for {{tx.period}}; “Open now” is today"
     + _INFO_DOT.replace("{INFO}", "Excludes cancelled, archived and handed-back reports; cancelled Finance deals still count.").replace("{DISP}", "inline-flex").replace("16px; height: 16px", "18px; height: 18px").replace("font-size: 10px", "font-size: 11px") + "</span>"),
]


def profile_ytd(pages):
    for page, part, old, new in PROFILE_YTD:
        s = pages[page][part]
        if s.count(old) != 1:
            raise AssertionError(f"{page} {part}: text not found once: " + old[:90])
        pages[page][part] = s.replace(old, new)


def tables_b(pages):
    """One table style for the practice lists: the practice code under the practice name (as the Commercial practices table), fixed column widths, no heavy wrapping, and model, stage and
    sentiment as pills. The pilot tile's sub-line stays on one line."""
    m = pages["Main"]
    old = '<div style="font-size: 12px; color: #6B7689">{{k.sub}}</div>'
    if m["tpl"].count(old) != 4:
        raise AssertionError("Main tile sub-line not found four times")
    lab = '<span style="font-size: 12px; font-weight: 600; color: #475467">{{k.label}}</span><span style="font-size: 11px; font-weight: 600; color: #1F4FB8; background: #E8EFFC'
    if m["tpl"].count(lab) != 4:
        raise AssertionError("Main tile label not found four times")
    m["tpl"] = m["tpl"].replace(lab, '<span style="display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 600; color: #475467">{{k.label}}<span title="{{k.info}}" style="display: {{k.infoD}}; align-items: center; justify-content: center; width: 16px; height: 16px; border-radius: 999px; border: 1.5px solid #8A949E; color: #5B6678; font-size: 10px; font-weight: 700; cursor: help">i</span></span><span style="font-size: 11px; font-weight: 600; color: #1F4FB8; background: #E8EFFC')
    m["tpl"] = m["tpl"].replace(old, '<div style="font-size: 12px; color: #6B7689">{{k.sub}}</div>')
    pg = pages["Practices"]
    t, s = pg["tpl"], pg["script"]
    td = '<td style="padding: 10px 12px; border-bottom: 1px solid #EEF2F6'
    name_old = td + '"><a href="Portfolio.dc.html" onClick="{{r.open}}" style="font-weight: 600; text-decoration: none">{{r.n}}</a> <span style="display: {{r.histDisplay}}; font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 999px; background: #EEF2F6; color: #5B6678; white-space: nowrap">Merged/Closed (historic)</span></td>\n' + td + '; color: #5B6678">{{r.c}}</td>\n'
    name_new = td + '"><a href="Portfolio.dc.html" onClick="{{r.open}}" style="font-weight: 600; text-decoration: none">{{r.n}}</a> <span style="display: {{r.histDisplay}}; font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 999px; background: #EEF2F6; color: #5B6678; white-space: nowrap">Merged/Closed (historic)</span><div style="font-size: 11.5px; color: #5B6678">{{r.c}}</div></td>\n'
    t = sub(t, name_old, name_new, page="Practices")
    t = sub(t, '<table style="width: 100%; border-collapse: collapse; font-size: 13.5px; min-width: 1280px">',
            '<table style="width: 100%; border-collapse: collapse; font-size: 13.5px; min-width: 1280px; table-layout: fixed">\n<colgroup>' + "".join('<col style="width: %s%%">' % w for w in (16, 5, 4.5, 4.5, 6, 4.5, 5.5, 5, 5.5, 6, 11, 10, 8, 8.5)) + '</colgroup>', page="Practices")
    t = sub(t, 'min-height: 36px; padding: 0 8px; border: 0; background: transparent; font: inherit; font-size: 12px; font-weight: 600; color: {{c.color}}; cursor: pointer; white-space: nowrap">{{c.label}}',
            'min-height: 36px; padding: 0 4px; border: 0; background: transparent; font: inherit; font-size: 12px; font-weight: 600; color: {{c.color}}; cursor: pointer; text-align: inherit">{{c.label}}', page="Practices")
    pill = '<span style="display: inline-flex; align-items: center; min-height: 24px; padding: 0 8px; border-radius: 999px; font-size: 12px; font-weight: 600; background: %s; color: %s">{{r.%s}}</span>'
    t = sub(t, td + '">{{r.mL}}</td>', td + '">' + pill % ('#E6EDFB', '#163A87', 'mL') + '</td>', page="Practices")
    t = sub(t, td + '">{{r.stL}}</td>', td + '">' + pill % ('#EEF2F6', '#3D4752', 'stL') + '</td>', page="Practices")
    t = sub(t, td + '">{{r.seL}}</td>', td + '">' + pill % ('{{r.seBg}}', '{{r.seFg}}', 'seL') + '</td>', page="Practices")
    s = sub(s, "['c','Code','left'],", "", page="Practices")
    s = sub(s, "seL: r.se || '\\u2013',", "seL: r.se || '\\u2013', seBg: ({ Healthy: '#E3F4EE', Evangelist: '#E3F4EE', 'At-Risk': '#FBE7D5' }[r.se] || '#EEF2F6'), seFg: ({ Healthy: '#0F5B45', Evangelist: '#0F5B45', 'At-Risk': '#8A3B00' }[r.se] || '#3D4752'),", page="Practices")
    t = sub(t, 'background: #FBE7D5; color: #8A3B00; white-space: nowrap">{{r.flagL}}', 'background: #FBE7D5; color: #8A3B00; display: inline-block">{{r.flagL}}', page="Practices")
    pg["tpl"], pg["script"] = t, s
    for name in ("Expansion",):
        e = pages.get(name)
        if e:   # the Expansion tables' header buttons wrap rather than run past their column
            e["tpl"] = e["tpl"].replace("font-weight: 600; text-align: {{h.align}}; white-space: nowrap", "font-weight: 600; text-align: {{h.align}}").replace("font-size: 12px; font-weight: 600; color: {{h.color}}; cursor: pointer; white-space: nowrap", "font-size: 12px; font-weight: 600; color: {{h.color}}; cursor: pointer; text-align: inherit")


_CT_ROW_OLD = '<div style="position: relative; height: 40px"><template data-sc="for" list="{{marks}}" as="m" hint-placeholder-count="3"><div style="position: absolute; left: {{m.left}}%; bottom: 0; transform: translateX(-50%); display: flex; flex-direction: column; align-items: center; gap: 2px; white-space: nowrap">'
_CT_ROW_NEW = '<div class="ct-row" style="position: relative; height: 40px"><template data-sc="for" list="{{marks}}" as="m" hint-placeholder-count="3"><div class="ct-lab" style="position: absolute; left: {{m.left}}%; bottom: 0; transform: translateX(-50%); display: flex; flex-direction: column; align-items: center; gap: 2px; white-space: nowrap; background: #FFFFFF; padding: 1px 5px; border-radius: 4px; z-index: 1">'
_CT_LINE_OLD = '<div style="position: absolute; top: -6px; bottom: -6px; left: {{m.left}}%; width: 2px; margin-left: -1px; background: {{m.color}}"></div>'
_CT_LINE_NEW = '<div class="ct-line" style="position: absolute; top: -6px; bottom: -6px; left: {{m.left}}%; width: 2px; margin-left: -1px; background: {{m.color}}"></div>'
_CT_MARKS_OLD = "v.marks = P.marks;"
_CT_MARKS_NEW = ("v.marks = (function () { var out = [], by = {}; (P.marks || []).forEach(function (m) { var g = by[m.date]; if (g) { g.label += ' \\u00b7 ' + m.label; g.color = g.color === m.color ? g.color : '#15202B'; } "
                 "else { g = { label: m.label, date: m.date, left: m.left, color: m.color }; by[m.date] = g; out.push(g); } }); return out; })();")   # markers on the same day share one label
_CT_MOUNT_OLD = "componentDidMount() { loadKey(this); }"
_CT_MOUNT_NEW = """componentDidMount() { loadKey(this); var me = this; this.ctResize = function () { me.ctLayout(); }; window.addEventListener('resize', this.ctResize); this.ctLayout(); }
componentWillUnmount() { if (this.ctResize) window.removeEventListener('resize', this.ctResize); }
componentDidUpdate() { this.ctLayout(); }
ctLayout() {   // contract timeline: marker labels never overlap. Measure, sort by position; if a label would touch the one before it, anchor them outward (left one ends at its line, right one starts at its line); if they still collide, the later label goes to a second row and its line is extended up to it
  var row = document.querySelector('.ct-row'); if (!row) return;
  var labs = [].slice.call(row.querySelectorAll('.ct-lab')), lines = [].slice.call(document.querySelectorAll('.ct-line')), W = row.clientWidth, GAP = 6, STEP = 38, EDGE = 8;
  var items = labs.map(function (el, i) { el.style.transform = 'translateX(-50%)'; el.style.bottom = '0'; if (lines[i]) lines[i].style.top = '-6px'; return { el: el, ln: lines[i], x: W * (parseFloat(el.style.left) || 0) / 100, w: el.offsetWidth, a: 'c', before: null }; });
  var rect = function (t) { var l = t.a === 'c' ? t.x - t.w / 2 : t.a === 'e' ? t.x - t.w : t.x; return [l, l + t.w]; };
  var clash = function (a, b) { var p = rect(a), q = rect(b); return q[0] < p[1] + GAP && p[0] < q[1] + GAP; };
  items.sort(function (a, b) { return a.x - b.x; });
  var last = [], maxRow = 0;
  items.forEach(function (it) {
    var r0 = rect(it); if (r0[0] < -EDGE) it.a = 's'; else if (r0[1] > W + EDGE) it.a = 'e';
    var keep = it.a, placed = -1;
    for (var r = 0; r < 4 && placed < 0; r++) {
      var prev = last[r]; it.a = keep;
      if (!prev || !clash(prev, it)) { placed = r; break; }
      var pa = prev.a, ia = it.a; if (pa === 'c') prev.a = 'e'; if (ia === 'c') it.a = 's';
      if (!clash(prev, it) && (!prev.before || !clash(prev.before, prev))) { placed = r; break; }
      prev.a = pa; it.a = ia;
    }
    if (placed < 0) { placed = Math.min(last.length, 3); it.a = keep; }
    it.before = last[placed] || null; last[placed] = it; it.row = placed; if (placed > maxRow) maxRow = placed;
  });
  items.forEach(function (t) { t.el.style.transform = t.a === 'c' ? 'translateX(-50%)' : t.a === 'e' ? 'translateX(-100%)' : 'translateX(0)'; t.el.style.bottom = (t.row * STEP) + 'px'; if (t.ln) t.ln.style.top = (-6 - t.row * STEP) + 'px'; });
  row.style.height = (40 + maxRow * STEP) + 'px';
}"""


def timeline_labels(pages):
    """Account & health, Contract timeline: merged same-day markers, white label pads, and a layout pass that keeps the marker labels from overlapping."""
    a = pages["Account"]
    for old, new in ((_CT_ROW_OLD, _CT_ROW_NEW), (_CT_LINE_OLD, _CT_LINE_NEW)):
        a["tpl"] = sub(a["tpl"], old, new, page="Account")
    a["script"] = sub(a["script"], _CT_MARKS_OLD, _CT_MARKS_NEW, page="Account")
    a["script"] = sub(a["script"], _CT_MOUNT_OLD, _CT_MOUNT_NEW, page="Account")


_TILE = "border: 1px solid #E3E8EF; border-radius: 12px; background: #F8FAFC; padding: 16px 20px"


def _in_section(t, marker, fn):
    """Apply fn to the text of one Overview section (from its marker to the next <section) and put the result back."""
    i = t.index(marker)
    j = t.find("<section", i + 10)
    j = len(t) if j < 0 else j
    return t[:i] + fn(t[i:j]) + t[j:]


def pilots_layout(pages):
    """Overview › Pilots, Renewals and Churn: each chart or list sits in its own tile, the empty space under "Where pilots ended up" goes, and the renewals table has fixed column widths."""
    m = pages["Main"]
    t = m["tpl"]

    def pilots(s):
        s = sub(s, "display: flex; flex-wrap: wrap; gap: 16px 40px; border-top: 1px solid #EEF2F6; padding-top: 16px", "display: flex; flex-wrap: wrap; gap: 16px; align-items: stretch", page="Pilots")   # both tiles the same height
        a = s.index('<template data-sc="for" list="{{outcomes}}"')
        b = s.index("</template>", a) + len("</template>")
        s = s[:a] + '<div style="flex: 1 1 auto; display: flex; flex-direction: column; justify-content: space-between; gap: 10px">' + s[a:b] + "</div>" + s[b:]   # the bars spread to fill the tile: no gap under "Where pilots ended up"
        return sub(s, "flex: 1 1 420px; min-width: 0; display: flex; flex-direction: column; gap: 10px", "flex: 1 1 420px; min-width: 0; display: flex; flex-direction: column; gap: 10px; " + _TILE, n=2, page="Pilots")

    def renewals(s):
        s = sub(s, "display: flex; flex-wrap: wrap; gap: 24px 40px", "display: flex; flex-wrap: wrap; gap: 16px; align-items: stretch", page="Renewals")
        s = sub(s, "flex: 3 1 520px; min-width: 0; display: flex; flex-direction: column; gap: 8px", "flex: 3 1 520px; min-width: 0; display: flex; flex-direction: column; gap: 8px; " + _TILE, page="Renewals")
        s = sub(s, "flex: 2 1 320px; min-width: 0; display: flex; flex-direction: column; gap: 8px", "flex: 2 1 320px; min-width: 0; display: flex; flex-direction: column; gap: 8px; " + _TILE, page="Renewals")
        cols = "".join(f'<col style="width: {w}%">' for w in (24, 10, 10, 13, 15, 10, 9, 9))
        return sub(s, '<table style="width: 100%; border-collapse: collapse; font-size: 13.5px; min-width: 1000px">', '<table style="width: 100%; border-collapse: collapse; font-size: 13.5px; min-width: 1000px; table-layout: fixed">\n<colgroup>' + cols + "</colgroup>", page="Renewals")

    def churn(s):
        head = '<div style="display: flex; flex-direction: column; gap: 8px">\n<h3'
        if head not in s:
            raise AssertionError("Churn: the monthly chart block was not found")
        s = s.replace(head, '<div style="display: flex; flex-direction: column; gap: 8px; ' + _TILE + '">\n<h3', 1)   # the first block: the monthly chart
        s = sub(s, "display: flex; flex-wrap: wrap; gap: 32px; border-top: 1px solid #EEF2F6; padding-top: 16px", "display: flex; flex-wrap: wrap; gap: 16px; align-items: flex-start", page="Churn")
        return sub(s, "flex: 1 1 360px; min-width: 0; display: flex; flex-direction: column; gap: 8px", "flex: 1 1 360px; min-width: 0; display: flex; flex-direction: column; gap: 8px; " + _TILE, n=2, page="Churn")

    t = _in_section(t, 'id="ret-pilots"', pilots)
    t = _in_section(t, 'id="ret-renewals"', renewals)
    t = _in_section(t, 'aria-label="Churn"', churn)
    m["tpl"] = t


_KEY_OLD = ('<div style="display: flex; flex-wrap: wrap; gap: 16px; font-size: 12px; color: #6B7689"><span style="display: inline-flex; align-items: center; gap: 6px"><span style="width: 12px; height: 12px; border-radius: 3px; background: #1F4FB8"></span>Completed</span>'
            '<span style="display: inline-flex; align-items: center; gap: 6px"><span style="width: 12px; height: 12px; border-radius: 3px; background: #F0A04B"></span>In progress</span>'
            '<span style="display: inline-flex; align-items: center; gap: 6px"><span style="width: 12px; height: 12px; border-radius: 3px; background: #6B7480"></span>Rejected</span></div>')
_KEY_NEW = ('<div role="group" aria-label="Show or hide a status" style="display: flex; flex-wrap: wrap; gap: 8px; font-size: 12px; color: #6B7689"><template data-sc="for" list="{{stackKey}}" as="k" hint-placeholder-count="3">'
            '<button type="button" onClick="{{k.toggle}}" aria-pressed="{{k.on}}" title="{{k.tip}}" style="display: inline-flex; align-items: center; gap: 6px; min-height: 28px; padding: 0 10px; border-radius: 999px; border: 1px solid #E3E8EF; background: #FFFFFF; font: inherit; font-size: 12px; color: #3D4752; cursor: pointer; opacity: {{k.opacity}}">'
            '<span style="width: 12px; height: 12px; border-radius: 3px; background: {{k.color}}"></span>{{k.label}}</button></template></div>')
_BAR_OLD = '<div style="display: flex; flex-direction: column; align-items: stretch; justify-content: flex-end; height: 100%; gap: 4px; border-left: {{m.mark}}"><div style="text-align: center; font-size: 12px; font-weight: 600">{{m.total}}</div>'
_BAR_NEW = '<div title="{{m.tip}}" style="display: flex; flex-direction: column; align-items: stretch; justify-content: flex-end; height: 100%; gap: 4px; border-left: {{m.mark}}"><div style="text-align: center; font-size: 12px; font-weight: 600">{{m.total}}</div>'
_STACK_OLD = "v.stackBars = P.tot.map(function (t, i) { return { label: MON[i], total: t, compH: Math.round(P.comp[i] / lm * 200), outH: Math.round(P.prog[i] / lm * 200), rejH: Math.round(P.rej[i] / lm * 200),"
_STACK_NEW = ("var hd = this.state.hideSeries || {}, anyHid = !!(hd.c || hd.o || hd.r), vis = function (i) { return (hd.c ? 0 : P.comp[i]) + (hd.o ? 0 : P.prog[i]) + (hd.r ? 0 : P.rej[i]); };\n"
              "  if (anyHid) lm = Math.max.apply(null, P.tot.map(function (t, i) { return vis(i); }).concat([1]));\n"
              "  v.stackKey = [['c', 'Completed', '#1F4FB8'], ['o', 'In progress', '#F0A04B'], ['r', 'Rejected', '#6B7480']].map(function (s) { return { label: s[1], color: s[2], on: hd[s[0]] ? 'false' : 'true', opacity: hd[s[0]] ? 0.5 : 1, tip: (hd[s[0]] ? 'Show ' : 'Hide ') + s[1].toLowerCase() + ' in the chart', toggle: function () { var n = Object.assign({}, self.state.hideSeries || {}); n[s[0]] = !n[s[0]]; self.setState({ hideSeries: n }); } }; });\n"
              "  v.stackBars = P.tot.map(function (t, i) { return { label: MON[i], total: anyHid ? vis(i) : t, tip: MON[i] + ': ' + t + ' reports (completed ' + P.comp[i] + ', in progress ' + P.prog[i] + ', rejected ' + P.rej[i] + ')', "
              "compH: hd.c ? 0 : Math.round(P.comp[i] / lm * 200), outH: hd.o ? 0 : Math.round(P.prog[i] / lm * 200), rejH: hd.r ? 0 : Math.round(P.rej[i] / lm * 200),")


def profile_chart_key(pages):
    """Profile Summary, Reports submitted by month: hover on a month shows its figures; the key is a set of buttons that show or hide a status."""
    p = pages["Portfolio"]
    p["tpl"] = sub(sub(p["tpl"], _KEY_OLD, _KEY_NEW, page="Portfolio"), _BAR_OLD, _BAR_NEW, page="Portfolio")
    p["script"] = sub(p["script"], _STACK_OLD, _STACK_NEW, page="Portfolio")


_COVER_AT_OLD = "v.coverLine = Math.round(100 / coverMax * 130);"
_COVER_AT_NEW = ("var cvFirst = (function () { var d = new Date(P.start || ''); return isNaN(d.getTime()) ? null : d; })(), cvLast = (CSM.month || '').split('-'), cvSince = cvFirst && cvLast.length === 2 ? (Number(cvLast[0]) * 12 + Number(cvLast[1])) - (cvFirst.getFullYear() * 12 + cvFirst.getMonth() + 1) + 1 : 0;\n"
                 "    v.coverNoteShow = cvSince > C.months.length && C.months.length > 0; v.coverNote = 'Shows the latest ' + C.months.length + ' of the ' + cvSince + ' months since go-live (' + P.start + '). The percentages above cover the whole period since go-live.';\n    " + _COVER_AT_OLD)


_CARD = ("background: #FFFFFF; border: 1px solid #E3E8EF; border-radius: 14px; box-shadow: 0 1px 2px rgba(16,24,40,.05), 0 1px 3px rgba(16,24,40,.04); padding: 20px; display: flex; flex-direction: column; gap: 14px; min-width: 0")
_FEES_NEW = (
    '<template data-sc="if" value="{{isAll}}" hint-placeholder-val="{{ false }}"><section aria-label="Report fees vs subscription" style="display: flex; flex-wrap: wrap; gap: 16px">\n'
    '<template data-sc="if" value="{{hasCover}}" hint-placeholder-val="{{ true }}">\n'
    '<div style="' + _CARD + '; flex: 3 1 560px">'
    '<div style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px"><div style="display: flex; flex-wrap: wrap; align-items: center; gap: 10px"><h2 style="margin: 0; font-family: Montserrat, Inter, system-ui, \'Segoe UI\', sans-serif; font-size: 18px">Report fees vs subscription</h2><span style="font-size: 11px; font-weight: 600; color: #0F5B45; background: #E3F4EE; display: inline-flex; align-items: center; height: 20px; padding: 0 8px; border-radius: 999px">In the practice export</span></div><span style="font-size: 12px; color: #6B7689">All report fees go to the practice; Lalu keeps only the subscription</span></div>\n'
    '<div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px"><template data-sc="for" list="{{cover}}" as="c" hint-placeholder-count="3"><div style="border: {{c.border}}; background: {{c.bg}}; border-radius: 10px; padding: 14px 16px; display: flex; flex-direction: column; gap: 4px; min-width: 0"><div style="display: flex; justify-content: space-between; align-items: center; gap: 6px; min-height: 20px"><span style="font-size: 12px; font-weight: 600; color: #475467; white-space: nowrap">{{c.label}}</span><span style="font-size: 11px; font-weight: 600; color: #1F4FB8; background: #E8EFFC; display: {{c.badgeDisp}}; align-items: center; height: 20px; padding: 0 8px; border-radius: 999px; white-space: nowrap">{{c.badge}}</span></div><span style="font-family: Montserrat, Inter, system-ui, \'Segoe UI\', sans-serif; font-size: 24px; font-weight: 650; letter-spacing: -0.02em; line-height: 1.1">{{c.value}}</span><span style="font-size: 13px; color: #3D4752">{{c.sub}}</span></div></template></div>\n'
    '<div style="background: #F5F8FE; border-radius: 10px; padding: 12px 16px; font-size: 14px; line-height: 1.55; color: #232A42"><strong>Talking point:</strong> {{coverTalk}}</div>\n'
    '<details style="font-size: 13px; color: #3D4752; line-height: 1.55; margin-top: -6px"><summary style="cursor: pointer; font-weight: 600; color: #17808F; min-height: 32px">How this is calculated</summary><p style="margin: 6px 0 0">{{coverCalc}}</p></details></div>\n'
    '<div style="' + _CARD + '; flex: 2 1 380px">'
    '<div style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px 12px"><h2 style="margin: 0; font-family: Montserrat, Inter, system-ui, \'Segoe UI\', sans-serif; font-size: 18px">% covered by month</h2><span style="display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: #6B7689"><span style="display: inline-block; width: 18px; border-top: 2px dashed #3D4752"></span>Dashed line = 100%, fully covered</span></div>\n'
    '<div style="flex: 1 1 auto; display: flex; flex-direction: column; gap: 8px; min-height: 150px">'
    '<div style="position: relative; flex: 1 1 auto; min-height: 120px; margin-left: 40px; border-bottom: 1px solid #E3E8EF">'
    '<div role="img" aria-label="Share of the monthly subscription covered by report fees" style="position: absolute; inset: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(0, 1fr)); gap: 12px; align-items: end"><template data-sc="for" list="{{coverMonths}}" as="m" hint-placeholder-count="4"><div style="display: flex; flex-direction: column; justify-content: flex-end; height: 100%; min-width: 0"><span style="font-size: 12px; font-weight: 600; text-align: center; line-height: 16px; align-self: center; position: relative; z-index: 3; background: #FFFFFF; padding: 0 4px; border-radius: 4px">{{m.pct}}</span><div style="height: {{m.h}}%; background: {{m.color}}; border-radius: 4px 4px 0 0"></div></div></template></div>'
    '<div style="position: absolute; left: 0; right: 0; bottom: {{coverLinePct}}%; border-top: 2px dashed #3D4752; z-index: 2; pointer-events: none"></div>'
    '<span style="position: absolute; left: -40px; width: 34px; text-align: right; bottom: calc({{coverLinePct}}% - 8px); font-size: 11px; font-weight: 600; color: #3D4752">100%</span></div>'
    '<div style="margin-left: 40px; display: grid; grid-template-columns: repeat(auto-fit, minmax(0, 1fr)); gap: 12px"><template data-sc="for" list="{{coverMonths}}" as="m" hint-placeholder-count="4"><span style="font-size: 12px; text-align: center; color: #5B6678">{{m.label}}</span></template></div>'
    '<template data-sc="if" value="{{coverNoteShow}}" hint-placeholder-val="{{ false }}"><span style="font-size: 12px; color: #5B6678">{{coverNote}}</span></template></div></div>\n'
    '</template>\n'
    '<template data-sc="if" value="{{noCover}}" hint-placeholder-val="{{ false }}"><div style="' + _CARD + '; flex: 1 1 100%"><h2 style="margin: 0; font-family: Montserrat, Inter, system-ui, \'Segoe UI\', sans-serif; font-size: 18px">Report fees vs subscription</h2><p style="margin: 0; background: #F5F8FE; border-radius: 10px; padding: 14px 16px; font-size: 14px; line-height: 1.55; color: #3D4752">{{coverNone}}</p></div></template>\n'
    '</section></template>\n')
_COVER_OLD = "v.cover = [{ label: '' + (CSM.monthName || '') + '', value: (C.mrr ? Math.round(net[o] / C.mrr * 100) : C.oct) + '%', sub: gbp(net[o], 2) + ' of ' + gbp(C.mrr, 2) + ' a month', badge: 'Period', border: '1px solid #E3E8EF', bg: '#FFFFFF' }, "
_COVER_NEW = ("v.cover = [{ label: '' + (CSM.monthName || '') + '', value: (C.mrr ? Math.round(net[o] / C.mrr * 100) : C.oct) + '% covered', sub: gbp(Math.round(net[o])) + ' fees vs ' + gbp(Math.round(C.mrr || 0)) + ' subscription', badge: 'Period', badgeDisp: 'inline-flex', border: '1px solid #E3E8EF', bg: '#FFFFFF' }, ")


def _esc(x):
    return x.replace("\\", "\\\\")


def revenue_fees_tiles(pages):
    """Revenue tab, All reports: "Report fees vs subscription" (the cards, the talking point, how it is calculated) and "% covered by month" are two tiles with the same widths and gap as the row below; the chart fills its tile, bar heights are a share of the plot, the dashed 100% line is drawn over the bars with its label in a margin; whole pounds."""
    f = pages["Finance"]
    t = f["tpl"]
    i = t.index('<template data-sc="if" value="{{isAll}}" hint-placeholder-val="{{ false }}"><section aria-label="Report fees vs subscription"')
    j = t.index("</section></template>\n", i) + len("</section></template>\n")
    f["tpl"] = t[:i] + _FEES_NEW + t[j:]
    s = f["script"]
    s = sub(s, _COVER_OLD, _COVER_NEW, page="Finance")
    s = resub(s, r"\{ label: 'Since go-live', value: C\.since \+ '%', sub: gbp\(Math\.round\(C\.sinceFees\)\) \+ ' of ' \+ gbp\(Math\.round\(C\.sinceCost\)\) \+ ' \\u00b7 since ' \+ P\.start, badge: 'Since ' \+ P\.start\.replace\(' ' \+ \(CSM\.year \|\| ''\), ''\),",
              _esc("{ label: 'Since go-live (' + P.start + ')', value: C.since + '% covered', sub: gbp(Math.round(C.sinceFees)) + ' fees vs ' + gbp(Math.round(C.sinceCost)) + ' subscription', badge: '', badgeDisp: 'none',"), page="Finance")
    s = resub(s, r"\{ label: 'Year at current pace', value: C\.yearPace \+ '%', sub: gbp\(Math\.round\(net\.reduce\(function \(a, b\) \{ return a \+ b; \}, 0\) \* 12 / \(P\.tot\.length \|\| 1\)\)\) \+ ' a year vs ' \+ gbp\(Math\.round\(P\.acv\)\) \+ ' ACV', badge: '' \+ MON\[0\] \+ ' \\u2013 ' \+ MON\[MON\.length - 1\] \+ '',",
              _esc("{ label: '' + (CSM.year || '') + ' projection', value: C.yearPace + '% covered', sub: gbp(Math.round(net.reduce(function (a, b) { return a + b; }, 0) * 12 / (P.tot.length || 1))) + ' fees vs ' + gbp(Math.round(P.acv)) + ' subscription', badge: 'At ' + MON[0] + '\\u2013' + MON[MON.length - 1] + ' pace', badgeDisp: 'inline-flex',"), page="Finance")
    s = resub(s, r"var coverMax = Math\.max\(120, Math\.max\.apply\(null, C\.months\.map\(function \(x\) \{ return x\[1\] \|\| 0; \}\)\)\); v\.coverMonths = C\.months\.map\(function \(m, i\) \{ return \{ label: m\[0\], pct: \(m\[1\] === null \|\| m\[1\] === undefined \? '-' : m\[1\] \+ '%'\), h: Math\.round\(Math\.max\(0, m\[1\] \|\| 0\) / coverMax \* 130\),",
              _esc("var coverMax = Math.max(100, Math.max.apply(null, C.months.map(function (x) { return x[1] || 0; }))) * 1.08; v.coverLinePct = Math.round(100 / coverMax * 1000) / 10; v.coverMonths = C.months.map(function (m, i) { return { label: m[0], pct: (m[1] === null || m[1] === undefined ? '-' : m[1] + '%'), h: Math.round(Math.max(0, m[1] || 0) / coverMax * 1000) / 10,"), page="Finance")
    f["script"] = s


def cover_note(pages):
    """Revenue tab, % covered by month: when the chart holds fewer months than the practice has been live, it says so (the note is part of the chart tile)."""
    f = pages["Finance"]
    f["script"] = sub(f["script"], _COVER_AT_OLD, _COVER_AT_NEW, page="Finance")


HOVER_TIP_JS = r"""(function () {   // a styled hover box for charts: any element with data-cs-tip (first line the heading) shows it at once on hover or focus and on tap; Escape, scroll or a tap elsewhere closes it
  if (window.__csTipInit) return; window.__csTipInit = true;
  var box = null, cur = null;
  var esc = function (s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); };
  var make = function () { box = document.createElement('div'); box.setAttribute('role', 'tooltip'); box.style.cssText = 'position:fixed;z-index:1000;pointer-events:none;display:none;background:#15202B;color:#fff;border-radius:8px;padding:8px 10px;font:12px/1.5 Montserrat,Inter,system-ui,sans-serif;box-shadow:0 8px 24px rgba(16,24,40,.28);white-space:nowrap'; document.body.appendChild(box); };
  var hide = function () { if (box) box.style.display = 'none'; cur = null; };
  var show = function (el) {
    var t = el.getAttribute('data-cs-tip'); if (!t) { hide(); return; } if (!box) make(); cur = el;
    box.innerHTML = t.split('\n').map(function (l, i) { return '<div style="' + (i === 0 ? 'font-weight:700;margin-bottom:2px' : '') + '">' + esc(l) + '</div>'; }).join('');
    box.style.display = 'block'; var r = el.getBoundingClientRect(), b = box.getBoundingClientRect();
    var x = Math.max(4, Math.min(r.left + r.width / 2 - b.width / 2, window.innerWidth - b.width - 4)), y = r.top - b.height - 8; if (y < 4) y = r.bottom + 8;
    box.style.left = x + 'px'; box.style.top = y + 'px';
  };
  var at = function (e) { return e.target && e.target.closest ? e.target.closest('[data-cs-tip]') : null; };
  document.addEventListener('mouseover', function (e) { var el = at(e); if (el) show(el); else if (cur) hide(); });
  document.addEventListener('focusin', function (e) { var el = at(e); if (el) show(el); });
  document.addEventListener('focusout', hide);
  document.addEventListener('click', function (e) { var el = at(e); if (el) show(el); else hide(); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') hide(); });
  window.addEventListener('scroll', hide, true);
})();
"""


def hover_tips(pages):
    """Month charts (profile Summary, Overview renewals and churn, the Overview report-type chart): the native title tooltip becomes a styled box that shows immediately and works on tap."""
    p = pages["Portfolio"]
    p["tpl"] = sub(p["tpl"], '<div title="{{m.tip}}" style="display: flex; flex-direction: column; align-items: stretch; justify-content: flex-end; height: 100%; gap: 4px; border-left: {{m.mark}}">',
                   '<div data-cs-tip="{{m.tip}}" tabindex="0" style="display: flex; flex-direction: column; align-items: stretch; justify-content: flex-end; height: 100%; gap: 4px; border-left: {{m.mark}}; cursor: default">', page="Portfolio")
    p["script"] = sub(p["script"], "tip: MON[i] + ': ' + t + ' reports (completed ' + P.comp[i] + ', in progress ' + P.prog[i] + ', rejected ' + P.rej[i] + ')', ",
                      "tip: MON[i] + '\\nTotal ' + t + ' report' + (t === 1 ? '' : 's') + '\\nCompleted ' + P.comp[i] + '\\nIn progress ' + P.prog[i] + '\\nRejected ' + P.rej[i], ", page="Portfolio")
    p["script"] = HOVER_TIP_JS + p["script"]
    m = pages["Main"]
    t = m["tpl"]
    for lst in ("renewMonths", "churnMonths"):
        old = '<template data-sc="for" list="{{%s}}" as="m" hint-placeholder-count="%s">\n<div style="display: flex; flex-direction: column; justify-content: flex-end; height: 100%%; gap: 3px">' % (lst, "7" if lst == "renewMonths" else "11")
        t = sub(t, old, old.replace('<div style="display: flex;', '<div data-cs-tip="{{m.tip}}" tabindex="0" style="cursor: default; display: flex;'), page="Main " + lst)
    m["tpl"] = sub(t, '<div title="{{s.tip}}" style="height: {{s.h}}px;', '<div data-cs-tip="{{s.tip}}" tabindex="0" style="height: {{s.h}}px;', page="Main")
    m["script"] = HOVER_TIP_JS + m["script"]


def sar_layout(pages):
    """Profile Summary, SAR only practices: Requests outside the plan moves to where Tasks is, Tasks to where Report types is, and Report types to where Requests outside the plan was. Other plans keep their layout."""
    p = pages["Portfolio"]
    t = p["tpl"]
    open_if = '<template data-sc="if" value="{{%s}}" hint-placeholder-val="{{ false }}">'
    i = t.index("Requests outside the plan</h2>")
    r0 = t.rfind('<template data-sc="if" value="{{isSar}}"', 0, i)
    r1 = balanced(t, r0, "template")
    r_div = t[t.index("<div ", r0):r1 - len("</template>")]
    ti = t.rfind('<div style="background', 0, t.index("Tasks</h2>"))
    t_end = balanced(t, ti, "div")
    t_div = t[ti:t_end]
    yi = t.rfind('<div style="background', 0, t.index("Report types</h2>"))
    y_end = balanced(t, yi, "div")
    y_div = t[yi:y_end]
    if not (r0 < ti < yi):
        raise AssertionError("the Portfolio SAR blocks are not in the expected order")
    if r_div.count("flex: 1 1 300px") != 1 or t_div.count("grid-column: {{taskCol}}") != 1 or y_div.count("flex: 3 1 560px") != 1:
        raise AssertionError("the Portfolio SAR block sizes were not found once")
    req_in_tasks = r_div.replace("flex: 1 1 300px", "grid-column: {{taskCol}}")
    types_in_req = y_div.replace("flex: 3 1 560px", "flex: 1 1 300px; align-self: flex-start")   # shrinks to its content: no empty space below a short list
    tasks_in_types = t_div.replace("grid-column: {{taskCol}}", "flex: 3 1 560px")
    new_y = open_if % "notSar" + y_div + "</template>" + open_if % "isSar" + tasks_in_types + "</template>"
    new_t = open_if % "notSar" + t_div + "</template>" + open_if % "isSar" + req_in_tasks + "</template>"
    new_r = open_if % "isSar" + types_in_req + "</template>"
    t = t[:r0] + new_r + t[r1:ti] + new_t + t[t_end:yi] + new_y + t[y_end:]
    p["tpl"] = t
    p["script"] = sub(p["script"], "isSar: k === 'sar',", "isSar: k === 'sar', notSar: k !== 'sar',", page="Portfolio")


def sar_sentence(pages):
    """SAR only Summary sentence: says "All N were subject access requests; none were other report types" when none are outside the plan, otherwise "N of M were ...; K were other report types, outside the SAR only plan"."""
    p = pages["Portfolio"]
    p["tpl"] = sub(p["tpl"], "Only {{sarOct}} was a subject access request: <strong>{{othOct}} were other report types</strong>, which sit outside the SAR only plan.</p>",
                   "{{sarSentA}} <strong>{{sarSentB}}</strong>{{sarSentC}}</p>", page="Portfolio")
    p["script"] = sub(p["script"], "v.sarOct = P.sar[o]; v.othOct = P.oth[o];",
                      "v.sarOct = P.sar[o]; v.othOct = P.oth[o];\n  v.sarSentA = P.oth[o] === 0 ? 'All ' + P.tot[o] + (P.tot[o] === 1 ? ' was a subject access request;' : ' were subject access requests;') : P.sar[o] + ' of ' + P.tot[o] + (P.sar[o] === 1 ? ' was a subject access request;' : ' were subject access requests;');\n"
                      "  v.sarSentB = P.oth[o] === 0 ? 'none were other report types.' : P.oth[o] + (P.oth[o] === 1 ? ' was another report type' : ' were other report types'); v.sarSentC = P.oth[o] === 0 ? '' : ', outside the SAR only plan.';", page="Portfolio")


def deal_links(pages):
    """Profile Summary, Reports in progress: each deal ID opens that deal in HubSpot (ops portal, deal record) in a new tab; the link was a placeholder to the HubSpot home page."""
    p = pages["Portfolio"]
    p["tpl"] = sub(p["tpl"], '<a href="https://app.hubspot.com" style="font-variant-numeric: tabular-nums">{{o.id}}</a>', '<a href="{{o.u}}" target="_blank" rel="noopener" style="font-variant-numeric: tabular-nums">{{o.id}}</a>', page="Portfolio")


_TH = '<th scope="col" style="padding: 10px 12px; border-bottom: 1px solid #E3E8EF; font-weight: 600">'
_TD = '<td style="padding: 10px 12px; border-bottom: 1px solid #EEF2F6'


def account_details(pages):
    """Account & health: the Sage customer and supplier codes beside the billing fields, and Service history with live status and start and end dates (churn date for an ended service, renewal date otherwise)."""
    a = pages["Account"]
    a["script"] = sub(a["script"], "{ label: 'DD status', v: P.dd || 'Not recorded' },", "{ label: 'DD status', v: P.dd || 'Not recorded' }, { label: 'Sage customer code', v: P.sageCust || 'Not recorded' }, { label: 'Sage supplier code', v: P.sageSupp || 'Not recorded' },", page="Account")
    a["script"] = sub(a["script"], "churn: h.churn, tag: cur ? 'Current' : 'Converted',", "churn: h.churn, live: h.live === undefined ? '\\u2013' : h.live ? 'Live' : 'Not live', liveBg: h.live ? '#E3F4EE' : '#EEF2F6', liveFg: h.live ? '#0F5B45' : '#3D4752', start: h.start || '\\u2013', end: h.end && h.end !== '\\u2013' ? (h.endLabel ? h.endLabel + ' ' : '') + h.end : '\\u2013', tag: cur ? 'Current' : 'Converted',", page="Account")
    a["tpl"] = sub(a["tpl"], _TH + "Churn</th></tr></thead>", _TH + "Live</th>" + _TH + "Start</th>" + _TH + "End</th></tr></thead>", page="Account")
    a["tpl"] = sub(a["tpl"], _TD + '">{{h.churn}}</td></tr>',
                   _TD + '"><span style="display: inline-flex; align-items: center; min-height: 22px; padding: 0 8px; border-radius: 999px; font-size: 12px; font-weight: 600; background: {{h.liveBg}}; color: {{h.liveFg}}">{{h.live}}</span></td>' + _TD + '; white-space: nowrap">{{h.start}}</td>' + _TD + '; white-space: nowrap">{{h.end}}</td></tr>', page="Account")


_PF_SELECT_OLD = ('<label for="{{f.id}}" style="font-size: 12px; font-weight: 600; color: #5B6678">{{f.label}}</label>\n<select id="{{f.id}}" value="{{f.value}}" onChange="{{f.set}}" style="height: 36px; border: 1px solid {{f.border}}; border-radius: 8px; padding: 0 10px; font: inherit; font-size: 14px; background: {{f.bg}}; color: #232A42; min-width: 0">\n'
                  '<template data-sc="for" list="{{f.opts}}" as="o" hint-placeholder-count="4"><option value="{{o.v}}">{{o.l}}</option></template>\n</select>')
_PF_SELECT_NEW = ('<span style="font-size: 12px; font-weight: 600; color: #5B6678">{{f.label}}<span style="font-weight: 400"> {{f.count}}</span></span>\n'
                  '<div role="group" aria-label="{{f.label}}" style="border: 1px solid {{f.border}}; border-radius: 8px; background: {{f.bg}}; max-height: 136px; overflow-y: auto; padding: 4px 8px">'
                  '<template data-sc="for" list="{{f.opts}}" as="o" hint-placeholder-count="4"><label style="display: flex; align-items: center; gap: 8px; min-height: 28px; font-size: 13px; color: #232A42; cursor: pointer"><input type="checkbox" checked="{{o.on}}" onChange="{{o.toggle}}" style="width: 16px; height: 16px; accent-color: #1F4FB8">{{o.l}}</label></template></div>')


def practices_filters(pages):
    """All practices: every filter takes several values (a practice matches when it has any of them), ICB and Federation join the filters, and the search also finds a PCN (code or name), a federation or an ICB."""
    p = pages["Practices"]
    t, s = p["tpl"], p["script"]
    t = sub(t, _PF_SELECT_OLD, _PF_SELECT_NEW, page="Practices")
    t = sub(t, 'placeholder="Search practice name or code"', 'placeholder="Search practice, code, PCN, federation or ICB"', page="Practices")
    s = sub(s, "    fz: { label: 'Freemium pipeline stage', list: true,", "    ib: { label: 'ICB', none: 'No ICB' },\n    fd: { label: 'Federation', list: true },\n    fz: { label: 'Freemium pipeline stage', list: true,", page="Practices")
    s = sub(s, """  const matches = function (r, k, v) {
    const d = defs[k]; const x = valOf(r, k);
    if (d.list) { if (v === '__any') return x && x.length > 0; return !!x && x.indexOf(v) >= 0; }
    if (v === '__none') return x === null;
    return String(x) === v;
  };""", """  const sel = function (k) { const v = st.f[k]; return v === undefined || v === 'All' ? [] : Array.isArray(v) ? v : [v]; };   // a filter holds a list of values (a single value from a drill-down is a list of one)
  const matchOne = function (r, k, v) {
    const d = defs[k]; const x = valOf(r, k);
    if (d.list) { if (v === '__any') return x && x.length > 0; return !!x && x.indexOf(v) >= 0; }
    if (v === '__none') return x === null;
    return String(x) === v;
  };
  const matches = function (r, k, vs) { return (Array.isArray(vs) ? vs : [vs]).some(function (v) { return matchOne(r, k, v); }); };""", page="Practices")
    s = sub(s, "const fkeys = Object.keys(st.f).filter(function (k) { return st.f[k] !== undefined && st.f[k] !== 'All'; });", "const fkeys = Object.keys(st.f).filter(function (k) { return sel(k).length > 0; });", page="Practices")
    s = sub(s, "if (q && r.n.toLowerCase().indexOf(q) < 0 && r.c.toLowerCase().indexOf(q) < 0) return false;",
            "if (q && [r.n, r.c, r.pc, r.pn, r.ib].concat(r.fd || []).join('\\u0001').toLowerCase().indexOf(q) < 0) return false;   // practice, code, PCN code or name, ICB, federation", page="Practices")
    s = sub(s, "for (let i = 0; i < fkeys.length; i++) { if (!matches(r, fkeys[i], st.f[fkeys[i]])) return false; }", "for (let i = 0; i < fkeys.length; i++) { if (!matches(r, fkeys[i], sel(fkeys[i]))) return false; }", page="Practices")
    s = sub(s, "    const opts = [{ v: 'All', l: 'All' }];\n    if (d.any)", "    const opts = [];\n    if (d.any)", page="Practices")
    i = s.index("  const mkFilter = function (k) {")
    j = s.index("  const moreKeys")
    s = s[:i] + """  const mkFilter = function (k) {
    const cur = sel(k), on = cur.length > 0;
    return { id: 'pf-' + k, label: defs[k].label, count: on ? '(' + cur.length + ' selected)' : '', border: on ? '#1F4FB8' : '#C5CCD5', bg: on ? '#F5F8FE' : '#FFFFFF',
      opts: optionsFor(k).map(function (o) { return { v: o.v, l: o.l, on: cur.indexOf(o.v) >= 0, toggle: function () { const n = Object.assign({}, st.f); const a = sel(k).slice(), at = a.indexOf(o.v); if (at >= 0) a.splice(at, 1); else a.push(o.v); if (a.length) n[k] = a; else delete n[k]; self.setState({ f: n, limit: 25 }); } }; }) };
  };
  const chips = fkeys.map(function (k) {
    return { text: defs[k].label + ': ' + sel(k).map(function (v) { return labelFor(k, v); }).join(', '), remove: function () { const n = Object.assign({}, st.f); delete n[k]; self.setState({ f: n, limit: 25 }); } };
  });
""" + s[j:]
    s = sub(s, "allFilters: ['fl','st','m','se','hs','sc','en','pi','ty','ch','ti','fz','fu'].map(mkFilter),", "allFilters: ['fl','st','m','se','ib','fd','hs','sc','en','pi','ty','ch','ti','fz','fu'].map(mkFilter),", page="Practices")
    p["tpl"], p["script"] = t, s


def renewals_and_links(pages):
    """Overview › Renewals and Churn: the renewals table gains pilot start, reports in the pilot and pilot turnaround; the month charts open All practices at that month; the past-renewal warning links to the practices."""
    m = pages["Main"]
    t = m["tpl"]
    nd = '<td style="padding: 8px 12px; border-bottom: 1px solid #EEF2F6; white-space: nowrap">{{r.nd}}</td>\n'
    t = sub(t, nd, nd + '<td style="padding: 8px 12px; border-bottom: 1px solid #EEF2F6; white-space: nowrap">{{r.ps}}</td>\n<td style="padding: 8px 12px; border-bottom: 1px solid #EEF2F6; text-align: right; font-variant-numeric: tabular-nums">{{r.prL}}</td>\n<td style="padding: 8px 12px; border-bottom: 1px solid #EEF2F6; text-align: right; font-variant-numeric: tabular-nums">{{r.ptL}}</td>\n', page="Main")
    old_cols = "".join(f'<col style="width: {w}%">' for w in (24, 10, 10, 13, 15, 10, 9, 9))
    t = sub(t, old_cols, "".join(f'<col style="width: {w}%">' for w in (18, 8, 8, 8, 6, 7, 10, 11, 8, 8, 8)), page="Main")
    t = sub(t, "border-collapse: collapse; font-size: 13.5px; min-width: 1000px; table-layout: fixed", "border-collapse: collapse; font-size: 13.5px; min-width: 1200px; table-layout: fixed", page="Main")
    for lst in ("renewMonths", "churnMonths"):
        a = t.index('list="{{%s}}" as="m"' % lst)
        s0 = t.index('<div data-cs-tip="{{m.tip}}" tabindex="0" style="cursor: default; display: flex;', a)
        e0 = balanced(t, s0, "div")
        el = t[s0:e0]
        el = el.replace('<div data-cs-tip="{{m.tip}}" tabindex="0" style="cursor: default; display: flex;', '<a href="Practices.dc.html" onClick="{{m.go}}" data-cs-tip="{{m.tip}}" style="text-decoration: none; color: inherit; cursor: pointer; display: flex;', 1)
        el = el[:-len("</div>")] + "</a>"
        t = t[:s0] + el + t[e0:]
    a = t.index('list="{{h_renewals}}"')
    b = t.index("</template>", a)
    t = t[:a] + t[a:b].replace("white-space: nowrap", "white-space: normal; line-height: 1.25") + t[b:]   # long headers (Pilot turnaround) wrap
    m["tpl"] = t
    i = t.index("{{tx.pastShow}}")
    j = t.index("</div>", t.index('role="status"', i))
    m["tpl"] = t[:j] + ' <a href="Practices.dc.html" onClick="{{pastGo}}" style="font-weight: 600">Show these practices</a>' + t[j:]
    pr = pages["Practices"]
    pr["script"] = sub(pr["script"], "    ib: { label: 'ICB', none: 'No ICB' },", "    ib: { label: 'ICB', none: 'No ICB' },\n    rm: { label: 'Renewal month', list: true },\n    rp: { label: 'Renewal date passed', list: true },\n    cm: { label: 'Churned in month', list: true },", page="Practices")
    pr["script"] = sub(pr["script"], "const labelFor = function (k, v) { if (v === '__any') return defs[k].any; if (v === '__none') return defs[k].none; return v; };",
                       "const labelFor = function (k, v) { if (v === '__any') return defs[k].any; if (v === '__none') return defs[k].none; if ((k === 'rm' || k === 'cm') && /^\\d{4}-\\d{2}$/.test(v)) return ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][Number(v.slice(5)) - 1] + ' ' + v.slice(0, 4); return v; };", page="Practices")
    pr["script"] = sub(pr["script"], "allFilters: ['fl','st','m','se','ib','fd',", "allFilters: ['fl','st','m','se','ib','fd','rm','rp','cm',", page="Practices")


_FB_CHEVRON = '<svg aria-hidden="true" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"></path></svg>'
_FB_TPL = (
    '<section aria-label="Search and filters" class="cs-bar cs-bar-col" style="position: relative; display: flex; flex-direction: column; gap: 10px">\\n'
    '<template data-sc="if" value="{{anyOpen}}" hint-placeholder-val="{{ false }}"><div onClick="{{closeAll}}" aria-hidden="true" style="position: fixed; inset: 0; z-index: 20"></div></template>\\n'
    '<div style="display: flex; flex-wrap: wrap; align-items: center; gap: 10px">\\n'
    '<div style="position: relative; flex: 1 1 320px; max-width: 520px">\\n'
    '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#5B6678" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="position: absolute; left: 12px; top: 9px"><circle cx="11" cy="11" r="7"></circle><path d="m20 20-3.5-3.5"></path></svg>\\n'
    '<input id="pr-q" type="search" aria-label="Search practices" value="{{q}}" onChange="{{onQuery}}" placeholder="Search practice, code, PCN, federation or ICB" style="width: 100%; height: 36px; box-sizing: border-box; border: 1px solid #E3E8EF; border-radius: 10px; padding: 0 12px 0 38px; font: inherit; font-size: 14px; color: #232A42; background: #FFFFFF">\\n</div>\\n'
    '<button type="button" class="cs-dl" onClick="{{downloadCsv}}" style="display: inline-flex; align-items: center; height: 36px; padding: 0 16px; border-radius: 8px; border: 1px solid #E3E8EF; background: #FFFFFF; color: #232A42; font-weight: 600; font-size: 14px; text-decoration: none; cursor: pointer; font-family: inherit">Download table (CSV)</button></div>\\n'
    '<div role="toolbar" aria-label="Filters" style="display: flex; flex-wrap: wrap; align-items: center; gap: 8px; position: relative; z-index: 26">\\n'
    '<template data-sc="for" list="{{bar}}" as="b" hint-placeholder-count="5"><div style="position: relative">\\n'
    '<button type="button" onClick="{{b.toggle}}" aria-expanded="{{b.openA}}" aria-haspopup="dialog" style="display: inline-flex; align-items: center; gap: 6px; height: 32px; padding: 0 10px; border-radius: 8px; border: 1px solid {{b.border}}; background: {{b.bg}}; color: {{b.fg}}; font: inherit; font-size: 13px; font-weight: 600; cursor: pointer; max-width: 240px; white-space: nowrap"><span style="overflow: hidden; text-overflow: ellipsis">{{b.label}}</span><template data-sc="if" value="{{b.hasN}}" hint-placeholder-val="{{ false }}"><span>({{b.n}})</span></template>' + _FB_CHEVRON + '</button>\\n'
    '<template data-sc="if" value="{{b.open}}" hint-placeholder-val="{{ false }}"><div role="dialog" aria-label="{{b.label}}" style="position: absolute; top: 38px; left: 0; z-index: 30; width: 280px; max-height: 400px; overflow-y: auto; box-sizing: border-box; background: #FFFFFF; border: 1px solid #E3E8EF; border-radius: 12px; box-shadow: 0 12px 32px rgba(21, 32, 43, 0.16); padding: 10px 12px; display: flex; flex-direction: column; gap: 12px">\\n'
    '<template data-sc="for" list="{{b.groups}}" as="g" hint-placeholder-count="1"><div style="display: flex; flex-direction: column; gap: 6px">\\n'
    '<template data-sc="if" value="{{g.showLabel}}" hint-placeholder-val="{{ false }}"><span style="font-size: 12px; font-weight: 700; color: #475467">{{g.label}}</span></template>\\n'
    '<template data-sc="if" value="{{g.long}}" hint-placeholder-val="{{ false }}"><input type="search" value="{{g.q}}" onChange="{{g.onQ}}" placeholder="Search" aria-label="Search {{g.label}}" style="height: 32px; box-sizing: border-box; border: 1px solid #E3E8EF; border-radius: 8px; padding: 0 10px; font: inherit; font-size: 13px; color: #232A42">'
    '<div style="display: flex; gap: 14px"><button type="button" onClick="{{g.selectAll}}" style="padding: 0; border: 0; background: transparent; color: #17808F; font: inherit; font-size: 12px; font-weight: 600; cursor: pointer">Select all</button><button type="button" onClick="{{g.clear}}" style="padding: 0; border: 0; background: transparent; color: #17808F; font: inherit; font-size: 12px; font-weight: 600; cursor: pointer">Clear</button></div></template>\\n'
    '<div role="group" aria-label="{{g.label}}" style="max-height: 220px; overflow-y: auto"><template data-sc="for" list="{{g.opts}}" as="o" hint-placeholder-count="4"><label style="display: flex; align-items: center; gap: 8px; min-height: 28px; font-size: 13px; color: #232A42; cursor: pointer"><input type="checkbox" checked="{{o.on}}" onChange="{{o.toggle}}" style="width: 16px; height: 16px; accent-color: #1F4FB8">{{o.l}}</label></template></div>\\n'
    '<template data-sc="if" value="{{g.empty}}" hint-placeholder-val="{{ false }}"><span style="font-size: 12px; color: #5B6678">No match</span></template>\\n'
    '</div></template></div></template></div></template>\\n'
    '<template data-sc="if" value="{{hasMore}}" hint-placeholder-val="{{ true }}"><div style="position: relative"><button type="button" onClick="{{toggleMore}}" aria-expanded="{{moreOpenA}}" aria-haspopup="menu" style="display: inline-flex; align-items: center; height: 32px; padding: 0 10px; border-radius: 8px; border: 1px dashed #B8C2D0; background: #FFFFFF; color: #3D4752; font: inherit; font-size: 13px; font-weight: 600; cursor: pointer">+ More filters</button>\\n'
    '<template data-sc="if" value="{{moreOpen}}" hint-placeholder-val="{{ false }}"><div role="menu" style="position: absolute; top: 38px; left: 0; z-index: 30; width: 260px; max-height: 360px; overflow-y: auto; background: #FFFFFF; border: 1px solid #E3E8EF; border-radius: 12px; box-shadow: 0 12px 32px rgba(21, 32, 43, 0.16); padding: 6px; display: flex; flex-direction: column">'
    '<template data-sc="for" list="{{moreItems}}" as="m" hint-placeholder-count="6"><button type="button" role="menuitem" onClick="{{m.add}}" style="text-align: left; min-height: 32px; padding: 0 10px; border: 0; border-radius: 8px; background: transparent; color: #232A42; font: inherit; font-size: 13px; cursor: pointer">{{m.label}}</button></template></div></template></div></template>\\n'
    '</div>\\n'
    '<template data-sc="if" value="{{hasChips}}" hint-placeholder-val="{{ false }}"><div style="display: flex; flex-wrap: wrap; align-items: center; gap: 8px; position: relative; z-index: 24">\\n'
    '<template data-sc="for" list="{{chips}}" as="c" hint-placeholder-count="2"><button type="button" onClick="{{c.remove}}" aria-label="Remove filter {{c.text}}" style="display: inline-flex; align-items: center; gap: 6px; height: 28px; padding: 0 10px; border-radius: 999px; border: 1px solid #B9CBF2; background: #E6EDFB; color: #163A87; font: inherit; font-size: 12px; font-weight: 600; cursor: pointer">{{c.text}} <span aria-hidden="true">×</span></button></template>\\n'
    '<button type="button" onClick="{{clearAll}}" style="height: 28px; padding: 0 8px; border: 0; background: transparent; color: #17808F; font: inherit; font-size: 13px; font-weight: 600; cursor: pointer">Clear all</button></div></template>\\n'
    '</section>\\n\\n')

_FB_SCRIPT = r"""  const LONG = { ib: 1, fd: 1, ty: 1, ch: 1 }, PRIMARY = ['fl', 'm', 'st', 'se', 'net'], NETKEYS = ['ib', 'fd'], EXTRA_ALL = ['pm', 'hs', 'sc', 'en', 'pi', 'ty', 'ch', 'ti', 'fz', 'fu', 'rm', 'rp', 'cm'];
  const fq = st.fq || {};
  const setVals = function (k, vs, on) {
    const n = Object.assign({}, st.f); const a = sel(k).slice();
    vs.forEach(function (v) { const at = a.indexOf(v); if (on && at < 0) a.push(v); if (!on && at >= 0) a.splice(at, 1); });
    if (a.length) n[k] = a; else delete n[k];
    self.setState({ f: n, limit: 25 });
  };
  const mkGroup = function (k, multi) {
    const cur = sel(k), q0 = (fq[k] || '').trim().toLowerCase(), all = optionsFor(k);
    const opts = LONG[k] && q0 ? all.filter(function (o) { return String(o.l).toLowerCase().indexOf(q0) >= 0; }) : all;
    return { key: k, label: defs[k].label, showLabel: multi, long: !!LONG[k], q: fq[k] || '', onQ: function (e) { const n = Object.assign({}, fq); n[k] = e.target.value; self.setState({ fq: n }); },
      selectAll: function () { setVals(k, opts.map(function (o) { return o.v; }), true); }, clear: function () { setVals(k, cur.slice(), false); }, empty: opts.length === 0,
      opts: opts.map(function (o) { return { v: o.v, l: o.l, on: cur.indexOf(o.v) >= 0, toggle: function () { setVals(k, [o.v], cur.indexOf(o.v) < 0); } }; }) };
  };
  const mkBtn = function (key) {
    const ks = key === 'net' ? NETKEYS : [key], n = ks.reduce(function (a, k) { return a + sel(k).length; }, 0), open = st.openF === key;
    return { key: key, label: key === 'net' ? 'Network' : defs[key].label, n: n, hasN: n > 0, open: open, openA: open ? 'true' : 'false', border: n ? '#1F4FB8' : '#C5CCD5', bg: n || open ? '#F5F8FE' : '#FFFFFF', fg: n ? '#163A87' : '#232A42',
      groups: open ? ks.map(function (k) { return mkGroup(k, ks.length > 1); }) : [], toggle: function () { self.setState({ openF: open ? '' : key, more: false }); } };
  };
  const barKeys = PRIMARY.concat(EXTRA_ALL.filter(function (k) { return (st.extra || []).indexOf(k) >= 0 || sel(k).length > 0; }));   // a filter with values, or one added from + More filters, has its button
  const bar = barKeys.map(mkBtn);
  const moreItems = EXTRA_ALL.filter(function (k) { return barKeys.indexOf(k) < 0; }).map(function (k) { return { label: defs[k].label, add: function () { self.setState({ extra: (st.extra || []).concat([k]), openF: k, more: false }); } }; });
  const chips = [];
  Object.keys(st.f).filter(function (k) { return sel(k).length > 0; }).forEach(function (k) {
    const vs = sel(k);
    if (vs.length > 4) chips.push({ text: defs[k].label + ': ' + vs.length + ' selected', remove: function () { setVals(k, vs.slice(), false); } });
    else vs.forEach(function (v) { chips.push({ text: defs[k].label + ': ' + labelFor(k, v), remove: function () { setVals(k, [v], false); } }); });
  });
"""

_FB_PROPS = r"""    bar: bar, anyOpen: !!st.openF || !!st.more, closeAll: function () { self.setState({ openF: '', more: false }); },
    hasMore: moreItems.length > 0, moreItems: moreItems, moreOpen: !!st.more, moreOpenA: st.more ? 'true' : 'false', toggleMore: function () { self.setState({ more: !st.more, openF: '' }); },
    chips: chips, hasChips: chips.length > 0,
    clearAll: function () { self.setState({ q: '', f: {}, drill: null, limit: 25, extra: [], openF: '', fq: {}, more: false }); },
"""


def filter_bar(pages):
    """All practices: the filter panel becomes a filter bar of dropdown buttons (Needs attention, Commercial model, Service stage, CSM sentiment, Network), each opening a checkbox popover (long lists: search, Select all, Clear);
    the other filters are added from + More filters; the selected values show as removable chips with Clear all. Months read "Jan 2027"; renewal months are newest first."""
    p = pages["Practices"]
    t, s = p["tpl"], p["script"]
    i = t.index('<section aria-label="Search and filters"')
    j = t.index('<section aria-label="Practices"')
    p["tpl"] = t[:i] + _FB_TPL.replace("\\n", "\n") + t[j:]
    a = s.index("  const mkFilter = function (k) {")
    b = s.index("  const moreKeys = ")
    s = s[:a] + _FB_SCRIPT + s[b:]
    a = s.index("    mainFilters: ['st','se','fl','m'].map(mkFilter),")
    b = s.index("    hasDrill: !!st.drill && fkeys.length > 0,")
    s = s[:a] + _FB_PROPS + s[b:]
    s = sub(s, "    vals.forEach(function (v) { opts.push({ v: v, l: v }); });", "    if (k === 'rm') vals.sort().reverse();   // renewal months newest first\n    vals.forEach(function (v) { opts.push({ v: v, l: labelFor(k, v) }); });", page="Practices")
    # labelFor must exist before optionsFor
    lf_start = s.index("  const labelFor = function (k, v) {")
    lf_end = s.index("\n", lf_start) + 1
    lf = s[lf_start:lf_end]
    s = s[:lf_start] + s[lf_end:]
    s = s.replace("  const optionsFor = function (k) {", lf + "  const optionsFor = function (k) {", 1)
    p["script"] = s
