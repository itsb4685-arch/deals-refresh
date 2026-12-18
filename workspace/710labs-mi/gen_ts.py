#!/usr/bin/env python3
"""710 Labs Michigan Deals Page data (Page a6563c30-7fdd-41bf-b825-6910debe0e72).

Reads the run_all.sh outputs (final.json, norm.json, rows.json) + the shared OSRM distance cache from /workspace/combined-mi,
and writes (no row caps: every in-stock 710 Labs listing found on the Michigan adult-use menus is on the Page):
  data.ts         the whole data block that sits between "// DATA-START" and "// DATA-END" on the Page (UPDATED, SUMMARY, TYPES, STORES,
                  HALF, OTHER, QGRADES/QFORMS/QCOUNTS/CONC_TOTAL/CONC)
  conc_block.ts   the tail of data.ts (QGRADES ... CONC), kept for the older concentrates-only refresh step
  store_keys_710.json  {store key: {name, city}} for every store on the Page; read by combined-mi/update_distances.py --keys
Row format (Deal): [product, type index (TYPES), size, price, regular price (0 = none), % off, store index (STORES), link tail,
                    quality code (concentrates: line*100 + tier*10 + form index; -1 = none), THC, grade (half-oz jars: Standard / Deli-style / Prepackaged)]
Store format: [name, city, key (j:/l: + slug), miles from downtown Monroe MI (-1 = unknown), drive minutes]
Link = BASE[key prefix] + slug + ("/menus/" for JointCommerce | "/product/" for live.710labs.com) + tail; tail "~rest" = PRE + rest; "!path" = raw path.

Flags:  python3 gen_ts.py                  write the files above
        python3 gen_ts.py --stub           print a tiny, valid placeholder block (used once, to re-base the Page)
        python3 gen_ts.py --check          exit 0 if data.ts == data.published.ts (Page is current), 1 if the Page needs an EditCanvas
        python3 gen_ts.py --mark-published after a successful EditCanvas: copy data.ts/conc_block.ts/page_head.tsx/page_tail.tsx to *.published.*
"""
import json, re, sys, os, shutil, collections, datetime, zoneinfo

HERE = '/workspace/710labs-mi'
DIST = '/workspace/combined-mi/store_distances.json'
ET = zoneinfo.ZoneInfo('America/New_York')
os.chdir(HERE)
sys.path.insert(0, HERE)
import tiers as TQ

if '--mark-published' in sys.argv:
    for f in ('data.ts', 'conc_block.ts'): shutil.copy(f, f.replace('.ts', '.published.ts'))
    for f in ('page_head', 'page_tail'):
        if os.path.exists(f'{f}.tsx'): open(f'{f}.published.tsx', 'w').write(open(f'{f}.tsx').read().rstrip())
    print('marked published'); sys.exit(0)
if '--check' in sys.argv:
    a = open('data.ts').read(); b = open('data.published.ts').read() if os.path.exists('data.published.ts') else ''
    print('SAME as published' if a == b else 'DIFFERENT from published'); sys.exit(0 if a == b else 1)

e = lambda x: json.dumps(x, ensure_ascii=False)
n = lambda x: (str(int(x)) if float(x) == int(x) else repr(round(float(x), 2)))
money = lambda x: f'${x:g}' if abs(x - round(x)) < 1e-9 else f'${x:.2f}'

if '--stub' in sys.argv:
    print('\n'.join(['// DATA-START', 'const UPDATED = "stub";',
        'const SUMMARY: Summary = { lead: "stub", metrics: [{ value: "0", label: "stub", detail: "stub" }], stores: 1, located: 0, jc: 0, live: 0 };',
        'const PRE = "710-labs-";', 'const TYPES: string[] = ["Flower"];', 'const STORES: Store[] = [["Stub store","Monroe","j:stub",-1,0]];',
        'const HALF: Deal[] = [["Stub",0,"14g",1,0,0,0,"x",-1,"","Standard"]];', 'const OTHER: Deal[] = [["Stub",0,"3.5g",1,0,0,0,"x",-1,"",""]];',
        'const QGRADES: string[] = ["Unspecified"];', 'const QFORMS: string[] = ["Unspecified"];', 'const QCOUNTS: Record<string, number> = {"Unspecified": 1};', 'const CONC_TOTAL = 1;',
        'const CONC: Deal[] = [["Stub",0,"1g",1,0,0,0,"x",0,"",""]];', '// DATA-END', '']), end=''); sys.exit(0)

