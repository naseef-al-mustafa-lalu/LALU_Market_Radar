#!/usr/bin/env python3
"""Build the Customer Success dashboard for Atlas from its design-component pages (.dc.html).

    python tools/build_cs_dashboard.py <folder with the .dc.html pages> [<output folder>]

Writes dashboards/cs/index.html (a generic shell, committed) and <output>/_dc.json (default build/cs): the pages WITHOUT data
(v3.0.0). tools/cs_bind.py takes every figure out of the design pages; the pages read the datasets the CS sync publishes (meta,
overview, practices, conversion, settings and one p_<CODE> per practice). tools/publish_dashboard.py stores the bundle in Supabase
(dashboard 'cs', row '_dc'); it is still not committed, as the design is private. Only fonts, the base greys and the logo are
mapped to Atlas's, and the pages' own header is hidden inside Atlas (Atlas shows the pages in its second row)."""
import html, json, pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cs_bind   # noqa: E402,F401  helpers for the design rules
import cs_settings   # noqa: E402  the Settings page additions

src = pathlib.Path(sys.argv[1]); root = pathlib.Path(__file__).resolve().parent.parent
if not (src / 'cs_design_bind.py').exists(): sys.exit(f'{src} has no cs_design_bind.py: the private rules that take the figures out of the design travel with the design (release package inputs/cs-mi-dashboard-design)')
sys.path.insert(0, str(src))
import cs_design_bind as design   # noqa: E402  private: names the design's own text
out = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else root / 'build' / 'cs'
out.mkdir(parents=True, exist_ok=True); (root / 'dashboards' / 'cs').mkdir(parents=True, exist_ok=True)

NAV = [('Main', 'Overview'), ('Practices', 'All practices'), ('Conversion', 'Freemium conversion')]   # Settings lives in Atlas › Admin › Settings
PARENT = {p: 'Practices' for p in ('Portfolio', 'ReportMix', 'Finance', 'Account', 'Export', 'ExportFreemium', 'ExportPayg', 'ExportSar')}
# Atlas look: brand font and the Lalu Care navy and greys (accent colours used for meaning are kept)
FONT = "Montserrat, Inter, system-ui, 'Segoe UI', sans-serif"
MAP = [(r"'Space Grotesk',\s*Inter,\s*sans-serif", FONT), (r"Inter,\s*system-ui,\s*sans-serif", FONT),
       (r'#15202B', '#232A42'), (r'#F4F6F8', '#EEF2F6'), (r'#EEF1F4', '#EEF2F6'), (r'#DDE2E8', '#E3E8EF'), (r'#56606B', '#5B6678'),
       (r'/_blob/cf4363382b183b9bf6701791fe045928', '../../assets/lalu-care-logo-white.svg')]
