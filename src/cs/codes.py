"""Which practice a report deal or a service belongs to, from the codes on its company (owner rule, CS feedback stage 1).

- A report deal's practice is its ops company's GP Practice Code; when that is empty, its ODS code.
- A branch-site code (six characters then three digits, e.g. B83033001) rolls up to its practice (the first six characters, B83033); any other code is used as it is (Y00445, M8L6R ...).
- A closed or merged practice's code goes to its successor, from the NHS closures and mergers Atlas holds (gp_practices.merged_into). A chain of successors is followed to its end (at most
  ten steps, a loop stops where it is).
- When both codes exist and point to different practices after those steps, the practice follows the GP Practice Code and the company is a "Practice code conflict" (Data quality).
- Services: the same roll-up and successor mapping on the sales company's GP ODS Code.
No patient data: these are practice and company codes only."""
import re

BRANCH = re.compile(r"^([A-Z0-9]{6})([0-9]{3})$")
EMPTY = {"", "(No value)", "None", "nan"}
MAX_STEPS = 10


def clean(code):
    """A code as the practice key: trimmed, upper case, '' when there is none."""
    s = str(code if code is not None else "").strip().upper()
    return "" if s in {x.upper() for x in EMPTY} else s


def resolve(code, successors=None):
    """The practice a code belongs to: branch roll-up, then the successor chain. '' when the code is empty."""
    c = clean(code)
    if not c:
        return ""
    m = BRANCH.match(c)
    if m:
        c = m.group(1)
    seen = {c}
    succ = successors or {}
    for _ in range(MAX_STEPS):
        nxt = clean(succ.get(c))
        if not nxt or nxt in seen:
            break
        m = BRANCH.match(nxt)
        c = m.group(1) if m else nxt
        if c in seen:
            break
        seen.add(c)
    return c


def deal_practice(gp_practice_code, ods_code, successors=None):
    """-> (practice, conflict): the GP Practice Code's practice, else the ODS code's; conflict when both exist and resolve to different practices."""
    gp, ods = resolve(gp_practice_code, successors), resolve(ods_code, successors)
    return (gp or ods), bool(gp and ods and gp != ods)
