#!/usr/bin/env python3
"""Build the Customer Success dashboard for Atlas from its design-component pages (.dc.html).

    python tools/build_cs_dashboard.py <folder with the .dc.html pages> [<output folder>]

Writes dashboards/cs/index.html (a generic shell, committed) and <output>/_dc.json (default build/cs), the pages with their
data, which tools/publish_dashboard.py stores in Supabase (dashboard 'cs'). The bundle holds practice revenue, so it is never
committed. The pages are not rewritten: only fonts, the base greys and the logo are mapped to Atlas's, and their own header
is hidden inside Atlas (Atlas shows the pages in its second row)."""
import html, json, pathlib, re, sys

src = pathlib.Path(sys.argv[1]); root = pathlib.Path(__file__).resolve().parent.parent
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
    if name == 'ExportSar': t = sar_upgrade_page(t, SAR_FIN)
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

def sar_finance(src):
    """The SAR only sample practice's fee figures, from the Revenue & invoicing profile data (the same numbers the profile shows)."""
    s = (src / 'Finance.dc.html').read_text(); i = s.find('"sar":{"key":"sar"'); seg = s[i:i + 9000]
    num = lambda k: float(re.search('"' + k + '":(-?[0-9.]+)', seg).group(1))
    conv = re.search(r'"conv":\{([^}]*)\}', seg).group(1); cv = lambda k: float(re.search('"' + k + '":(-?[0-9.]+)', conv).group(1))
    return {'gross': num('grossYtd'), 'credit': num('creditYtd'), 'feeN': int(num('ytdFee')), 'n': int(num('ytdN')), 'avg': cv('avgRev'), 'sub': cv('dsub'), 'pct': cv('pct'), 'after': cv('uplift')}