# Atlas components: the MI pages' recurring inline styles rewritten to the Atlas design layer (cards, tiles, figures, pills,
# in-page tabs, buttons, inputs, links). Chart and status colours are left as they are.
SHADOW = 'box-shadow: 0 1px 2px rgba(16,24,40,.05), 0 1px 3px rgba(16,24,40,.04)'
STYLE = [
  (r'border: 1px solid #E3E8EF; border-radius: 12px;', 'border: 1px solid #E3E8EF; border-radius: 14px; ' + SHADOW + ';'),
  (r'border-radius: 14px; ' + re.escape(SHADOW) + r'; padding: 20px 24px', 'border-radius: 14px; ' + SHADOW + '; padding: 20px'),
  (r'border-radius: 14px; ' + re.escape(SHADOW) + r'; padding: 18px 20px', 'border-radius: 14px; ' + SHADOW + '; padding: 12px 14px'),
  (r'font-size: (?:2[89]|3[0-6])px; font-weight: 700', 'font-size: 24px; font-weight: 650; letter-spacing: -0.02em'),
  (r"margin: 0; font-family: ([^;]*); font-size: 28px", r'margin: 0; font-family: \1; font-size: 22px; font-weight: 700'),
  (r'font-size: 13px; font-weight: 600; color: #5B6678', 'font-size: 12px; font-weight: 600; color: #475467'),
  (r'font-size: 13px; color: #5B6678', 'font-size: 12px; color: #6B7689'),
  (r'color: #1F4FB8; background: #E6EDFB;', 'color: #1F4FB8; background: #E8EFFC;'),   # pills by meaning: blue = follows the Period filter
  (r'padding: 3px 8px; border-radius: 999px', 'display: inline-flex; align-items: center; height: 20px; padding: 0 8px; border-radius: 999px'),
  (r'padding: 14px 12px; font-size: 14px; color: #5B6678; border-bottom: 3px solid transparent', 'padding: 12px; font-size: 13px; font-weight: 600; color: #64748B; border-bottom: 2px solid transparent'),
  (r'padding: 14px 12px; font-size: 14px; font-weight: 600; color: #232A42; border-bottom: 3px solid #1F4FB8', 'padding: 12px; font-size: 13px; font-weight: 600; color: #232A42; border-bottom: 2px solid #30B0C0'),
  (r'border-bottom: 3px solid \{\{t\.line\}\}', 'border-bottom: 2px solid {{t.line}}'),
  (r'height: 4[04]px;([^"]*?)background: #1F4FB8; color: #FFFFFF;([^"]*?)font-size: 1[45]px', r'height: 36px;\1background: #232A42; color: #FFFFFF;\2font-size: 13px'),
  (r'height: 4[04]px;([^"]*?)border-radius: 8px; border: 0; background: #1F4FB8; color: #FFFFFF;([^"]*?)font-size: 14px', r'height: 36px;\1border-radius: 8px; border: 0; background: #232A42; color: #FFFFFF;\2font-size: 13px'),
  (r'height: 4[04]px;( width: \d+px; box-sizing: border-box;)? border: 1px solid #C5CCD5; border-radius: 8px; padding: 0 1[02]px; font: inherit; font-size: 1[45]px', r'height: 36px;\1 border: 1px solid #E3E8EF; border-radius: 8px; padding: 0 10px; font: inherit; font-size: 14px'),
  (r'height: 36px; padding: 0 12px; border-radius: 999px; border: 1px solid #C5CCD5', 'height: 32px; padding: 0 12px; border-radius: 999px; border: 1px solid #E3E8EF'),
  (r'(?<![-\w])color: #1F4FB8;(?! background: #E8EFFC)', 'color: #17808F;'),   # links teal; pills keep their meaning colour
]
STYLE += [   # selected chip, chip height, 40-44px controls, grey borders
  (r'border: 1px solid #1F4FB8; background: #E6EDFB; color: #17808F', 'border: 1px solid #30B0C0; background: #E3F4F7; color: #116B78'),
  (r'height: 36px; padding: 0 1([24])px; border-radius: 999px', r'height: 32px; padding: 0 1\1px; border-radius: 999px'),
  (r'height: 4[04]px;([^"]*?)font: inherit', r'height: 36px;\1font: inherit'),
  (r'border: 1px solid #C5CCD5; border-radius: 6px', 'border: 1px solid #E3E8EF; border-radius: 8px'),
  (r'border: 1px solid #C5CCD5', 'border: 1px solid #E3E8EF'),
]
PILLS = [   # green = live (as of today), grey = a fixed window; Period stays blue
  (r'(<span style="[^"]*?)color: #1F4FB8; background: #E8EFFC;([^"]*">(?:Today|As of now)</span>)', r'\1color: #0F7A4B; background: #E7F5EE;\2'),
  (r'(<span style="[^"]*?)color: #1F4FB8; background: #E8EFFC;([^"]*">(?:Next \d+ days|Quarter|This year)</span>)', r'\1color: #475467; background: #EEF2F6;\2'),
]
def atlas(s, styles=False):
    for a, b in MAP: s = re.sub(a, b, s, flags=re.I)
    if styles:
        for a, b in STYLE + PILLS: s = re.sub(a, b, s)
    return s

def balanced(t, start, tag):
    """end index of the <tag> element opening at start (nested same-name tags counted)."""
    depth, i = 0, start
    while True:
        o, c = t.find('<' + tag, i), t.find('</' + tag + '>', i)
        if o != -1 and o < c: depth += 1; i = o + 1
        else:
            depth -= 1; i = c + len(tag) + 3
            if depth == 0: return i

