# Release runbook

Two kinds of release: the **whole Atlas** (code, migrations, edge functions) and a **dashboard page** (the Sales page stored in the database). Never put business data in the repo or in a PR: counts only.

## 1. Whole Atlas release

1. `scripts/release/backup_live.sh <version>`: needs `SUPABASE_DB_URL`, the Supabase CLI and `pg_dump`. Creates `backups/<stamp>/` (not in git) and, last, after every dump and check has succeeded, the tag `pre-v<version>-<stamp>` and the branch `backup/pre-v<version>`. It stops if that branch already exists; a failed dump leaves no tag or branch, so re-run it. It prints whether the tag is signed: check the first real tag with `git verify-tag <tag>` (a signing helper in a sandbox can report "signed" without a key you control).
2. Migrations are applied by hand, in file order, as one script each (the SQL editor or `psql`); `supabase db push` is not used in this project. For a release that changes data or rules, write `supabase/rollback/<number>_down.sql` first and test it on a scratch database (see `supabase/rollback/test_168_down.sh`).
3. Edge functions: deploy only the changed ones, with the flag in the table below.
4. Update `VERSION` and `CHANGELOG.md` in the same PR.

### Edge functions and their JWT setting (checked against the live project on 16 Dec 2026)

`verify_jwt` is the setting on the live function; deploy with `supabase functions deploy <name>` for true, and `supabase functions deploy <name> --no-verify-jwt` for false. Getting it wrong breaks the callers.

| Function | verify_jwt | Deploy flag | In the repo |
|---|---|---|---|
| apollo-trigger | true | (none) | yes |
| hubspot-extras | true | (none) | yes |
| hubspot-push | true | (none) | yes |
| hubspot-sync-trigger | true | (none) | yes |
| invite-user | true | (none) | yes |
| neverbounce-trigger | true | (none) | yes |
| dashboard-sync-trigger | **false** | `--no-verify-jwt` | yes |
| job-clock | **false** | `--no-verify-jwt` | yes |
| jobs-feed | **false** | `--no-verify-jwt` | yes |
| neverbounce-clock | **false** | `--no-verify-jwt` | yes |
| trigger-patient-load | **false** | `--no-verify-jwt` | yes |
| tmp-publish-shadow | true | | **no: live only** |
| tmp-publish-v2 | true | | **no: live only** |

The two `tmp-publish-*` functions are deployed on the live project but are not in `supabase/functions/`. They look like leftovers from the publish step; review and remove them on purpose, not as part of a release.

## 2. Sales page release (the page code lives in the database: `dashboard_datasets`, dashboard `sales`, name `_page`)

The page is changed only by `tools/dashboard_sync/page_attribution.py`, through the workflow **Attribution page** (inputs `apply` 0/1, `dashboard`, `expect_version`, `compare`, `figures`) and checked by the workflow **Attribution check** (`mode=live`, read-only). No release without the user's explicit go.

1. **Check the live version**: `select version from dashboard_datasets where dashboard='sales' and name='_page'`. That number is `expect_version`; if it is not what you tested against, stop and re-test.
2. **Preview** (optional but the rule for new work): insert the preview dashboard row (`public.dashboards`: `sales_shadow`, care, commercial), copy the live datasets and page onto `sales_shadow`, run the workflow with `dashboard=sales_shadow`, `apply=1`, `expect_version=<its version>`, then `compare=1` (the outside-the-Marketing-tab diff must be empty apart from what the change says) and, if useful, `figures=1`. When the preview is released, delete the preview rows (datasets, snapshot rows, backup keys, the `dashboards` row).
3. **Backup**: the apply takes `page_backup_sales_<utc time>` itself and **protects** it (live only). For a labelled one, copy the page into `kv_state` as `page_backup_sales_<utc time>_<label>` and call `select public.protect_kv(key, reason, by)`.
4. **PR**: branch from main, full tests (`python -m pytest tests`), CI green, squash merge (the merge needs the user's explicit go).
5. **Patch**: run **Attribution page** on `main` with `dashboard=sales`, `apply=1`, `expect_version=<live version>`. The tool dry-runs, checks every script with `node --check`, backs up, bumps the version and prunes old backups.
6. **Attribution check**: run **Attribution check** with `mode=live`; it must report all checks passed. Report the new live version, the backup name and the result.
7. If the page is wrong: restore from the backup (`update dashboard_datasets set payload = <backup value>, version = version + 1 where dashboard='sales' and name='_page'`), then run the Attribution check.

### Backups and protection

- Page backups are `kv_state` rows `page_backup_<dashboard>_<time>`. Pruning keeps the last 5, the newest of each of the last 7 days, and every protected row; named backups (a suffix after the time) are never pruned.
- A protected row cannot be deleted, and only a super admin can un-protect it (`public.unprotect_kv(key, reason)`, logged in `kv_protect_log`). Migration 168 adds this; `supabase/rollback/168_down.sql` removes it (and saves the marks first).

## What may be committed (dashboard pages)

- The **design folder** (the source a dashboard's pages are built from) stays private and is never committed.
- A **built bundle** (the pages without data) may be committed only if the build's no-figures check passed and it holds no personal data (names of people, email addresses, phone numbers) and no business figures. Practice data never goes in the repository, a pull request or a log: counts only.
- A committed bundle is published by a manual workflow that backs up the live copy first, publishes the committed file, and checks the result equals it. It uses the repository's existing secrets only.
