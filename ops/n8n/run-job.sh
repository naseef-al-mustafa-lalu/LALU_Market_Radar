#!/usr/bin/env bash
# Runs one Atlas job, for n8n (Execute Command) or by hand:
#   ops/n8n/run-job.sh radar|hubspot|neverbounce|apollo|patients|dashboards [key=value ...]
# The same steps, settings and optional steps as the GitHub workflows of the same name. Before running it brings the code and
# Python packages up to date, skips the job if it is already running, and posts to Slack when a required step fails.
# Inputs (from Atlas's buttons via the n8n webhook) are only accepted from a fixed list: force, push_only, mode, waterfall, cap.
# via=schedule (from the n8n schedule) makes the run check the switch in Atlas › Admin › Connections first.
set -uo pipefail
JOB="${1:-}"; [ $# -gt 0 ] && shift
ATLAS_DIR="${ATLAS_DIR:-$(cd "$(dirname "$0")/../.." && pwd)}"
ENV_FILE="${ATLAS_ENV_FILE:-/etc/atlas/atlas.env}"
LOG="/tmp/atlas-job-${JOB:-none}.log"
log() { printf '%s %s\n' "$(date -u +%FT%TZ)" "$*" | tee -a "$LOG"; }
cd "$ATLAS_DIR" || { echo "Atlas repo not found at $ATLAS_DIR"; exit 2; }
if [ -f "$ENV_FILE" ]; then set -a; . "$ENV_FILE"; set +a; else echo "No settings file at $ENV_FILE (copy ops/n8n/atlas.env.example)"; exit 2; fi

FORCE=""; NB_PUSH=""; A_MODE=""; A_WATER=""; A_CAP=""; A_ONLY=""; VIA=""; A_MODE_DS=""
for kv in "$@"; do
  case "$kv" in
    via=schedule|via=atlas) VIA="${kv#*=}" ;;
    force=0|force=1) FORCE="${kv#*=}" ;;
    push_only=0|push_only=1) NB_PUSH="${kv#*=}" ;;
    mode=check|mode=enrich|mode=none) A_MODE="${kv#*=}" ;;
    mode=full|mode=changes) A_MODE_DS="${kv#*=}" ;;   # dashboards: force a full rebuild or a changes-only run
    waterfall=0|waterfall=1) A_WATER="${kv#*=}" ;;
    only_b64=*) v="${kv#*=}"   # one person's name for an Apollo check (Review tab "check now"), base64url so it never reaches the command line as text
      if [[ "$v" =~ ^[A-Za-z0-9_-]{1,200}$ ]]; then A_ONLY=$(printf '%s' "$v" | python3 -c 'import sys,base64; s=sys.stdin.read(); print(base64.urlsafe_b64decode(s+"="*(-len(s)%4)).decode("utf-8","replace").replace("\n"," ")[:120])'); else echo "ignored input only_b64"; fi ;;
    cap=*) v="${kv#*=}"; if [[ "$v" =~ ^[0-9]{1,4}$ ]] && [ "$v" -ge 1 ] && [ "$v" -le 1000 ]; then A_CAP="$v"; else echo "ignored input $kv"; fi ;;
    *) echo "ignored input $kv" ;;
  esac
done

# Steps per job: module, or module:optional (an optional step may fail without failing the run, as continue-on-error does on GitHub)
case "$JOB" in
  radar)       STEPS="ingest geocode:optional notify:optional" ;;
  hubspot)     STEPS="hubspot_sync marketing_optin:optional contact_eligibility:optional" ;;
  neverbounce) STEPS="neverbounce contact_eligibility:optional" ;;
  apollo)      STEPS="apollo" ;;
  patients)    STEPS="patients" ;;
  dashboards)  STEPS="dashboard_sync:optional cs_sync" ;;   # Sales dashboard, then Customer Success (it runs whatever the Sales result; each sync reports its own failure)
  *) echo "usage: $0 radar|hubspot|neverbounce|apollo|patients|dashboards [key=value ...]"; exit 2 ;;
esac
step_env() {   # the per-step settings the GitHub workflows pass (as a list, so values may contain spaces)
  STEP_ENV=()
  case "$1" in
    ingest)          STEP_ENV=("FORCE_INGEST=$([ "$FORCE" = 1 ] && echo 1)") ;;
    notify)          STEP_ENV=("SLACK_MODE=${SLACK_MODE:-ON}" "MIN_TIER_ALERT=${MIN_TIER_ALERT:-Tier 3}") ;;
    marketing_optin) STEP_ENV=(APPLY=1 OPTIN_SOURCES=oscar,apollo OPTIN_SCOPE=created OPTIN_REPORT=0) ;;
    neverbounce)     STEP_ENV=("NB_FORCE=$FORCE" "NB_PUSH_ONLY=$NB_PUSH") ;;
    dashboard_sync)  STEP_ENV=("DASHBOARD_SYNC_MODE=$A_MODE_DS" "DASHBOARD_SYNC_PUBLISH=${DASHBOARD_SYNC_PUBLISH:-1}") ;;
    cs_sync)         STEP_ENV=("CS_SYNC_MODE=$A_MODE_DS" "CS_SYNC_PUBLISH=${CS_SYNC_PUBLISH:-0}") ;;
    apollo)          STEP_ENV=("APOLLO_MODE=${A_MODE:-enrich}" "APOLLO_CAP=${A_CAP:-200}" "APOLLO_WATERFALL=$A_WATER" "APOLLO_ONLY=$A_ONLY") ;;
  esac
}