def restructure(name, t):
    """Atlas page tops: no title that repeats the Atlas tab, and one filter bar in the Sales dashboard's style."""
    if name == 'Main':
        i = t.index('<section aria-label="Page title and search"'); j = balanced(t, i, 'section'); head = t[i:j]
        r = t.index('<div style="display: flex; flex-wrap: wrap; align-items: center; gap: 12px; padding-bottom: 8px">'); rj = balanced(t, r, 'div'); per = t[r:rj]
        per_inner = per[per.index('>') + 1:per.rindex('</div>')]
        bar = '<div class="cs-bar" role="group" aria-label="Filters">' + per_inner + '</div>'   # Period and comparison only: finding a practice is on All practices
        t = t[:r] + t[rj:]                      # the Period/vs row leaves the tabs row
        t = t.replace(head, bar, 1)             # the title block becomes the filter bar
    if name == 'Main':
        one = '<template data-sc="if" value="{{k.hasValue}}"'
        assert t.count(one) == 1, 'tile value block not found'
        num = "font-family: Montserrat, Inter, system-ui, 'Segoe UI', sans-serif; font-size: 24px; font-weight: 650; letter-spacing: -0.02em; line-height: 1.1; color: {{k.pairColor}}"
        cap = 'font-size: 11px; font-weight: 600; color: #6B7689'
        pair = ('<template data-sc="if" value="{{k.hasPair}}"><div style="display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: end">'
                '<div style="display: flex; flex-direction: column; gap: 2px; min-width: 0"><span style="' + num + '">{{k.p1n}}</span><span style="' + cap + '">{{k.p1l}}</span></div>'
                '<div style="display: flex; flex-direction: column; gap: 2px; min-width: 0; padding-left: 12px; border-left: 1px solid #E3E8EF"><span style="' + num + '">{{k.p2n}}</span><span style="' + cap + '">{{k.p2l}}</span></div>'
                '</div></template> ')
        t = t.replace(one, pair + one, 1)
        for lst in ('reportKpis', 'customerKpis', 'retentionKpis'):   # these sections draw a single figure: a paired tile hides it and shows the pair
            at = t.index('list="{{' + lst + '}}"')
            m = re.compile(r'<div style="(font-family: Montserrat[^"]*line-height: 1\.15[^"]*)">\{\{k\.value\}\}</div>').search(t, at)
            assert m and m.start() - at < 2000, 'value line not found in ' + lst
            t = t[:m.start()] + pair + '<div style="' + m.group(1) + '; display: {{k.valueDisplay}}">{{k.value}}</div>' + t[m.end():]
    if name in ('Portfolio', 'ReportMix', 'Finance', 'Account'): t = profile_header(t)
    if name in ('Practices', 'Conversion'):
        t = re.sub(r'<h1[^>]*>(All practices|Freemium conversion)</h1>', '', t)
    if name == 'Practices':
        t = t.replace('<section aria-label="Search and filters" style="', '<section aria-label="Search and filters" class="cs-bar cs-bar-col" style="', 1)
        # the description line goes (the table header says what the list covers); Download joins the bar's row
        m = re.search(r'<section style="display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 12px 32px">', t)
        if m:
            sj = balanced(t, m.start(), 'section'); top = t[m.start():sj]
            dl = re.search(r'<a [^>]*>Download table \(CSV\)</a>', top).group(0).replace('style="', 'class="cs-dl" style="', 1)
            t = t[:m.start()] + t[sj:]
            k = t.index('<section aria-label="Search and filters"'); row = t.index('<div style="display: flex; flex-wrap: wrap; align-items: center; gap: 10px">', k); rj = balanced(t, row, 'div')
            t = t[:rj - 6] + dl + t[rj - 6:]
    if hasattr(design, 'restructure_extra'): t = design.restructure_extra(name, t, src)   # e.g. the SAR only report's second page (private design rules)
    return t

