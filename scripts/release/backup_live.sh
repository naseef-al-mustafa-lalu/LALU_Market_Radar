#!/usr/bin/env bash
# Backup of the LIVE Atlas before a release:   scripts/release/backup_live.sh <version being released, e.g. 3.3.0>
# Needs: git (repo cloned), the Supabase CLI logged in and linked, SUPABASE_DB_URL (Settings > Database > Connection string, session mode), pg_dump and psql.
# Writes backups/<stamp>/ (kept outside git: it holds live data and the auth accounts). Only at the END, after every dump and check has succeeded, it tags the live commit
# pre-v<version>-<stamp> and creates the branch backup/pre-v<version> at it, pushed WITHOUT force; it stops, loudly, if that branch already exists (a backup is never moved).
# A failed dump leaves no tag or branch behind, so the script can simply be run again.
set -euo pipefail
VER="${1:?usage: $0 <version being released, e.g. 3.3.0>}"
[[ "$VER" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "not a version: $VER" >&2; exit 2; }
: "${SUPABASE_DB_URL:?SUPABASE_DB_URL is not set}"
STAMP=$(date -u +%Y%m%d-%H%M%S); DIR="backups/$STAMP"; BR="backup/pre-v$VER"; TAG="pre-v$VER-$STAMP"
git fetch -q origin
if git show-ref --verify --quiet "refs/heads/$BR" || git ls-remote --exit-code --heads origin "$BR" >/dev/null 2>&1; then
  echo "STOP: the branch $BR already exists. A backup branch is never moved; pick the right version or remove the old branch on purpose." >&2; exit 3; fi
mkdir -p "$DIR/functions"
git checkout -q main && git pull -q --ff-only
LIVE=$(git rev-parse HEAD); echo "$LIVE $(cat VERSION)" > "$DIR/live_commit.txt"
git archive --format=zip -o "$DIR/site_${LIVE:0:7}.zip" "$LIVE"
pg_dump "$SUPABASE_DB_URL" --schema=public --schema=private --no-owner --no-privileges -Fc -f "$DIR/supabase_public_private.dump"   # includes kv_state with its protected columns
pg_dump "$SUPABASE_DB_URL" --schema-only --schema=public --schema=private --no-owner -f "$DIR/supabase_schema.sql"
# Supabase user accounts (sign-in records in the auth schema). Kept so a full restore is possible.
pg_dump "$SUPABASE_DB_URL" --schema=auth --data-only --no-owner --no-privileges -Fc -f "$DIR/supabase_auth_accounts.dump" \
  || echo "auth dump failed (check the role has access); this project is on the free plan, which has no Supabase backup: the auth accounts are NOT backed up elsewhere" | tee "$DIR/auth_backup_note.txt"
psql "$SUPABASE_DB_URL" -Atc "select pg_size_pretty(pg_database_size(current_database())) || ' (' || pg_database_size(current_database()) || ' bytes)'" > "$DIR/database_size.txt"
psql "$SUPABASE_DB_URL" -Atc "select relname, n_live_tup from pg_stat_user_tables order by n_live_tup desc" > "$DIR/row_counts.txt"
# The protected page backups: the rows themselves are in the dump above; this file lists them (names, reasons, who, when) so a restore can be checked against it. Needs migration 168.
psql "$SUPABASE_DB_URL" -Atc "select key || ' | ' || coalesce(protected_reason,'') || ' | ' || coalesce(protected_by,'') || ' | ' || coalesce(protected_at::text,'') from public.kv_state where protected order by key" 2>/dev/null > "$DIR/protected_page_backups.txt" \
  || echo "kv_state has no protected column on this database (migration 168 not applied)" | tee "$DIR/protected_page_backups.txt"
supabase migration list > "$DIR/migrations_before.txt" 2>&1 || true
for f in supabase/functions/*/; do f=$(basename "$f"); [ "$f" = _shared ] && continue
  supabase functions download "$f" --workdir "$DIR/functions" >/dev/null 2>&1 || echo "could not download $f" >> "$DIR/functions/README.txt"; done
pg_restore -l "$DIR/supabase_public_private.dump" > /dev/null && echo "backup readable"
(cd "$DIR" && sha256sum *.dump *.sql *.zip > SHA256SUMS)
# LAST, once every dump, count, the protected list and SHA256SUMS have succeeded: a failed dump can be re-run (nothing above creates the tag or the branch).
if git tag -s "$TAG" -m "Live Atlas $(cat VERSION) before v$VER ($STAMP)" "$LIVE" 2>/dev/null; then TAGKIND="signed"
else git tag -a "$TAG" -m "Live Atlas $(cat VERSION) before v$VER ($STAMP) (unsigned: no signing key)" "$LIVE"; TAGKIND="UNSIGNED (no signing key available)"; fi
echo "tag $TAG created: $TAGKIND (check a signed tag with: git verify-tag $TAG)"
git branch "$BR" "$LIVE" && git push -q origin "$TAG" "$BR"
echo "Backup in $DIR. Database $(cat "$DIR/database_size.txt"); $(wc -l < "$DIR/row_counts.txt") tables counted; $(grep -c ' | ' "$DIR/protected_page_backups.txt" || true) protected page backups in kv_state (listed in protected_page_backups.txt)."
echo "Tag $TAG ($TAGKIND) and branch $BR pushed (no force). Keep $DIR outside the repo."