# A scheduled run only goes ahead when the switch in Atlas › Admin › Connections says the jobs run on n8n (unreadable = GitHub)
if [ "$VIA" = schedule ]; then
  RUNNER=$(curl -fsS -m 15 -X POST "${SUPABASE_URL:-}/rest/v1/rpc/job_runner" -H "apikey: ${SUPABASE_SERVICE_ROLE_KEY:-}" -H "Authorization: Bearer ${SUPABASE_SERVICE_ROLE_KEY:-}" -H "Content-Type: application/json" -d '{}' 2>/dev/null | tr -d '"' || true)
  if [ "$RUNNER" != n8n ]; then echo "$(date -u +%FT%TZ) scheduled jobs run on GitHub (Atlas › Admin › Connections): $JOB skipped here"; exit 0; fi
fi

# dashboards on a schedule: only when a slot chosen in Atlas › Admin › Dashboards and syncs is due (the database decides, as for GitHub)
if [ "$JOB" = dashboards ] && [ "$VIA" = schedule ]; then
  DUE=$(curl -fsS -m 15 -X POST "${SUPABASE_URL:-}/rest/v1/rpc/dashboard_sync_due" -H "apikey: ${SUPABASE_SERVICE_ROLE_KEY:-}" -H "Authorization: Bearer ${SUPABASE_SERVICE_ROLE_KEY:-}" -H "Content-Type: application/json" -d '{}' 2>/dev/null || true)
  if [ "$DUE" != true ]; then echo "$(date -u +%FT%TZ) no dashboard sync slot is due"; exit 0; fi
fi

exec 9>"/tmp/atlas-job-$JOB.lock"
if ! flock -n 9; then echo "$(date -u +%FT%TZ) $JOB is already running: this run is skipped"; exit 0; fi
: > "$LOG"

(   # bring the code and Python packages up to date (one job at a time)
  flock 8
  if [ "${ATLAS_GIT_PULL:-1}" = 1 ]; then git pull --ff-only -q || log "git pull failed: running the code already on this server"; fi
  [ -x .venv/bin/python ] || python3 -m venv .venv
  H=$(sha256sum requirements.txt | cut -c1-16)
  if [ "$(cat .venv/.requirements 2>/dev/null)" != "$H" ]; then .venv/bin/pip install -q -r requirements.txt && echo "$H" > .venv/.requirements; fi
) 8>/tmp/atlas-update.lock
PY="$ATLAS_DIR/.venv/bin/python"

slack() {   # $1 = message; posts to the Atlas Slack webhook if one is set
  local url="${SLACK_ATLAS_WEBHOOK_URL:-${SLACK_WEBHOOK_URL:-}}"; [ -n "$url" ] || return 0
  MSG="$1" "$PY" -c 'import json,os; print(json.dumps({"text": os.environ["MSG"]}))' | curl -fsS -m 20 -X POST -H 'Content-Type: application/json' --data @- "$url" >/dev/null || true
}

log "$JOB: starting (steps: $STEPS)"
WARN=""
for s in $STEPS; do
  mod="${s%%:*}"; optional=""; [ "$s" != "$mod" ] && optional=1
  log "-- $mod"
  step_env "$mod"
  env ${STEP_ENV[@]+"${STEP_ENV[@]}"} "$PY" -m "src.$mod" 2>&1 | tee -a "$LOG"; rc=${PIPESTATUS[0]}
  if [ "$rc" -ne 0 ]; then
    if [ -n "$optional" ]; then log "$mod failed (exit $rc), the run carries on"; WARN="$WARN $mod"; continue; fi
    hint=""
    if [ "$JOB" = patients ] && grep -qiE '403|cloudflare|forbidden' "$LOG"; then hint=$'\nNHS Digital refused the download: it blocks servers in cloud data centres. Load the file in Atlas › Admin › Data sources instead.'; fi
    slack "Atlas job *$JOB* failed at step \`$mod\` (exit $rc) on $(hostname).${hint}"$'\n```'"$(tail -n 15 "$LOG")"$'```'
    log "$JOB: failed at $mod (exit $rc)"; exit "$rc"
  fi
done
[ -n "$WARN" ] && log "$JOB: finished, with optional steps that failed:$WARN" || log "$JOB: finished"
