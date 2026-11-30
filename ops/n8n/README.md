# Running the Atlas jobs from n8n (self-hosted)

n8n runs the scheduled Atlas jobs instead of GitHub Actions. The Python code is unchanged; n8n calls
`ops/n8n/run-job.sh <job>`, which runs the same steps as the GitHub workflow of the same name.

| n8n workflow | Job | Schedule (UTC) | Started from Atlas by |
|---|---|---|---|
| Atlas · Daily market radar | `radar` | 07:30 daily | – |
| Atlas · HubSpot sync | `hubspot` | 08:30 daily | Admin › Data: Run sync now |
| Atlas · NeverBounce check | `neverbounce` | 06:00 daily | Contacts: push to HubSpot |
| Atlas · Apollo lookup | `apollo` | hourly at :20 | Contacts › Apollo: Approve (enrich) |
| Atlas · Monthly patient counts | `patients` | Mondays 09:00 | Admin › Data sources: Update from NHS now |

The diagnostic and one-off jobs (Diagnose…, Set owners, NeverBounce a list…) stay as GitHub "Run workflow" buttons.
The tests stay in GitHub Actions.

## Set up (once)

1. **Code on the server**: `git clone https://github.com/naseef-al-mustafa-lalu/LALU_Market_Radar /opt/atlas`, owned by the
   user n8n runs as (uid 1000 in the official image). `run-job.sh` pulls the latest code before each run (`ATLAS_GIT_PULL=1`)
   and keeps its own Python environment in `/opt/atlas/.venv`.
2. **Settings**: copy `atlas.env.example` to `/etc/atlas/atlas.env`, fill it in from the GitHub secrets and variables, and make
   it readable only by the n8n user (`chmod 600`).
3. **n8n with Python**: build `ops/n8n/Dockerfile` (n8n plus Python, git and flock), pinning `N8N_VERSION` to your current
   version. Mount `/opt/atlas` and the settings file, and set `NODES_EXCLUDE="[]"`: recent n8n versions switch the
   Execute Command step off by default. `docker-compose.example.yml` shows the settings. Long runs (Apollo and NeverBounce can
   take up to 4 hours) need no execution timeout (`EXECUTIONS_TIMEOUT` unset or `-1`).
4. **Test by hand** inside the container: `/opt/atlas/ops/n8n/run-job.sh hubspot`. It should finish with `hubspot: finished`.
5. **Workflows**: in n8n, Import from file, each of `ops/n8n/workflows/*.json`. Create one Header Auth credential called
   **Atlas jobs key** (header name `X-Atlas-Key`, value: a long random secret) and select it in each workflow's
   "From Atlas" step. If the repo is not at `/opt/atlas`, change `ATLAS_DIR` in `make_workflows.py` and run it again.
   Activate the five workflows.
6. **Atlas buttons**: set two Supabase function secrets, `N8N_WEBHOOK_BASE` = `https://<your n8n>/webhook` and
   `N8N_WEBHOOK_KEY` = the same secret, then redeploy `hubspot-sync-trigger`, `neverbounce-trigger`, `apollo-trigger` and
   `trigger-patient-load`. Without these two secrets the buttons keep starting the GitHub workflows (`GITHUB_TOKEN`).
7. **Switch over** in Atlas › Admin › Connections › *Where the scheduled jobs run*: choose **n8n** (admins only). Switch back to
   **GitHub Actions** the same way at any time. Nothing else needs changing: the n8n workflows and the GitHub workflows stay on.

## How the switch works

One setting in Supabase (`public.job_runner`, migration `20261127000125`), changed in Atlas › Admin › Connections:

- **GitHub workflows** start with a short `where` step that reads it; their scheduled runs stand down when it says n8n.
- **n8n workflows** pass `via=schedule` on scheduled runs; `run-job.sh` reads the setting and stands down unless it says n8n.
- **Atlas's buttons** (Run sync now, NeverBounce, Apollo, Update from NHS now) start the job wherever it points.
- **Run by hand** always works on either side (GitHub's Run workflow, or `run-job.sh <job>` without `via=schedule`).
- If the setting cannot be read, everything treats it as **GitHub**, so a job is never run twice.

## How a run behaves

- Each job runs one at a time: if the previous run is still going (an hourly Apollo run that overruns, say), the new one is
  skipped.
- Optional steps (geocode and the Slack post in the radar; marketing opt-in and contact eligibility after the HubSpot sync and
  NeverBounce) may fail without failing the run, as on GitHub.
- When a required step fails, the run fails in n8n and a message with the last log lines goes to the Atlas Slack webhook.
- Inputs from Atlas are filtered twice (in the workflow and in `run-job.sh`): only `force`, `push_only`, `mode`, `waterfall` and
  `cap` with known values get through.
- **Patient counts**: NHS Digital blocks servers in cloud data centres. On a server on your own network the download works; in a
  cloud data centre it will be refused, the Slack message says so, and the monthly file is loaded in Atlas › Admin › Data sources
  instead.
- Logs stay in n8n's execution history (and `/tmp/atlas-job-<job>.log` for the latest run), not in public GitHub Actions logs.
