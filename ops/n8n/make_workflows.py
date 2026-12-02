#!/usr/bin/env python3
"""Writes the importable n8n workflows in ops/n8n/workflows/ (one per scheduled Atlas job).   python ops/n8n/make_workflows.py
Each: a schedule (UTC, as on GitHub) and a webhook (POST /webhook/atlas-<job>, header X-Atlas-Key) -> keep only known inputs
-> Execute Command ops/n8n/run-job.sh <job> <inputs>. Change ATLAS_DIR below if the repo is not at /opt/atlas on the n8n server."""
import json, pathlib, uuid

ATLAS_DIR = '/opt/atlas'
JOBS = [  # job, workflow name, cron (UTC), what it does
    ('radar', 'Atlas · Daily market radar', '30 7 * * *', 'NHS, CQC and Oscar feeds, new postcodes on the map, signals to Slack'),
    ('hubspot', 'Atlas · HubSpot sync', '30 8 * * *', 'HubSpot companies, deals and contacts; marketing opt-in; contact eligibility'),
    ('neverbounce', 'Atlas · NeverBounce check', '0 6 * * *', 'checks approved contacts on the days chosen in Atlas › Contacts › Settings'),
    ('apollo', 'Atlas · Apollo lookup', '20 * * * *', 'hourly: every approved contact is checked, then its email is looked up (uses Apollo credits), as on GitHub'),
    ('patients', 'Atlas · Monthly patient counts', '0 9 * * 1', 'NHS patient counts (NHS Digital blocks cloud servers: see the Slack message if it fails)'),
    ('dashboards', 'Atlas · Dashboard syncs', '*/10 * * * *', 'Sales dashboard, then Customer Success, at the days and hours chosen in Atlas › Admin › Dashboards and syncs (runs only when a slot is due)'),
]
SANITISE = """// Only known inputs, with known values, reach the command line
const b = ($input.first().json.body) || {};
const allow = { force: ['0', '1'], push_only: ['0', '1'], mode: ['check', 'enrich', 'none', 'full', 'changes'], waterfall: ['0', '1'] };
const args = [];
for (const [k, vals] of Object.entries(allow)) { const v = String(b[k] ?? ''); if (vals.includes(v)) args.push(k + '=' + v); }
const cap = parseInt(b.cap, 10); if (cap >= 1 && cap <= 1000) args.push('cap=' + cap);
if (typeof b.only === 'string' && b.only.trim()) args.push('only_b64=' + Buffer.from(b.only.trim().slice(0, 120), 'utf8').toString('base64url'));   // one person's name, encoded so it is safe on the command line
args.push($input.first().json.headers ? 'via=atlas' : 'via=schedule');   // a scheduled run checks the switch in Atlas first
return [{ json: { args: args.join(' ') } }];"""
out = pathlib.Path(__file__).resolve().parent / 'workflows'; out.mkdir(exist_ok=True)
for job, name, cron, what in JOBS:
    nid = lambda: str(uuid.uuid5(uuid.NAMESPACE_URL, f'atlas/{job}/{len(nodes)}'))
    nodes = []
    nodes.append({'parameters': {'rule': {'interval': [{'field': 'cronExpression', 'expression': cron}]}}, 'id': nid(), 'name': 'Schedule', 'type': 'n8n-nodes-base.scheduleTrigger', 'typeVersion': 1.2, 'position': [0, 0]})
    nodes.append({'parameters': {'httpMethod': 'POST', 'path': f'atlas-{job}', 'authentication': 'headerAuth', 'responseMode': 'onReceived', 'options': {}}, 'id': nid(), 'name': 'From Atlas',
                  'type': 'n8n-nodes-base.webhook', 'typeVersion': 2, 'position': [0, 200], 'webhookId': str(uuid.uuid5(uuid.NAMESPACE_URL, f'atlas/{job}/webhook')),
                  'credentials': {'httpHeaderAuth': {'id': '', 'name': 'Atlas jobs key'}}})
    nodes.append({'parameters': {'jsCode': SANITISE}, 'id': nid(), 'name': 'Known inputs only', 'type': 'n8n-nodes-base.code', 'typeVersion': 2, 'position': [240, 100]})
    nodes.append({'parameters': {'executeOnce': True, 'command': f'={ATLAS_DIR}/ops/n8n/run-job.sh {job} {{{{ $json.args }}}}'}, 'id': nid(), 'name': f'Run {job}',
                  'type': 'n8n-nodes-base.executeCommand', 'typeVersion': 1, 'position': [480, 100], 'notesInFlow': True, 'notes': what})
    conn = {'Schedule': {'main': [[{'node': 'Known inputs only', 'type': 'main', 'index': 0}]]},
            'From Atlas': {'main': [[{'node': 'Known inputs only', 'type': 'main', 'index': 0}]]},
            'Known inputs only': {'main': [[{'node': f'Run {job}', 'type': 'main', 'index': 0}]]}}
    wf = {'name': name, 'nodes': nodes, 'connections': conn, 'active': False, 'settings': {'executionOrder': 'v1', 'timezone': 'UTC', 'saveDataErrorExecution': 'all', 'saveDataSuccessExecution': 'all'}, 'tags': []}
    (out / f'{job}.json').write_text(json.dumps(wf, indent=2) + '\n')
    print('wrote', out / f'{job}.json')