J = lambda p: json.load(open(p))
PREFIX = [('https://www.jointcommerce.com/dispensaries/', 'j:'), ('https://live.710labs.com/shop/', 'l:')]
def short_url(u):
    u = u or ''
    for a, b in PREFIX:
        if u.startswith(a): return b + u[len(a):]
    return u if u.startswith('http') else ('j:' + u if u else '')

def size_label(sz, g=None, cat=''):
    sz = (sz or '').strip()
    m = re.search(r'\((\d+(?:\.\d+)?g)\)', sz)
    if m: return m.group(1)
    m = re.fullmatch(r'(\d+(?:\.\d+)?)mg', sz)
    if m and cat != 'Edible': return f'{float(m.group(1)) / 1000:g}g'
    if sz: return sz
    if g and cat != 'Edible': return f'{g:g}g'
    return '—'

def thc(meta):
    m = re.search(r'(\d+(?:\.\d+)?)% THC', meta or ''); return m.group(1) + '%' if m else ''

def R(nm, t, sz, p, w, pc, s, c, u, th='', g=''):
    w = w or 0; pc = int(pc or 0)
    m = re.search(r'\((\d+(?:\.\d+)?g)\)\s*$', nm)
    if m and sz in ('', '—'): sz = m.group(1)
    nm = re.sub(r'\s*\(\s*' + re.escape(sz) + r'\s*\)\s*$', '', nm) if sz and sz != '—' else nm
    return dict(n=re.sub(r'\s+', ' ', nm).strip(), t=t, sz=sz, p=float(p), w=float(w) if w else 0, pc=pc, s=s, c=c, u=short_url(u), th=th, g=g)

def strip_brand(nm): return re.sub(r'^\s*710 Labs\s*[-–]?\s*', '', nm, flags=re.I)
HW = re.compile(r'\b(battery|batteries|power case|charger)\b', re.I)       # hardware, not product
def uniq(rows):
    seen = set(); out = []
    for r in rows:
        if not r['p'] or r['p'] <= 0 or HW.search(r['n']): continue
        k = (r['s'], r['c'], r['n'], r['sz'], r['p'])      # city included: chains reuse one store name
        if k in seen or (r['u'] and r['u'] in seen): continue
        seen.add(k)
        if r['u']: seen.add(r['u'])
        out.append(r)
    return out

# ---- rows ----
f = J('final.json'); checked = f['checked']
half = uniq([R(h['n'], 'Flower', '14g', h['p'], h['w'], h['pc'], h['s'], h['c'], h['u'], h['th'], h['t']) for h in f['half']])      # ALL half-oz jars (the old page cut this at 45)
half.sort(key=lambda r: (r['p'], -r['pc'], r['s'], r['n']))
norm = J('norm.json')
oth = []
TRAIL = r'\s+(Concentrate|Vape|Pre-roll|Pre-Roll|Flower)$'
for r in norm:
    if '(Med)' in r['store'] or not r.get('price') or r['cat'] == 'Other': continue          # medical-only menus and batteries/hardware are left out
    cat = 'Pre-roll' if r['cat'].lower() == 'pre-roll' else r['cat']
    if cat == 'Flower' and r.get('g') == 14.0: continue
    if cat == 'Vape' and not r.get('sizeLabel'):
        m_ = re.search(r'-(\d+(?:-\d)?)(mg|g)-\d+$', r.get('url') or '')
        if m_: r = dict(r, sizeLabel=f"{float(m_.group(1).replace('-', '.')):g}{m_.group(2)}")
    row = R(re.sub(TRAIL, '', strip_brand(r['name'])), cat, size_label(r.get('sizeLabel'), r.get('g'), cat), r['price'], r.get('was'), r.get('pct'), r['store'], r['city'], r['url'], thc(r.get('meta')))
    if cat == 'Concentrate': row['q'] = TQ.code(TQ.classify(strip_brand(r['name'])))
    oth.append(row)