def profile_header(t):
    """Practice profile pages: pills above the name, one details line, PuM as the main figure with Export beside it,
    Period and comparison in a bar below. The tabs and the sample switcher stay in the page (hidden) for its logic;
    the page reports them to Atlas, which shows them in its second row."""
    i = t.index('<section aria-label="Practice"'); j = balanced(t, i, 'section'); h = t[i:j]
    nav = re.search(r'<nav aria-label="Profile sections"[\s\S]*?</nav>', h).group(0)
    view = re.search(r'<select id="pf-view"[\s\S]*?</select>', h).group(0)
    period = re.search(r'<select id="pf-period"[\s\S]*?</select>', h).group(0)
    compare = re.search(r'<select id="pf-compare"[\s\S]*?</select>', h).group(0)
    export = re.search(r'<a href="\{\{exportHref\}\}"[\s\S]*?</a>', h).group(0)
    export = re.sub(r'style="[^"]*"', 'style="display: inline-flex; align-items: center; gap: 8px; height: 36px; padding: 0 16px; border-radius: 8px; background: #232A42; color: #FFFFFF; font-weight: 600; font-size: 13px; text-decoration: none; white-space: nowrap"', export, count=1)
    pill = 'font-size: 11px; font-weight: 600; padding: 3px 9px; border-radius: 999px; white-space: nowrap'
    mi = h.index('<div style="display: flex; flex-wrap: wrap; align-items: center; gap: 6px 18px; font-size: 14px; color: #3D4752">'); meta = h[mi:balanced(h, mi, 'div')]
    meta = re.sub(r'<span title="Patient list size[^"]*"[\s\S]*?OCT26</span></span>\s*', '', meta)   # patients is the PuM figure now
    meta = re.sub(r'<span title="Practice code"[\s\S]*?\{\{code\}\}</span>\s*', '', meta)            # the code sits beside the name
    meta = meta.replace('gap: 6px 18px; font-size: 14px; color: #3D4752', 'gap: 4px 16px; font-size: 13px; color: #3D4752', 1)
    meta = meta.replace('width="16" height="16"', 'width="14" height="14"').replace('gap: 6px"', 'gap: 5px"')
    meta = meta.replace('{{csm}}</span>', 'CSM {{csm}}</span>', 1)
    new = ('<section aria-label="Practice" style="background: #FFFFFF; border: 1px solid #E3E8EF; border-radius: 14px; box-shadow: 0 1px 2px rgba(16,24,40,.05), 0 1px 3px rgba(16,24,40,.04); padding: 16px 20px; display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 16px; align-items: start">'
        '<div style="display: flex; flex-direction: column; gap: 8px; min-width: 0">'
        '<div style="display: flex; flex-wrap: wrap; gap: 6px"><span style="' + pill + '; background: {{chipBg}}; color: {{chipFg}}">{{chipText}}</span><span style="' + pill + '; background: #FBE7D5; color: #8A3B00">{{healthText}}</span></div>'
        '<h1 style="margin: 0; font-family: Montserrat, Inter, system-ui, \'Segoe UI\', sans-serif; font-size: 22px; font-weight: 700; color: #232A42">{{name}} <span title="ODS code" style="font-size: 14px; font-weight: 500; color: #6B7689; letter-spacing: 0.02em">{{code}}</span></h1>'
        + meta +
        '</div>'
        '<div style="display: flex; align-items: flex-start; gap: 20px">'
        '<div style="display: flex; flex-direction: column; align-items: flex-end; gap: 2px; padding-right: 20px; border-right: 1px solid #E3E8EF" title="Patient list size, NHS October 2026"><span style="font-family: Montserrat, Inter, system-ui, \'Segoe UI\', sans-serif; font-size: 26px; font-weight: 650; letter-spacing: -0.02em; line-height: 1.1; color: #232A42">{{patients}}</span><span style="font-size: 11px; font-weight: 600; color: #6B7689">PuM · Oct 2026 list</span></div>'
        + export + '</div>'
        '<div class="cs-sample-src" style="display: none"><label for="pf-view">Sample</label>' + view + '</div>'
        + re.sub(r'(<nav aria-label="Profile sections" style="[^"]*)"', r'\1; display: none !important"', nav, count=1) +
        '</section>'
        '<div class="cs-bar" role="group" aria-label="Filters"><label for="pf-period" class="cs-bl">Period</label>' + period + '<label for="pf-compare" class="cs-bl">vs</label>' + compare + '</div>')
    return t[:i] + new + t[j:]

