#!/usr/bin/env python3
"""rows.json -> data.ts (compact data block for the Page) + summary.json"""
import json, os, re, statistics
from collections import Counter, defaultdict
os.chdir(os.path.dirname(os.path.abspath(__file__)))
D = json.load(open('rows.json')); M = D['meta']; rows = D['rows']
rows = [r for r in rows if r['price'] and r['price'] > 0]
def sz(r):
    s = r['size']
    m = re.fullmatch(r'(\d+(?:\.\d+)?)mg', s)
    if m and r['cat'] != 'Edible':
        g = float(m.group(1)) / 1000
        return (f'{g:g}g')
    return s or '—'
def nm(r):
    n = re.sub(r'\s+(Vape|Pre-roll|Pre-Roll|Edible|Flower|Concentrate)$', '', r['name']).strip()
    return n
for r in rows: r['sz'] = sz(r); r['nm'] = nm(r)
def pick(pool, key, limit, per=2):
    out = []; cnt = Counter(); seen = set()
    for r in sorted(pool, key=key):
        k = (r['store'], r['nm'], r['sz'])
        if k in seen or cnt[r['store']] >= per: continue
        seen.add(k); cnt[r['store']] += 1; out.append(r)
        if len(out) >= limit: break
    return out
cats = [c for c, _ in Counter(r['cat'] for r in rows).most_common() if c != 'Other']
sel = {}
for c in cats:
    pool = [r for r in rows if r['cat'] == c]
    lim = 22 if len(pool) > 60 else 10
    for r in pick(pool, lambda r: (r['price'], -r['pct'], r['store']), lim): sel[r['url']] = r
    for r in pick([r for r in pool if r['pct'] > 0], lambda r: (-r['pct'], -(r['was'] - r['price']), r['store']), lim): sel[r['url']] = r
chosen = sorted(sel.values(), key=lambda r: (r['price'], -r['pct']))
# lowest price by type and size
g = defaultdict(list)
for r in rows: g[(r['cat'], r['sz'])].append(r)
sizes = []
for (c, s), v in g.items():
    if len(v) < 15 or s == '—': continue
    lo = min(v, key=lambda r: r['price'])
    sizes.append((c, s, len(v), lo['price'], round(statistics.median(r['price'] for r in v), 2), lo['store'], lo['city']))
sizes.sort(key=lambda x: (cats.index(x[0]), -x[2]))
e = lambda s: json.dumps(s, ensure_ascii=False)
n = lambda x: (str(int(x)) if float(x) == int(x) else str(x))
def u(x): return x.replace('https://www.jointcommerce.com/dispensaries/', 'j:')
bycat = Counter(r['cat'] for r in rows)
onsale = Counter(r['cat'] for r in rows if r['was'])
meta = dict(checked=M['checked'], stores=M['stores'], products=M['products'], on_sale=M['on_sale'], listed=len(chosen),
            cats=[[c, bycat[c], onsale[c]] for c in cats], biggest=max((r['pct'] for r in rows), default=0))
txt = "// DATA-START\n"
txt += f"const META = {json.dumps(meta, ensure_ascii=False)};\n"
txt += "const ROWS: Deal[] = [\n" + "\n".join("[" + ",".join([n(r['price']), n(r['was'] or 0), str(r['pct']), e(r['nm']), e(r['cat']), e(r['sz']), e(r['thc']), e(r['store']), e(r['city']), e(u(r['url']))]) + "]," for r in chosen) + "\n];\n"
txt += "const SIZES: SizeRow[] = [\n" + "\n".join("[" + ",".join([e(c), e(s), str(k), n(lo), n(med), e(st), e(ci)]) + "]," for c, s, k, lo, med, st, ci in sizes) + "\n];\n// DATA-END\n"
open('data.ts', 'w').write(txt)
json.dump(dict(meta=meta, headline=[dict(price=r['price'], was=r['was'], pct=r['pct'], name=r['nm'], cat=r['cat'], size=r['sz'], store=r['store'], city=r['city'], url=r['url']) for r in chosen[:10]]), open('summary.json', 'w'), indent=1)
print(meta['checked'], 'rows in page:', len(chosen), 'sizes:', len(sizes), 'bytes', len(txt))
