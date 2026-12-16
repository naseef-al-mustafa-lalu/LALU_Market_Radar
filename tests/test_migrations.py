"""Guards on supabase/migrations: a file name is <14 digits>_<snake_case>.sql, the number (the last six digits of the stamp) is unique, and every file starts with a comment that says what it does.
Four older files have no header comment (listed below); a new file without one fails."""
import os
import re

DIR = os.path.join(os.path.dirname(__file__), "..", "supabase", "migrations")
NO_HEADER_BEFORE_THIS_GUARD = {"20261013000002_patient_counts.sql", "20261027000053_contact_import_functions.sql", "20261111000085_contact_status.sql", "20261216000167_snapshot_prune_keep_unchanged_rows.sql"}


def _files():
    return sorted(f for f in os.listdir(DIR) if not f.startswith("."))


def test_migration_file_names_follow_the_pattern():
    bad = [f for f in _files() if not re.fullmatch(r"\d{14}_[a-z0-9_]+\.sql", f)]
    assert not bad, "migration file names must be <14 digits>_<name>.sql: %s" % bad


def test_migration_numbers_are_unique():
    seen = {}
    for f in _files():
        seen.setdefault(re.match(r"\d{8}(\d{6})_", f).group(1), []).append(f)
    clashes = {n: fs for n, fs in seen.items() if len(fs) > 1}
    assert not clashes, "two migrations share a number (apply order would be ambiguous): %s" % clashes


def test_every_new_migration_starts_with_a_comment():
    missing = []
    for f in _files():
        with open(os.path.join(DIR, f), encoding="utf-8") as fh:
            first = next((ln.strip() for ln in fh if ln.strip()), "")
        if not first.startswith("--") and f not in NO_HEADER_BEFORE_THIS_GUARD:
            missing.append(f)
    assert not missing, "start these migrations with a -- comment that says what they do: %s" % missing


def test_the_legacy_exception_list_only_names_files_that_exist():
    assert NO_HEADER_BEFORE_THIS_GUARD <= set(_files())
