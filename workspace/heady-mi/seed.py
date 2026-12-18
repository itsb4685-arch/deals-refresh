#!/usr/bin/env python3
"""One-off: seed heady-mi/full/<slug>.json from the full Weedmaps menus already downloaded in /workspace/brand-research/menus (so the first run needs no full rescan)."""
import json, glob, os, sys, time
sys.path.insert(0, '/workspace/heady-mi'); import run as R
L = {l['slug']: l for l in json.load(open('/workspace/weedmaps-mi/listings.json'))}
n = 0
for f in glob.glob('/workspace/brand-research/menus/*.json'):
    d = json.load(open(f)); l = L.get(d['slug'])
    if not l: continue
    rows = []
    for r in d['rows']:
        if r.get('bs'): continue
        for bid, bname, rx in R.NM:
            if rx.search(r['n']):
                t = R.W.TYPE.get(r['t'])
                if not t or not r.get('p'): break
                n2 = R.PREFIX[bid].sub('', r['n']).strip(' -|–') or r['n']
                import re
                m = re.search(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(g|mg)\b', r['n'], re.I)
                rows.append(dict(bid=bid, brand=bname, n=n2, t=t, sub=r.get('sub') or '', sz=(f"{float(m.group(1)):g}{m.group(2).lower()}" if m else '—'), p=float(r['p']), w=0.0, pc=0,
                                 s=l['name'], c=l['city'], slug=l['slug'], u=f"https://weedmaps.com/dispensaries/{l['slug']}", id=r['id'], upd=None, menu_upd=None))
                break
    json.dump(dict(ts=os.path.getmtime(f), rows=rows), open(f"/workspace/heady-mi/full/{d['slug']}.json", 'w')); n += 1
print('seeded', n, 'stores')
