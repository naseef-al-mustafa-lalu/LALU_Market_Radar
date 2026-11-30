#!/usr/bin/env python3
"""Build the Sales performance dashboard for Atlas.

    python tools/build_sales_dashboard.py <source folder holding page.html, app.js, notes.js> [<output folder>]

Writes two things:
  1. dashboards/sales/index.html   a generic shell (committed): theme, d3, the runtime and an empty page. No business content.
  2. <output folder>/_page.json    the dashboard itself (markup, styles and scripts), default ./build/sales. NOT committed:
     it holds targets, assumptions and HubSpot ids. tools/publish_dashboard.py stores it in Supabase next to the datasets and the
     page loads it after sign-in, so none of it is ever served from the public repo or GitHub Pages.
The dashboard code itself is not edited."""
import json, pathlib, re, sys

src = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '.')
root = pathlib.Path(__file__).resolve().parent.parent
bundle = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else root / 'build' / 'sales'
shell_dir = root / 'dashboards' / 'sales'
bundle.mkdir(parents=True, exist_ok=True); shell_dir.mkdir(parents=True, exist_ok=True)

page = (src / 'page.html').read_text()
# Browser-compatibility fix: the line chart groups its dots with the selector 'circle.' + <colour without symbols>.
# With a palette colour that starts with a digit (e.g. #2a9d8f) that is not a valid CSS selector and the chart throws.
# Prefixing the class with a letter keeps the same (empty) selection and removes the error; nothing else changes.
SEL = "selectAll('circle.' + col.replace("
assert page.count(SEL) == 1, 'dot selector not found exactly once'
page = page.replace(SEL, "selectAll('circle.c' + col.replace(")

# page.html = styles + markup + scripts (one inline library script, then notes.js, then app.js); split them, keeping the order
scripts, files = [], {'notes.js': (src / 'notes.js').read_text(), 'app.js': (src / 'app.js').read_text()}
for m in re.finditer(r'<script([^>]*)>([\s\S]*?)</script>', page):
    ref = re.search(r'src="([^"]+)"', m.group(1))
    scripts.append(files[ref.group(1)] if ref else m.group(2))
assert len(scripts) >= 3, 'expected the inline library script, notes.js and app.js (plus any page scripts after them)'
markup = re.sub(r'<script[\s\S]*?</script>', '', page)
(bundle / '_page.json').write_text(json.dumps({'html': markup, 'scripts': scripts}, separators=(',', ':')))

shell = '''<!DOCTYPE html>
<html lang="en" data-dashboard="sales" data-embedded>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>Sales performance</title>
<link rel="stylesheet" href="../shell.css">
<script src="../../assets/vendor/d3-7.min.js"></script>
<script src="../runtime.js"></script>
</head>
<body>
<div id="dx-status" class="dx-status" role="status" aria-live="polite"></div>
<div id="dash-root"></div>
</body>
</html>
'''
(shell_dir / 'index.html').write_text(shell)
print('shell  ->', shell_dir / 'index.html', f'({len(shell)} bytes, generic)')
print('bundle ->', bundle / '_page.json', f'({(bundle / "_page.json").stat().st_size:,} bytes, publish with tools/publish_dashboard.py; do not commit)')