def sar_upgrade_page(t, fin):
    """SAR only practice report: a second A4 page making the case for an All reports plan, from the figures on page 1."""
    money = lambda v: ('−' if v < 0 else '') + '£' + format(round(abs(v)), ',')
    head = re.search(r'<header[\s\S]*?</header>\s*<div style="height: 5px; background: #3FD8C2"></div>', t).group(0)
    head = re.sub(r'(<span style="font-size: 13px; color: #C9D3E0">)[^<]*(</span>)', r'\1Why an All reports plan would suit you\2', head, count=1)
    t = t.replace('Page 1 of 1', 'Page 1 of 2')
    old = 'An All reports plan would cover them: indicative £402 a month, against £252 for SAR only at your list size of 5,030.'
    assert old in t, 'page 1 plan sentence not found'
    t = t.replace(old, 'An All reports plan would cover them: indicative ' + money(fin['sub']) + ' a month, or ' + money(fin['after']) + ' after your average report fees, against £252 for SAR only at your list size of 5,030. See page 2.')
    H2 = 'margin: 0; font-size: 14px; font-weight: 700; color: #1E6B5D'
    P = 'margin: 0; font-size: 11.5px; line-height: 1.55; color: #2C4A44'
    tile = lambda lab, big, sub: ('<div style="background: #E9F7F3; border-radius: 10px; padding: 12px 14px; display: flex; flex-direction: column; gap: 4px"><span style="font-size: 10px; font-weight: 700; letter-spacing: 1.2px; color: #1E8A78">' + lab + '</span><span style="font-size: 24px; font-weight: 650; letter-spacing: -0.02em; color: #0B3F38; line-height: 1.1">' + big + '</span><span style="font-size: 11px; color: #3E6159">' + sub + '</span></div>')
    chip = lambda x, on: '<span style="display: inline-flex; align-items: center; height: 22px; padding: 0 10px; border-radius: 999px; font-size: 11px; font-weight: 600; ' + ('background: #116A5E; color: #FFFFFF' if on else 'background: #FFFFFF; color: #116A5E; border: 1px solid #9BB8B1') + '">' + x + '</span>'
    why = lambda title, text: '<div style="display: flex; gap: 10px; align-items: flex-start"><span style="flex: 0 0 auto; width: 18px; height: 18px; border-radius: 50%; background: #3FD8C2; color: #0B3F38; font-size: 12px; font-weight: 800; display: grid; place-items: center; margin-top: 1px">✓</span><div><p style="margin: 0 0 2px; font-size: 12px; font-weight: 700; color: #0B3F38">' + title + '</p><p style="' + P + '">' + text + '</p></div></div>'
    page2 = ('<div style="width: 794px; height: 1123px; box-sizing: border-box; background: #FFFFFF; font-family: Montserrat, \'Helvetica Neue\', Arial, sans-serif; color: #17302B; display: flex; flex-direction: column; overflow: hidden">' + head
      + '<main style="flex: 1 1 auto; padding: 22px 48px 0; display: flex; flex-direction: column; gap: 16px">'
      + '<section style="display: flex; flex-direction: column; gap: 8px"><h2 style="' + H2 + '; font-size: 16px">You already send us more than SARs</h2>'
      + '<p style="' + P + '; font-size: 12.5px">Your SAR only plan covers subject access requests. But nearly half of the reports you sent this year were other types: <b>22 of 46</b>. In October, <b>3 of your 4 reports</b> were outside your plan. An All reports plan covers every report type you send, so nothing sits outside it.</p></section>'
      + '<section style="display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px">'
      + tile('NOT SAR THIS YEAR', '48%', '22 of the 46 reports you sent') + tile('OUTSIDE YOUR PLAN', '10 reports', 'other report types since 24 March') + tile('IN OCTOBER', '3 of 4', 'reports were not subject access requests') + '</section>'
      + '<section style="background: #E9F7F3; border-radius: 10px; padding: 14px 16px; display: flex; flex-direction: column; gap: 10px"><h2 style="' + H2 + '">One plan for every report type</h2>'
      + '<div style="display: flex; flex-wrap: wrap; gap: 6px">' + ''.join(chip(x, x == 'SAR') for x in ['SAR', 'DWP – Health Assessment', 'PIP', 'UC &amp; ESA', 'MoD', 'Insurance', 'Other types']) + '</div>'
      + '<p style="' + P + '">Today your plan covers SAR (filled). All reports covers every type above, including the MoD and other requests you sent in October.</p></section>'
      + '<section style="display: grid; grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr); gap: 14px">'
      + '<div style="background: #E9F7F3; border-radius: 10px; padding: 14px 16px; display: flex; flex-direction: column; gap: 8px"><h2 style="' + H2 + '">What it would really cost you</h2>'
      + '<div style="display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap"><span style="font-size: 30px; font-weight: 700; letter-spacing: -0.02em; color: #0B3F38; line-height: 1">' + money(fin['after'] - 252) + '</span><span style="font-size: 12.5px; font-weight: 600; color: #0B3F38">a month more than SAR only, after your report fees</span></div>'
      + '<p style="margin: 0; font-size: 11px; color: #3E6159">Before fees the difference would be ' + money(fin['sub'] - 252) + ' a month.</p>'
      + '<div style="display: grid; grid-template-columns: 1fr auto; gap: 5px 12px; font-size: 11px; color: #2C4A44; border-top: 1px solid #CFEFE8; padding-top: 8px">'
      + '<span>All reports</span><span>' + money(fin['sub']) + '</span>'
      + '<span>Less your report fees (average)</span><span style="color: #1E8A78">−' + money(fin['avg']) + '</span>'
      + '<b>All reports after fees</b><b>' + money(fin['after']) + '</b>'
      + '<span>SAR only, today</span><span>£252</span></div>'
      + '<p style="margin: 0; font-size: 10.5px; line-height: 1.5; color: #3E6159">Indicative prices at your list size of 5,030 patients. Fees are this year’s monthly average and will vary with the requests you send.</p></div>'
      + '<div style="background: #0B3F38; border-radius: 10px; padding: 14px 16px; display: flex; flex-direction: column; gap: 8px; color: #FFFFFF"><span style="font-size: 10px; font-weight: 700; letter-spacing: 1.2px; color: #3FD8C2">REPORT FEES PAY TOWARDS IT</span>'
      + '<p style="margin: 0; font-size: 24px; font-weight: 650; letter-spacing: -0.02em">' + money(fin['avg']) + ' <span style="font-size: 13px; font-weight: 500; color: #CFEFE8">a month · ' + ('%g' % round(fin['pct'])) + '% of the plan</span></p>'
      + '<p style="margin: 0; font-size: 12px; line-height: 1.55">On All reports every report fee goes to your practice. Your fee-paying reports earned ' + money(fin['gross'] + fin['credit']) + ' this year after credit notes (' + str(fin['feeN']) + ' of your ' + str(fin['n']) + ' reports), about ' + money(fin['avg']) + ' a month. More fee-paying requests would cover more of the plan.</p></div></section>'
      + '<section style="display: flex; flex-direction: column; gap: 12px"><h2 style="' + H2 + '">Why practices like yours move</h2>'
      + why('No deciding what is covered', 'Your team no longer has to check whether a request is a SAR before sending it. Every request goes through ReportSure.')
      + why('It covers what you already send', 'Since 24 March, 10 of your reports were other report types handled outside your plan. On All reports they would all have been included.')
      + why('One predictable monthly cost', 'A single plan price instead of managing other report types separately.') + '</section>'
      + '<section style="margin-top: auto; margin-bottom: 18px; border: 2px solid #3FD8C2; border-radius: 10px; padding: 14px 16px; display: flex; justify-content: space-between; align-items: center; gap: 16px"><div><p style="margin: 0 0 2px; font-size: 13px; font-weight: 700; color: #0B3F38">Next step</p><p style="' + P + '">Talk to your Customer Success manager about moving to an All reports plan. We will take you through the change and when it would start.</p></div></section>'
      + '</main><footer style="border-top: 2px solid #CFEFE8; padding: 12px 48px 18px; display: flex; justify-content: space-between; gap: 16px; font-size: 11px; color: #1E8A78"><span>Lalu · ReportSure</span><span>Figures from your ReportSure records · prices are indicative · Page 2 of 2</span></footer></div>')
    return t.rstrip() + '\n' + page2 + '\n'

