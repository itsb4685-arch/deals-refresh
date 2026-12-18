import json
d=json.load(open('final.json'))
half=d['half'][:45]
def u(x): return x.replace('https://www.jointcommerce.com/dispensaries/','j:').replace('https://live.710labs.com/shop/','l:')
e=lambda s:json.dumps(s,ensure_ascii=False)
n=lambda x:str(int(x)) if x==int(x) else str(x)
H="const HALF: Half[] = [\n"+"\n".join("["+",".join([n(h['p']),n(h['w']),str(h['pc']),e(h['n']),e(h['t']),e(h['th']),e(h['s']),e(h['c']),e(u(h['u']))])+"]," for h in half)+"\n];"
G="const GROUPS: Record<string, Deal[]> = {\n"
for k,v in d['groups'].items():
    if k=='Flower 28g': continue
    m=14 if k=='Biggest discounts' else 10
    G+=e(k)+": [\n"+"\n".join("["+",".join([e(r['n']),e(r['sz']),e(r['th']),n(r['p']),n(r['w']),str(r['pc']),e(r['s']),e(r['c']),e(u(r['u']))])+"]," for r in v[:m])+"\n],\n"
G+="};"
open('data.ts','w').write(H+"\n"+G)

# ---- concentrates by quality (appended to data.ts as CONC; quality classifier = tiers.py) ----
import re, collections
import tiers as TQ
def _short(u): return (u or '').replace('https://www.jointcommerce.com/dispensaries/', 'j:').replace('https://live.710labs.com/shop/', 'l:')
def _thc(meta):
    m = re.search(r'(\d+(?:\.\d+)?)% THC', meta or ''); return m.group(1) + '%' if m else ''
_norm = [r for r in json.load(open('norm.json')) if '(Med)' not in r['store']]
_nk = lambda x: re.sub(r'[^a-z]', '', x.lower().replace('cannabis', '').replace('recreational', '').replace('company', ''))
_jc = {_nk(r['store']) for r in _norm}
_all = []
for r in _norm:
    if r['cat'] != 'Concentrate' or not r.get('price'): continue
    raw = re.sub(r'^710 Labs\s*[-–]?\s*', '', r['name']); nm = re.sub(r'\s+Concentrate$', '', raw).strip()
    _all.append(dict(n=nm, sz=(r.get('sizeLabel') or '').replace('1000mg', '1g').replace('500mg', '0.5g') or '—', th=_thc(r['meta']), p=r['price'], w=r.get('was') or 0, pc=r.get('pct') or 0, s=r['store'], c=r['city'], u=_short(r['url']), q=TQ.code(TQ.classify(raw))))
_LIVE = {'Live Rosin Badder', 'Persy Badder', 'Persy Sauce', 'Persy Rosin', 'Close Friends', 'Second Press Rosin', 'Live Rosin', 'Water Hash'}
for r in json.load(open('rows.json')):
    if r['fmt'] not in _LIVE or _nk(r['store']) in _jc or not r.get('price') or not r.get('mg'): continue
    _all.append(dict(n=f"{r['name']} {r['fmt']}", sz=f"{r['mg'] / 1000:g}g", th='', p=r['price'], w=0, pc=0, s=r['store'], c=r['city'], u=_short(r['url']), q=TQ.code(TQ.classify(r['name'], r['fmt']))))
_seen = set(); _u = []
for r in sorted(_all, key=lambda r: r['p']):
    k = (r['s'], r['n'], r['sz'], r['p'])
    if k in _seen: continue
    _seen.add(k); _u.append(r)
_by = collections.defaultdict(list)
for r in _u: _by[TQ.grade(TQ.decode(r['q'])['line'], TQ.decode(r['q'])['tier'])].append(r)
_sel = []; PER_GRADE = 15
for g in sorted(_by):
    cs = collections.Counter(); cn = collections.Counter(); k = 0
    for r in _by[g]:                       # already cheapest first
        if cs[r['s']] >= 3 or cn[(r['n'], r['sz'])] >= 2: continue
        cs[r['s']] += 1; cn[(r['n'], r['sz'])] += 1; _sel.append(r); k += 1
        if k >= PER_GRADE: break
_sel.sort(key=lambda r: (TQ.grade(TQ.decode(r['q'])['line'], TQ.decode(r['q'])['tier']), r['p']))
_cnt = {TQ.GRADES[g]: len(v) for g, v in sorted(_by.items())}
_e = lambda s: json.dumps(s, ensure_ascii=False); _n = lambda x: str(int(x)) if x == int(x) else str(x)
CONC = "const QGRADES: string[] = " + _e(TQ.GRADES) + ";\nconst QFORMS: string[] = " + _e(TQ.TYPES) + ";\nconst QCOUNTS: Record<string, number> = " + _e(_cnt) + ";\nconst CONC_TOTAL = " + str(len(_u)) + ";\n" + \
    "// Concentrate rows: [name, size, THC, price, regular, % off, store, city, link, quality code (line*100 + tier*10 + form)]\nconst CONC: Conc[] = [\n" + \
    "\n".join("[" + ",".join([_e(r['n']), _e(r['sz']), _e(r['th']), _n(r['p']), _n(r['w']), str(r['pc']), _e(r['s']), _e(r['c']), _e(r['u']), str(r['q'])]) + "]," for r in _sel) + "\n];"
open('data.ts', 'a').write("\n" + CONC)
open('conc_block.ts', 'w').write(CONC)      # the same block on its own (what the 710 Page's concentrates section reads)
print('CONC rows', len(_sel), 'of', len(_u), _cnt)
