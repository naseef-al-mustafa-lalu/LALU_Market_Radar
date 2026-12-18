"""Customer Success Settings page: what the build adds to the design's page.

Two additions, both kept out of the generic helpers in cs_bind.py:
  * the Expansion review section (growth to flag, wait, and for each fee-offset priority group where it starts and the fee uplift to propose), saved with the other settings under 'expand';
  * the hand-over to Atlas: the page has no Save button of its own. Atlas shows one in its Settings header (the same on every tab) and sends 'cs-save' to the frame; the page exposes its save as
    window.__csDoSave and tells Atlas how it went.
apply(tpl, script) -> (tpl, script) does both and refuses to run if the design's anchors are not each found once."""
import re
import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from src.cs.expansion import DEFAULTS, OFFSET_TIERS   # noqa: E402  (the one place the defaults live)

# (key, default, whole number?) in the order they appear in the saved settings
_n = lambda v: int(v) if float(v).is_integer() else v   # noqa: E731  150.0 -> 150 in the page script
EXPAND_FIELDS = (("pct", _n(DEFAULTS["pct"]), False), ("months", _n(DEFAULTS["months"]), True), ("off1", _n(OFFSET_TIERS[0]), False), ("off2", _n(OFFSET_TIERS[1]), False),
                 ("up1", 0, False), ("up2", 0, False), ("up3", 0, False))

CARD = ("background: #FFFFFF; border: 1px solid #E3E8EF; border-radius: 14px; box-shadow: 0 1px 2px rgba(16,24,40,.05), 0 1px 3px rgba(16,24,40,.04); "
        "padding: 24px 28px; display: flex; flex-direction: column; gap: 18px")
HEADING = "margin: 0; font-family: Montserrat, Inter, system-ui, 'Segoe UI', sans-serif; font-size: 18px"
INPUT = "height: 36px; width: 88px; box-sizing: border-box; border: 1px solid #E3E8EF; border-radius: 8px; padding: 0 10px; font: inherit; font-size: 14px; color: #232A42"
MUTED = "color: #5B6678"


def _cap(key):
    return key[0].upper() + key[1:]


def number(key, whole=False):
    """One number input bound to expand.<key> (the page script supplies expand<Key> and setExpand<Key>)."""
    return (f'<input type="number" min="0" step="{1 if whole else 0.5}" value="{{{{expand{_cap(key)}}}}}" onChange="{{{{setExpand{_cap(key)}}}}}" style="{INPUT}">')


def _text(s):
    return f'<span style="{MUTED}">{s}</span>'


def _row(label, *cells):
    """A labelled row of inline cells: text and inputs."""
    return (f'<div style="display: flex; flex-wrap: wrap; align-items: center; gap: 10px 14px; font-size: 14px"><span style="flex: 0 0 170px; font-weight: 600">{label}</span>'
            + "".join(cells) + "</div>")


def _groups():
    """The fee-offset priority groups as a grid: where each starts (Priority 3 always starts at 100%) and the uplift to propose."""
    head = lambda text: f'<span style="font-size: 12px; font-weight: 600; {MUTED}">{text}</span>'   # noqa: E731
    cell = lambda *parts: '<div style="display: flex; align-items: center; gap: 8px; font-size: 14px">' + "".join(parts) + "</div>"   # noqa: E731
    rows = [("Priority 1", cell(number("off1"), _text("% covered or more")), cell(number("up1"), _text("%"))),
            ("Priority 2", cell(number("off2"), _text("% up to Priority 1")), cell(number("up2"), _text("%"))),
            ("Priority 3", cell(_text("100% up to Priority 2")), cell(number("up3"), _text("%")))]
    grid = ('<div style="display: grid; grid-template-columns: 90px minmax(0, 1fr) auto; gap: 12px 16px; align-items: center">'
            + head("Group") + head("Starts at, of the subscription covered") + head("Fee uplift to propose"))
    return grid + "".join(f'<span style="font-size: 14px; font-weight: 600">{name}</span>{start}{up}' for name, start, up in rows) + "</div>"


def section():
    """The Expansion review card, placed before 'Report status mapping'."""
    intro = ('A subscription customer is flagged for a contract review when the NHS list is above the size it signed for by this much, once the waiting months since the contract start have passed. '
             "The Expansion page and each practice&rsquo;s Account &amp; health tab use these.")
    offset = ("Practices whose report fees have covered the whole subscription since go-live are grouped by how far above 100% they are. Set where Priority 1 and 2 start and the fee uplift "
              "to propose to each group; 0 leaves a group out. The Fee offset above 100% page uses these.")
    p = lambda text: f'<p style="margin: 0; font-size: 14px; color: #3D4752">{text}</p>'   # noqa: E731
    stack = lambda *rows: '<div style="display: flex; flex-direction: column; gap: 10px">' + "".join(rows) + "</div>"   # noqa: E731
    tile = lambda title, *parts: ('<div style="border: 1px solid #E3E8EF; border-radius: 12px; background: #F8FAFC; padding: 18px 20px; display: flex; flex-direction: column; gap: 14px; min-width: 0; align-self: start">'   # noqa: E731
                                  f'<h3 style="margin: 0; font-size: 15px; font-weight: 650">{title}</h3>' + "".join(parts) + "</div>")
    return (f'<section id="expansion" aria-labelledby="h-expansion" style="{CARD}">\n<h2 id="h-expansion" style="{HEADING}">Expansion review</h2>\n'
            '<div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(380px, 1fr)); gap: 16px; align-items: start">\n'
            + tile("Contract review", p(intro), stack(_row("Growth to flag", number("pct"), _text("% above the signed size")), _row("Wait after the contract starts", number("months", True), _text("months")))) + "\n"
            + tile("Fee offset above 100%", p(offset), _groups()) + "\n</div>\n</section>\n\n")


