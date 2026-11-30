#!/usr/bin/env python3
"""Publish a dashboard's datasets to Supabase (table dashboard_datasets), where the Dashboards tab reads them.

    SUPABASE_URL=... SUPABASE_SERVICE_ROLE_KEY=... python tools/publish_dashboard.py sales <folder of dataset .json files> [<folder with _page.json>] [--dry-run]

Run it as the last step of the dashboard sync, after the checks agree. The dashboard's own code (_page.json from tools/build_sales_dashboard.py) is stored the same way. Only datasets whose content changed are written
(compared with what is stored), each write bumps `version`, and a dataset file that is missing is left as it is.
It uses the service key, so the data is never in the repo or on the public site: allowed users read it through RLS."""
import json, pathlib, sys, os
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from src.common import need_env, Rest          # Rest = the repo's PostgREST client (service key)

def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]; dry = '--dry-run' in sys.argv
    if len(args) < 2: sys.exit(__doc__)
    dash, folders = args[0], [pathlib.Path(a) for a in args[1:]]
    files = sorted(f for fo in folders for f in fo.glob('*.json')); assert files, f'no .json files in {folders}'
    if dry: print('dry run: nothing will be written')
    else: need_env('SUPABASE_URL', 'SUPABASE_SERVICE_ROLE_KEY')
    rest = None if dry else Rest(os.environ['SUPABASE_URL'], os.environ['SUPABASE_SERVICE_ROLE_KEY'])
    stored = {r['name']: r for r in rest.select_all('dashboard_datasets', 'name,version,payload', order='name', params={'dashboard': f'eq.{dash}'})} if rest else {}
    out, same = [], 0
    for f in files:
        payload = json.loads(f.read_text())
        old = stored.get(f.stem)
        if old and old['payload'] == payload: same += 1; continue
        out.append({'dashboard': dash, 'name': f.stem, 'version': (old['version'] + 1) if old else 1, 'payload': payload, 'updated_at': 'now()'})
    print(f'{dash}: {len(files)} datasets, {len(out)} to write, {same} unchanged' + (' (dry run)' if dry else ''))
    for r in out: print('  -', r['name'], f"v{r['version']}", f"{len(json.dumps(r['payload'])):,} bytes")
    if out and not dry:
        for r in out: r['updated_at'] = __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()
        rest.upsert('dashboard_datasets', out, 'dashboard,name')
        print('published')
main()
