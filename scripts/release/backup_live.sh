#!/usr/bin/env bash
# Safe backup of the LIVE Atlas before a release. Needs: git (repo cloned, on main), the Supabase CLI logged in and linked, and
# SUPABASE_DB_URL (Settings > Database > Connection string, session mode). Writes backups/<stamp>/ and tags the repo.
set -euo pipefail
STAMP=$(date -u +%Y%m%d-%H%M%S); DIR="backups/$STAMP"; mkdir -p "$DIR/functions"
git fetch -q origin && git checkout -q main && git pull -q --ff-only
LIVE=$(git rev-parse HEAD); echo "$LIVE" > "$DIR/live_commit.txt"
git tag -a "v1-final-$STAMP" -m "Live Atlas before v2.0.0 ($STAMP)" "$LIVE" && git branch -f "backup/pre-v2.0.0" "$LIVE"
git push -q origin "v1-final-$STAMP" "backup/pre-v2.0.0"
git archive --format=zip -o "$DIR/site_${LIVE:0:7}.zip" "$LIVE"
pg_dump "$SUPABASE_DB_URL" --schema=public --schema=private --no-owner --no-privileges -Fc -f "$DIR/supabase_public_private.dump"
pg_dump "$SUPABASE_DB_URL" --schema-only --schema=public --schema=private --no-owner -f "$DIR/supabase_schema.sql"
# Supabase user accounts (sign-in records in the auth schema). v2.0.0 does not change them; kept so a full restore is possible.
pg_dump "$SUPABASE_DB_URL" --schema=auth --data-only --no-owner --no-privileges -Fc -f "$DIR/supabase_auth_accounts.dump" || echo "auth dump failed (check the role has access); the daily Supabase backup still covers it" | tee "$DIR/auth_backup_note.txt"
supabase migration list > "$DIR/migrations_before.txt" 2>&1 || true
for f in $(ls supabase/functions); do [ -d "supabase/functions/$f" ] && [ "$f" != "_shared" ] && (supabase functions download "$f" --workdir "$DIR/functions" >/dev/null 2>&1 || echo "could not download $f" >> "$DIR/functions/README.txt"); done
pg_restore -l "$DIR/supabase_public_private.dump" > /dev/null && echo "backup readable"
echo "Backup in $DIR; tag v1-final-$STAMP and branch backup/pre-v2.0.0 pushed. Keep $DIR outside the repo (it holds live data)."