def script_values():
    """The page script's values and setters for every expand.* field, written once as a loop (the template reads expand<Key> and calls setExpand<Key>)."""
    fields = ", ".join(f"['{k}', {d}{', 1' if whole else ''}]" for k, d, whole in EXPAND_FIELDS)
    return ("  const expandVals = {};\n"
            f"  [{fields}].forEach(function (f) {{\n"
            "    const K = f[0].charAt(0).toUpperCase() + f[0].slice(1);\n"
            "    expandVals['expand' + K] = (st.expand || {})[f[0]] == null ? f[1] : st.expand[f[0]];\n"
            "    expandVals['setExpand' + K] = function (e) { const n = f[2] ? parseInt(e.target.value, 10) : parseFloat(e.target.value); self.setState({ expand: Object.assign({}, st.expand, { [f[0]]: n || 0 }) }); };\n"
            "  });\n")


# anchors in the design's Settings page (each must be found once)
STATE = "minShare: 60, review: 8, mx: [], tasks: [] }"
SAVE_CALL = "minShare: st.minShare, review: st.review, mx: st.mx, tasks: st.tasks })"
RETURN = "  return {\n    saveSettings: save,"
SAVED = "self.setState({ saved: r && r.error ? 'Not saved: ' + r.error : 'Saved. The next sync uses these settings.' }); });"
SAVE_BUTTON = (' <template data-sc="if" value="{{canSave}}"><button type="button" onClick="{{saveSettings}}" style="height: 32px; padding: 0 14px; border-radius: 8px; border: 0; background: #232A42; color: #FFFFFF; '
               'font: inherit; font-size: 13px; font-weight: 600; cursor: pointer">Save settings</button> <span>{{savedText}}</span></template>')
SECTION_AT = '<section id="stages"'
MENU_AT = '<a href="#stages"'
MENU_ITEM = '<a href="#expansion" style="padding: 12px 12px; border-radius: 8px; font-size: 14px; text-decoration: none; color: #232A42">Expansion review</a>\n'
NOTIFY = ("var msg = r && r.error ? 'Not saved: ' + r.error : 'Saved. The next sync uses these settings.'; self.setState({ saved: msg }); "
          "try { window.parent.postMessage({ source: 'atlas-dashboard', dashboard: 'cs', type: 'save-state', text: msg, ok: !(r && r.error) }, location.origin); } catch (e) {} });")


def _once(text, anchors, what):
    bad = [a for a in anchors if text.count(a) != 1]
    if bad:
        raise AssertionError(f"the Settings {what} anchors were not found once")


def apply(tpl, script):
    _once(tpl, (SECTION_AT, MENU_AT, SAVE_BUTTON), "page")
    _once(script, (STATE, SAVE_CALL, RETURN, SAVED), "script")
    defaults = ", ".join(f"{k}: {d}" for k, d, _ in EXPAND_FIELDS)
    script = (script.replace(STATE, f"minShare: 60, review: 8, expand: {{ {defaults} }}, mx: [], tasks: [] }}", 1)
              .replace(SAVE_CALL, "minShare: st.minShare, review: st.review, expand: st.expand, mx: st.mx, tasks: st.tasks })", 1)
              .replace(SAVED, NOTIFY, 1)
              .replace(RETURN, script_values() + "  window.__csDoSave = save;\n  return {\n    ...expandVals,\n    saveSettings: save,", 1))
    tpl = _spacing(tpl)
    tpl = tpl.replace(SAVE_BUTTON, "", 1).replace(MENU_AT, MENU_ITEM + MENU_AT, 1).replace(SECTION_AT, section() + SECTION_AT, 1)   # a menu entry in page order, or the section shows under every tab
    return tpl, script


def _spacing(tpl):
    """Atlas-style spacing for the whole Settings page: roomier cards and gaps between them, and the report status buckets as tiles on a grid."""
    if "{{buckets}}" not in tpl:   # a page without the status mapping (the unit tests' small design) has none of these
        return tpl
    def once(text, old, new):
        if text.count(old) != 1:
            raise AssertionError("the Settings spacing anchor was not found once: " + old[:60])
        return text.replace(old, new)
    tpl = once(tpl, "flex: 999 1 640px; min-width: 0; display: flex; flex-direction: column; gap: 20px", "flex: 999 1 640px; min-width: 0; display: flex; flex-direction: column; gap: 24px")
    tpl = tpl.replace("padding: 20px; display: flex; flex-direction: column; gap: 14px", "padding: 24px 28px; display: flex; flex-direction: column; gap: 18px")   # every card
    tpl, c = re.subn(r'<div style="display: flex; flex-wrap: wrap; gap: 12px">(\s*<[^>]*list="\{\{buckets\}\}")', r'<div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 16px; align-items: start; margin-top: 10px">\1', tpl)
    if c != 1:
        raise AssertionError("the Settings status bucket row was not found once")
    i = tpl.index('list="{{buckets}}"')
    head, rest = tpl[:i], tpl[i:]
    m = re.search(r"flex: 1 1 220px; border: 1px solid (#\w+); border-radius: 10px; padding: 14px 16px; display: flex; flex-direction: column; gap: 6px; min-width: 0", rest)
    if not m:
        raise AssertionError("the Settings status bucket tile was not found")
    rest = rest[:m.start()] + f"border: 1px solid {m.group(1)}; border-radius: 12px; background: #F8FAFC; padding: 16px 20px; display: flex; flex-direction: column; gap: 8px; min-width: 0" + rest[m.end():]
    return head + rest