pages = {}
for f in sorted(src.glob('*.dc.html')):
    t = f.read_text()
    x = re.search(r'<x-dc>([\s\S]*)</x-dc>', t).group(1)
    css = '\n'.join(re.findall(r'<style[^>]*>([\s\S]*?)</style>', (re.search(r'<helmet>([\s\S]*?)</helmet>', x) or [None, ''])[1] if '<helmet>' in x else ''))
    body = re.sub(r'<helmet>[\s\S]*?</helmet>', '', x)
    body = body.replace('<sc-for', '<template data-sc="for"').replace('</sc-for>', '</template>').replace('<sc-if', '<template data-sc="if"').replace('</sc-if>', '</template>')
    sm = re.search(r"<script type=\"text/x-dc\" data-dc-script(?: data-props='([^']*)')?[^>]*>([\s\S]*?)</script>", t)
    props = {}
    if sm and sm.group(1):
        for k, v in json.loads(html.unescape(sm.group(1))).items():
            if k != '$preview' and isinstance(v, dict) and 'default' in v: props[k] = v['default']
    title = (re.search(r'<title>([^<]*)</title>', t) or [None, f.stem])[1]
    # in-page tabs drawn by the page logic: Atlas teal underline, semibold
    if sm: sm_script = re.sub(r"line: on \? '#1F4FB8' : 'transparent', weight: on \? '700' : '500'", "line: on ? '#30B0C0' : 'transparent', weight: on ? '600' : '600'", sm.group(2))
    else: sm_script = ''
    # (v3.0.0: the Overview's script is replaced by tools/cs_pages/Main.js, which draws paired tiles from the data; the design script's figures are not used)
    pages[f.stem.replace('.dc', '')] = {'title': html.unescape(title), 'tpl': restructure(f.stem.replace('.dc', ''), atlas(body, styles=True)), 'css': atlas(css), 'script': atlas(sm_script), 'props': props}
assert all(p in pages for p, _ in NAV), 'missing a top-level page'
design.bind(pages)
# The freemium profile's Fee-paying share tile reads like the Overview's Fee paying tile: the percentage, then the number of fee-paying reports beside it (profile field feeYes).
_num = "font-family: Montserrat, Inter, system-ui, 'Segoe UI', sans-serif; font-size: 24px; font-weight: 650; letter-spacing: -0.02em; line-height: 1.1; color: {{k.pairColor}}"
_cap = 'font-size: 11px; font-weight: 600; color: #6B7689'
_pair = ('<template data-sc="if" value="{{k.hasPair}}"><div style="display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: end">'
         '<div style="display: flex; flex-direction: column; gap: 2px; min-width: 0"><span style="' + _num + '">{{k.p1n}}</span><span style="' + _cap + '">{{k.p1l}}</span></div>'
         '<div style="display: flex; flex-direction: column; gap: 2px; min-width: 0; padding-left: 12px; border-left: 1px solid #E3E8EF"><span style="' + _num + '">{{k.p2n}}</span><span style="' + _cap + '">{{k.p2l}}</span></div>'
         '</div></template>')
_pt = pages['Portfolio']
_at = _pt['tpl'].index('list="{{kpis}}"')
_m = re.compile(r'<div style="(font-family: Montserrat[^"]*line-height: 1\.15[^"]*)">\{\{k\.value\}\}</div>').search(_pt['tpl'], _at)
assert _m and _m.start() - _at < 2000, 'Portfolio tile value line not found'
_pt['tpl'] = _pt['tpl'][:_m.start()] + _pair + '<div style="' + _m.group(1) + '; display: {{k.valueDisplay}}">{{k.value}}</div>' + _pt['tpl'][_m.end():]
_tile = re.compile(r"var tile = function \(label, value, sub, badge, color\) \{ return \{ label: label, value: value, sub: sub, badge: badge \|\| 'Period', color: color \|\| '#232A42' \}; \};")
assert len(_tile.findall(_pt['script'])) == 1, 'Portfolio tile helper not found'
_pt['script'] = _tile.sub(lambda m: "var tile = function (label, value, sub, badge, color) { return { label: label, value: value, sub: sub, badge: badge || 'Period', color: color || '#232A42', hasPair: false, valueDisplay: 'block', pairColor: color || '#232A42' }; };\n  "
                          "var pairTile = function (t, a, al, b, bl) { t.hasPair = true; t.valueDisplay = 'none'; t.p1n = a; t.p1l = al; t.p2n = b; t.p2l = bl; return t; };", _pt['script'], 1)
