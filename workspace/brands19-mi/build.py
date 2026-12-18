#!/usr/bin/env python3
"""Dec 18, 2026: restored. build.py was missing, so run_all.sh failed every refresh and the six v1.9 brands
(Cookies, Peak Extracts, Covert, Kiva, Wyld, Lost Farm) never updated. The combined build and the bot read rows.json directly;
this step only checks rows.json and writes a small data.ts summary. An empty rows.json stops with a non-zero exit so the
refresh keeps the last good rows.json."""
import json, os, sys
os.chdir(os.path.dirname(os.path.abspath(__file__)))
D = json.load(open('rows.json')); rows = D.get('rows') or []
if not rows:
    raise SystemExit('brands19: rows.json is empty; last good data kept')
prev = 0
try: prev = len(json.load(open('/workspace/telegram-deals-bot/state/update_snapshot/brands19-mi/rows.json'))['rows'])
except Exception: pass
if prev and len(rows) < 0.4 * prev:
    raise SystemExit(f'brands19: rows.json shrank to {len(rows)} from {prev}; treated as a failed fetch')
lines = ['// DATA-START', 'const META = ' + json.dumps(D.get('meta', {}), ensure_ascii=False) + ';', '// DATA-END']
open('data.ts', 'w').write('\n'.join(lines) + '\n')
print('brands19 rows', len(rows), D.get('meta', {}).get('per_brand'))