nk = lambda x: re.sub(r'[^a-z]', '', x.lower().replace('cannabis', '').replace('recreational', '').replace('company', ''))
jc_stores = {nk(r['store']) for r in norm}
LIVECAT = {'Live Rosin Badder': 'Concentrate', 'Persy Badder': 'Concentrate', 'Persy Sauce': 'Concentrate', 'Persy Rosin': 'Concentrate', 'Close Friends': 'Concentrate',
           'Second Press Rosin': 'Concentrate', 'Live Rosin': 'Concentrate', 'Water Hash': 'Concentrate', 'Live Rosin Disposable': 'Vape', 'Persy Pods': 'Vape',
           'Live Rosin Pods': 'Vape', 'Noodle Doinks': 'Pre-roll', 'Persy Doinks': 'Pre-roll', 'Flower': 'Flower'}
for r in J('rows.json'):        # live.710labs.com shop pages: stores with NO JointCommerce 710 menu
    cat = LIVECAT.get(r['fmt'])
    if not cat or nk(r['store']) in jc_stores or not r.get('price') or not r.get('mg'): continue
    if cat == 'Flower' and r['mg'] == 14000: continue
    nm = r['name'] if cat == 'Flower' else f"{r['name']} {r['fmt']}"
    row = R(nm, cat, f"{r['mg'] / 1000:g}g", r['price'], 0, 0, r['store'], r['city'], r['url'])
    if cat == 'Concentrate': row['q'] = TQ.code(TQ.classify(r['name'], r['fmt']))
    oth.append(row)
oth = uniq(oth)
conc = [r for r in oth if r['t'] == 'Concentrate']
other = [r for r in oth if r['t'] != 'Concentrate']
gradeof = lambda r: TQ.grade(TQ.decode(r['q'])['line'], TQ.decode(r['q'])['tier'])
conc.sort(key=lambda r: (gradeof(r), r['p'], -r['pc'], r['s'], r['n']))
other.sort(key=lambda r: (r['p'], -r['pc'], r['s'], r['n']))

# ---- stores, link tails, distances ----
dc = J(DIST) if os.path.exists(DIST) else dict(stores={})
MID = {'j': '/menus/', 'l': '/product/'}
def split_url(u):
    if len(u) > 2 and u[1] == ':' and u[0] in 'jl':
        k = u[:2] + u[2:].split('/')[0]; rest = u[len(k):]
        if rest.startswith(MID[u[0]]) and len(rest) > len(MID[u[0]]): return k, rest[len(MID[u[0]]):]
        return k, '!' + rest.lstrip('/')
    return '', '!' + u
types = []; stores = []; sidx = {}
def ti(t):
    if t not in types: types.append(t)
    return types.index(t)
def si(r):
    k, tail = split_url(r['u']); key = (r['s'], r['c'], k)
    if key not in sidx: sidx[key] = len(stores); stores.append(key)
    return sidx[key], tail
allrows = half + other + conc
tails = [split_url(r['u'])[1] for r in allrows if r['u'].startswith('j:')]
PRE = '710-labs-'
def row_ts(r):
    i, tail = si(r)
    if tail.startswith(PRE): tail = '~' + tail[len(PRE):]
    return '[' + ','.join([e(r['n']), str(ti(r['t'])), e(r['sz']), n(r['p']), n(r['w']), str(r['pc']), str(i), e(tail), str(r['q']) if 'q' in r else '-1', e(r['th']), e(r['g'])]) + ']'
ti('Flower'); ti('Vape'); ti('Pre-roll'); ti('Concentrate')
half_ts = [row_ts(r) + ',' for r in half]
other_ts = [row_ts(r) + ',' for r in other]
conc_ts = [row_ts(r) + ',' for r in conc]
stlines = []; located = 0; missing = []
for (name, city, k) in stores:
    v = dc['stores'].get(k) if k else None
    if v and v.get('miles') is not None: stlines.append(f'[{e(name)},{e(city)},{e(k)},{n(v["miles"])},{int(v["minutes"])}],'); located += 1
    else: stlines.append(f'[{e(name)},{e(city)},{e(k)},-1,0],'); missing.append(k)
json.dump({k: dict(name=nm, city=c) for (nm, c, k) in stores if k}, open('store_keys_710.json', 'w'), indent=0)