_fee = re.compile(r"tile\('Fee-paying share', feeO \+ '%', ('Minimum '[^;]*?), 'Period', '#8A3B00'\)")
assert len(_fee.findall(_pt['script'])) == 1, 'Portfolio Fee-paying share tile not found'
_pt['script'] = _fee.sub(lambda m: "pairTile(tile('Fee-paying share', feeO + '%', " + m.group(1) + ", 'Period', '#8A3B00'), feeO + '%', 'Fee paying', ((P.feeYes || [])[o] == null ? '\u2013' : Number(P.feeYes[o]).toLocaleString('en-GB')), 'Reports')", _pt['script'], 1)
pages['Settings']['tpl'], pages['Settings']['script'] = cs_settings.apply(pages['Settings']['tpl'], pages['Settings']['script'])   # Expansion review settings; Save settings is Atlas's header button
pages['Account']['tpl'], pages['Account']['script'] = cs_bind.add_expansion_to_account(pages['Account']['tpl'], pages['Account']['script'])   # contract size and expansion block on the profile
_cp = pathlib.Path(__file__).resolve().parent / 'cs_pages'
pages['Expansion'] = cs_bind.expansion_page(pages['Conversion']['tpl'], (_cp / 'Expansion.html').read_text(), (_cp / 'Expansion.js').read_text(), (_cp / 'Main.js').read_text())
pages['ExpansionOffset'] = dict(pages['Expansion'], title='Expansion', script=pages['Expansion']['script'].replace("var VIEW = 'growth';", "var VIEW = 'offset';", 1))   # the Fee offset view is its own page
PARENT['ExpansionOffset'] = 'Expansion'
NAV.append(('Expansion', 'Expansion'))   # a page of its own, after Freemium conversion
cs_bind.fix_profile_figures(pages)   # empty values on a profile read as dashes, not NaN% or null
cs_bind.yearly_portfolio(pages)   # the five tiles also give the year so far
cs_bind.month_names_in_text(pages)   # the wording names the month chosen, not October
cs_bind.month_aware_profiles(pages)   # the Period dropdown on the practice pages lists every month and moves the figures
pages['Finance']['tpl'] = cs_bind.finance_tiles_first(pages['Finance']['tpl'])   # headline tiles above the charts
pages['Finance']['tpl'], pages['Finance']['script'] = cs_bind.fix_cover_chart(pages['Finance']['tpl'], pages['Finance']['script'])   # the 'Covered each month' bars scale to the data and follow the number of months
pages['Finance']['tpl'], pages['Finance']['script'] = cs_bind.cover_empty_state(pages['Finance']['tpl'], pages['Finance']['script'])   # says why when there is no subscription to compare
pages['Practices']['tpl'], pages['Practices']['script'] = cs_bind.wire_practice_csv(pages['Practices']['tpl'], pages['Practices']['script'])   # Download table (CSV) saves the table
pages['Main']['tpl'] = cs_bind.customer_health_cards(pages['Main']['tpl'])   # four cards of bar rows, like the rest of the page
cs_bind.chart_row_columns(pages)   # the chart row lines up with the tile columns above
cs_bind.compact_snapshot(pages)   # tighter Account snapshot rows, link at the top right
cs_bind.report_type_columns(pages)   # Report types: submitted, completed and rejected per type
cs_bind.practice_tasks_tile(pages)   # a Tasks tile in the chart row
cs_bind.usage_label(pages)   # 'Adering to contact' (HubSpot's spelling) reads Adhering to contract
cs_bind.hide_period_on_data_quality(pages)   # no Period bar on the Data quality tab
cs_bind.fee_chart_scale(pages)   # the fee-paying share chart scales to its data
cs_bind.profile_glance_full_width(pages)   # the 'at a glance' text uses the card's width
pages['Main']['tpl'] = cs_bind.segs_columns(pages['Main']['tpl'])   # the pilot tile's four health statuses
pages['Main']['tpl'] = cs_bind.add_other_senders(cs_bind.bind_period_select(pages['Main']['tpl']))   # the Period dropdown lists every month; practices and other senders are listed apart
pages['Practices']['script'] = cs_bind.month_aware_practices(pages['Practices']['script'])   # All practices follows the chosen month
pages['Practices']['tpl'], pages['Practices']['script'] = cs_bind.yearly_practices(pages['Practices']['tpl'], pages['Practices']['script'])   # the year so far beside the month's columns
pages['Main']['tpl'] = cs_bind.wire_attention_filters(cs_bind.label_report_type_columns(pages['Main']['tpl']))   # the attention pills filter the list; the type-mix header names the period
pages['Main']['tpl'] = cs_bind.fit_month_chart(pages['Main']['tpl'])   # the Overview's monthly chart takes any number of months (Nov wrapped under Jan, Dec would too)
cs_bind.gross_labels(pages)   # every figure still gross says Gross; the Freemium fees tile is net
cs_bind.no_reports_wording(pages)   # no reports: say so, no breach or review warning
cs_bind.historic_label(pages)
cs_bind.pum_drill(pages)   # the PuM by product click lists exactly the practices the row counts
cs_bind.profile_ytd(pages)
cs_bind.practice_revenue(pages)
cs_bind.quick_wins(pages)   # texts, alignment, chart fill
cs_bind.tables_b(pages)   # one table style: code under the name, fixed widths, pills; the pilot tile line
cs_bind.timeline_labels(pages)   # contract timeline labels do not overlap
cs_bind.pilots_layout(pages)   # Overview pilots, renewals and churn: tiles, no gap, table widths
cs_bind.profile_chart_key(pages)   # profile: hover and a working key on the monthly reports chart
cs_bind.cover_note(pages)   # the coverage chart says when it shows fewer months than since go-live
cs_bind.revenue_fees_tiles(pages)   # revenue: the fees-vs-subscription cards and the coverage chart as two tiles
cs_bind.hover_tips(pages)   # styled hover boxes on the month charts
cs_bind.sar_layout(pages)   # SAR only profile: Requests outside the plan, Tasks and Report types change places
cs_bind.sar_sentence(pages)   # SAR only summary sentence
cs_bind.deal_links(pages)   # deal IDs open the deal in HubSpot
cs_bind.account_details(pages)   # Sage codes; service history live status and dates
cs_bind.dq_service_link(pages)   # a second HubSpot link on a Data quality row
cs_bind.practices_filters(pages)   # All practices: multi-select filters, ICB and federation, network search
cs_bind.renewals_and_links(pages)   # renewals pilot columns; month chart and warning links
for k, v in {'Export': 'All reports', 'ExportSar': 'SAR only', 'ExportFreemium': 'Freemium', 'ExportPayg': 'Pay as you go'}.items():
    pages[k]['title'] = 'ReportSure practice report – ' + v
