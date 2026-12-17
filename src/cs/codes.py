"""Which practice a report deal or a service belongs to, from the codes on its company (owner rule, CS feedback stage 1).

- A report deal's practice is its ops company's GP Practice Code; when that is empty, its ODS code.
- A branch-site code (six characters then three digits, e.g. B83033001) rolls up to its practice (the first six characters, B83033); any other code is used as it is (Y00445, M8L6R ...).
- Services: the same branch roll-up on the sales company's GP ODS Code.
No successor mapping (owner decision): a closed or merged practice's code stays its own.
No patient data: these are practice and company codes only."""
import re

BRANCH = re.compile(r"^([A-Z0-9]{6})([0-9]{3})$")
EMPTY = {"", "(NO VALUE)", "NONE", "NAN"}


def clean(code):
    """A code as the practice key: trimmed, upper case, '' when there is none."""
    s = str(code if code is not None else "").strip().upper()
    return "" if s in EMPTY else s


def resolve(code):
    """The practice a code belongs to: the branch roll-up. '' when the code is empty."""
    c = clean(code)
    m = BRANCH.match(c)
    return m.group(1) if m else c


def deal_practice(gp_practice_code, ods_code):
    """The GP Practice Code's practice, else the ODS code's."""
    return resolve(gp_practice_code) or resolve(ods_code)
