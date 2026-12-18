#!/usr/bin/env python3
"""rows.json -> data.ts (compact data block for the Page) + summary.json. Skips batteries/hardware."""
import json, os, re
from collections import Counter
os.chdir(os.path.dirname(os.path.abspath(__file__)))
D = json.load(open('rows.json')); M = D['meta']; rows = D['rows']
HW = re.compile(r'\b(battery|batteries|power case|charger|grinder|lighter|rolling paper)\b', re.I)
BADCAT = ('Accessories', 'Merch', 'Gear', 'Other')
hw_dropped = sum(1 for r in rows if HW.search(r['name']) or r['cat'] in BADCAT)
rows = [r for r in rows if r['price'] and r['price'] > 0 and not HW.search(r['name']) and r['cat'] not in BADCAT]
if not rows:   # Dec 18, 2026: an empty fetch must not crash the build; stop here so the last good rows.json / data.ts stay as they are
    raise SystemExit('no rows in rows.json (empty fetch); last good data.ts / summary.json kept')
def sz(r):
    s = r['size']; m = re.fullmatch(r'(\d+(?:\.\d+)?)mg', s)
    if m and r['cat'] != 'Edible': return f'{float(m.group(1)) / 1000:g}g'
    return s or '—'
for r in rows:
    r['sz'] = sz(r); r['cat'] = 'Pre-roll' if r['cat'].lower() == 'pre-roll' else r['cat']
    r['nm'] = re.sub(r'\s+', ' ', re.sub(r'\s+(Vape|Pre-roll|Pre-Roll|Edible|Flower|Concentrate)$', '', r['name'])).strip()
def pick(pool, key, limit, per=3):
    out = []; cnt = Counter(); seen = set()
    for r in sorted(pool, key=key):
        k = (r['store'], r['nm'], r['sz'])
        if k in seen or cnt[r['store']] >= per: continue
        seen.add(k); cnt[r['store']] += 1; out.append(r)
        if len(out) >= limit: break
    return out
cats = [c for c, _ in Counter(r['cat'] for r in rows).most_common()]
sel = {}
for c in cats:
    pool = [r for r in rows if r['cat'] == c]; lim = 8 if len(pool) > 60 else 4
    for r in pick(pool, lambda r: (r['price'], -r['pct'], r['store']), lim): sel[r['url']] = r
    for r in pick([r for r in pool if r['pct'] > 0], lambda r: (-r['pct'], -(r['was'] - r['price']), r['store']), lim): sel[r['url']] = r
chosen = sorted(sel.values(), key=lambda r: (r['price'], -r['pct']))
e = lambda s: json.dumps(s, ensure_ascii=False)
n = lambda x: (str(int(x)) if float(x) == int(x) else str(round(float(x), 2)))
u = lambda x: x.replace('https://www.jointcommerce.com/dispensaries/', 'j:')
bycat = Counter(r['cat'] for r in rows); onsale = Counter(r['cat'] for r in rows if r['was'])
cheap = min(rows, key=lambda r: (r['price'], -r['pct']))
disc = max((r for r in rows if r['pct'] > 0), key=lambda r: (r['pct'], r['was'] - r['price']), default=None)
meta = dict(checked=M['checked'], stores=len({r['slug'] for r in rows}), cities=len({r['city'] for r in rows}), products=len(rows), on_sale=sum(1 for r in rows if r['was']),
            med_skipped=M.get('med_skipped', 0), hw_dropped=hw_dropped, listed=len(chosen), cats=[[c, bycat[c], onsale[c]] for c in cats], biggest=max((r['pct'] for r in rows), default=0))
txt = "// DATA-START\nconst META = " + json.dumps(meta, ensure_ascii=False) + ";\nconst ROWS: Deal[] = [\n"
txt += "\n".join("[" + ",".join([e(r['nm']), e(r['cat']), e(r['sz']), n(r['price']), n(r['was'] or 0), str(r['pct']), e(r['store']), e(r['city']), e(u(r['url']))]) + "]," for r in chosen) + "\n];\n// DATA-END\n"
open('data.ts', 'w').write(txt)
brief = lambda r: dict(price=r['price'], was=r['was'], pct=r['pct'], name=r['nm'], cat=r['cat'], size=r['sz'], store=r['store'], city=r['city'], url=r['url'])
json.dump(dict(meta=meta, cheapest=brief(cheap), best_discount=brief(disc) if disc else None), open('summary.json', 'w'), indent=1)
print(meta['checked'], 'rows in page:', len(chosen), 'bytes', len(txt)); print('cheapest', brief(cheap)); print('best', brief(disc) if disc else None)