cs_bind.check_no_figures(pages, design.FIGURES)
data_to = None   # the period and the data date come from the 'meta' dataset of each sync
bundle = {'nav': [{'v': p, 'label': l} for p, l in NAV], 'parent': PARENT, 'pages': pages, 'dataTo': data_to, 'data': 'datasets', 'version': 2}
(out / '_dc.json').write_text(json.dumps(bundle, separators=(',', ':')))
shell = '''<!DOCTYPE html>
<html lang="en" data-dashboard="cs" data-embedded>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>Customer Success</title>
<link rel="stylesheet" href="../shell.css">
<link rel="stylesheet" href="../cs.css">
<style id="dc-helmet"></style>
<script src="../runtime-dc.js"></script>
</head>
<body>
<div id="dx-status" class="dx-status" role="status" aria-live="polite"></div>
<div id="dash-root" class="dc-page"></div>
</body>
</html>
'''
shell_file = root / 'dashboards' / 'cs' / 'index.html'
if shell_file.exists():   # the cache tags (?v=...) on the shell's files are edited by hand when a file changes: a rebuild keeps them
    for url, tag in re.findall(r'(?:href|src)="([^"?]+)\?(v=[^"]+)"', shell_file.read_text()):
        shell = shell.replace(f'"{url}"', f'"{url}?{tag}"')
shell_file.write_text(shell)
print(f'bundle -> {out / "_dc.json"} ({(out / "_dc.json").stat().st_size:,} bytes, {len(pages)} pages, no data: the pages read the synced datasets); shell -> dashboards/cs/index.html')