SAR_FIN = sar_finance(src)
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
    if f.stem.startswith('Main'):   # Renewals due: renewals and PuM side by side, like the Sales dashboard's PuM won tile
        sm_script, n = re.subn(r"\{ label: 'Renewals due', value: '(\d+)', sub: '([\d,]+) patients · ", r"{ label: 'Renewals due', pairColor: '#232A42', valueDisplay: 'none', hasValue: false, hasPair: true, p1n: '\1', p1l: 'Renewals', p2n: '\2', p2l: 'PuM', value: '\1', sub: '", sm_script)
        assert n == 2, 'Renewals due tiles not found'
        PAIRS = [   # (exact tile text, figure 1 caption, figure 2, figure 2 caption, new line below)
            ("{ label: 'Services churned', value: '1', sub: '7,044 patients · Sep 1 · 49 so far in 2026'", 'Services', '7,044', 'PuM', 'Sep 1 · 49 so far in 2026'),
            ("{ label: 'Fee paying', value: '38%', sub: '2,945 reports · 472 not recorded'", 'Fee paying', '2,945', 'Reports', '472 not recorded'),
            ("{ label: 'Fee paying', value: '38%', sub: '2,945 reports \\u00b7 472 not recorded'", 'Fee paying', '2,945', 'Reports', '472 not recorded'),
            ("{ label: 'Patients under management', value: '3.74m', sub: '284 companies · 1.50m on subscription (40.1%)'", 'PuM', '284', 'Practices', '1.50m on subscription (40.1%)'),
            ("{ label: 'Leaving on 31st Jan', value: '46', sub: '501,272 patients · GP eMR Conversion stage'", 'Services', '501,272', 'PuM', 'GP eMR Conversion stage'),
            ("{ label: 'ACV lost', value: '£116,014', sub: '512,843 patients across 44 churned services'", 'ACV lost', '512,843', 'PuM', 'across 44 churned services'),
        ]
        for old, c1, n2, c2, sub in PAIRS:
            assert sm_script.count(old) == 1, 'tile not found: ' + old[:50]
            v = re.search(r"value: '([^']*)'", old).group(1); lab = re.search(r"label: '([^']*)'", old).group(1)
            sm_script = sm_script.replace(old, "{ label: '" + lab + "', pairColor: '" + ('#8A3B00' if lab in ('Leaving on 31st Jan', 'ACV lost') else '#232A42') + "', valueDisplay: 'none', hasValue: false, hasPair: true, p1n: '" + v + "', p1l: '" + c1 + "', p2n: '" + n2 + "', p2l: '" + c2 + "', value: '" + v + "', sub: '" + sub + "'")
    pages[f.stem.replace('.dc', '')] = {'title': html.unescape(title), 'tpl': restructure(f.stem.replace('.dc', ''), atlas(body, styles=True)), 'css': atlas(css), 'script': atlas(sm_script), 'props': props}
assert all(p in pages for p, _ in NAV), 'missing a top-level page'
data_to = (re.search(r'Data to (\d{1,2} \w{3} \d{4})', pages['Main']['tpl']) or [None, None])[1]
bundle = {'nav': [{'v': p, 'label': l} for p, l in NAV], 'parent': PARENT, 'pages': pages, 'dataTo': data_to}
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
(root / 'dashboards' / 'cs' / 'index.html').write_text(shell)
print(f'bundle -> {out / "_dc.json"} ({(out / "_dc.json").stat().st_size:,} bytes, {len(pages)} pages, data to {data_to}); shell -> dashboards/cs/index.html')