# ---- summary text (generated, so the twice-daily refresh keeps it right) ----
def where(rs, k=4):
    names = []
    for r in rs:
        x = f"{r['s']}" if r['s'] not in names else None
        if x: names.append(x)
    return ', '.join(names[:k]) + (f' and {len(names) - k} more' if len(names) > k else '')
deli = [r for r in half if r['g'] == 'Deli-style']; reg = [r for r in half if r['g'] != 'Deli-style']
parts = []
if deli:
    c = min(r['p'] for r in deli); parts.append(f"The lowest deli-style half-ounce jar is {money(c)} at {where([r for r in deli if r['p'] == c])}.")
if reg:
    c = min(r['p'] for r in reg); rr = [r for r in reg if r['p'] == c]
    w = max((r['w'] for r in rr), default=0)
    parts.append(f"The lowest regular 710 jar is {money(c)}" + (f", down from {money(w)}," if w else '') + f" at {where(rr)}.")
dist_of = lambda r: (dc['stores'].get(split_url(r['u'])[0]) or {})
near = [r for r in half if dist_of(r).get('miles') is not None]
if near:
    d0 = min(dist_of(r)['miles'] for r in near); nr = min([r for r in near if dist_of(r)['miles'] == d0], key=lambda r: r['p'])
    parts.append(f"The nearest half-ounce jar to Monroe is {money(nr['p'])} at {nr['s']} ({dist_of(nr)['miles']:g} mi, about {dist_of(nr)['minutes']} min).")
cheapest = half[0] if half else None
sale = sum(1 for r in allrows if r['pc'])
nstores = len(stores)
metrics = [dict(value=str(len(half)), label='Half-oz jars found', detail=f"at {len({r['s'] + r['c'] for r in half})} stores, {sum(1 for r in half if r['pc'])} on sale"),
           dict(value=money(cheapest['p']) if cheapest else '—', label='Cheapest half-oz', detail=(f"{cheapest['g'].lower()}, {where([r for r in half if r['p'] == cheapest['p']], 2)}" if cheapest else '')),
           dict(value=f'{len(allrows):,}', label='Listings on this page', detail=f"at {nstores} stores, {sale:,} on sale"),
           dict(value=f'{located} of {nstores}', label='Stores with a drive time', detail=f"{nstores - located} show a dash (not located)")]
summary = dict(lead=' '.join(parts), metrics=metrics, stores=nstores, located=located, jc=f.get('stores_jc', 0), live=f.get('live_stores', 0))

# ---- concentrates: counts per grade ----
cnt = collections.Counter(TQ.GRADES[gradeof(r)] for r in conc)
qcounts = {g: cnt[g] for g in TQ.GRADES if cnt[g]}
conc_block = '\n'.join(['const QGRADES: string[] = ' + e(TQ.GRADES) + ';', 'const QFORMS: string[] = ' + e(TQ.TYPES) + ';', 'const QCOUNTS: Record<string, number> = ' + e(qcounts) + ';',
    f'const CONC_TOTAL = {len(conc)};', '// Concentrate rows (Deal format, quality code in field 9), best grade first then cheapest', 'const CONC: Deal[] = [', *conc_ts, '];'])
block = '\n'.join(['// DATA-START', f'const UPDATED = {e(checked)};', 'const SUMMARY: Summary = ' + e(summary) + ';', f'const PRE = {e(PRE)};', 'const TYPES: string[] = ' + e(types) + ';',
    'const STORES: Store[] = [', *stlines, '];', 'const HALF: Deal[] = [', *half_ts, '];', 'const OTHER: Deal[] = [', *other_ts, '];', conc_block, '// DATA-END', ''])
open('data.ts', 'w').write(block)
open('conc_block.ts', 'w').write(conc_block)
print(f'UPDATED {checked}: half-oz {len(half)}, other {len(other)} {dict(collections.Counter(r["t"] for r in other))}, concentrates {len(conc)}; total rows {len(allrows)} (distinct links {len({r["u"] for r in allrows})})')
print(f'stores {nstores}; distance known {located}; missing {len(missing)}: {sorted(missing)}; data.ts {len(block):,} bytes')
if missing: print(f'NOTE: {len(missing)} stores have no cached distance (shown as a dash). run_all.sh calls update_distances.py --keys store_keys_710.json, then this script again.')
