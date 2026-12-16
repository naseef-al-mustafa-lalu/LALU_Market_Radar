"""One name per practice code, used on every Customer Success page and dataset (owner rule, CS feedback stage 1):
the Commercial practices (sales-portal company) name for that code, else the NHS name (gp_practices.practice_name); whitespace trimmed and collapsed.
A code with neither keeps the name the page had before (the ops company or service name), and Data quality lists it."""
import re

from .codes import resolve

_NAMES = {}


def collapse(n):
    return re.sub(r"\s+", " ", str(n if n is not None else "")).strip()


def build_names(companies, atlas, codes=()):
    """-> ({code: name}, stats). companies: the sales-portal companies table (Name, GP ODS Code, Company ID); atlas: {code: {'practice_name': NHS name}}; codes: every code the build uses."""
    names, commercial = {}, {}
    several = 0
    if len(companies):
        for _, r in companies.sort_values("Company ID").iterrows():
            c, nm = resolve(r["GP ODS Code"]), collapse(r["Name"])
            if c and nm and nm != "(No value)":
                if c in commercial:
                    several += 1
                    continue
                commercial[c] = nm
    names.update(commercial)
    nhs = 0
    for c in set(codes) | set(commercial):
        if c and c not in names:
            n = collapse(((atlas or {}).get(c) or {}).get("practice_name"))
            if n:
                names[c] = n
                nhs += 1
    return names, {"commercial": len(commercial), "nhs": nhs, "codes_with_several_companies": several, "no_name": len({c for c in codes if c and c not in names})}


def set_names(m):
    _NAMES.clear()
    _NAMES.update(m or {})


def name_of(code, fallback=""):
    """The practice's one name; the fallback (collapsed) when the code has no Commercial or NHS name."""
    return _NAMES.get(code) or collapse(fallback)
