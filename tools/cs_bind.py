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
