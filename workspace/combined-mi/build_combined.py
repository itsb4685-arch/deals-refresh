#!/usr/bin/env python3
"""Regenerate the combined Michigan Cannabis Brand Deals page's DATA block.

Runs NOTHING itself: it only reads the outputs the six brand pipelines already wrote
(run each /workspace/<brand>-mi/run_all.sh first), selects a capped, readable set of rows
per brand and writes /workspace/combined-mi/data_block.ts:

    // DATA-START
    const UPDATED = "...";            // earliest pipeline "checked" time, ET
    const BRANDS: Brand[] = [ ... ];
    // DATA-END

Refresh of the Page (twice daily routine):
  1. run the six run_all.sh scripts, then `python3 build_combined.py`
  2. EditCanvas on the combined Page: old_string = contents of data_block.published.ts
     (the block currently on the Page), new_string = contents of data_block.ts
  3. after a successful EditCanvas: `python3 build_combined.py --mark-published`
Use `--check` to see whether data_block.ts differs from what is published.
"""
import json, re, sys, os, shutil, datetime, zoneinfo
from collections import Counter

W = '/workspace'
OUT = f'{W}/combined-mi'
ET = zoneinfo.ZoneInfo('America/New_York')

if '--mark-published' in sys.argv:
    shutil.copy(f'{OUT}/data_block.ts', f'{OUT}/data_block.published.ts')
    for f in ('page_head', 'page_tail'): open(f'{OUT}/{f}.published.tsx', 'w').write(open(f'{OUT}/{f}.tsx').read().rstrip())      # page code currently on the Page (old_string for the next page-code EditCanvas)
    print('marked published'); sys.exit(0)
if '--check' in sys.argv:
    a = open(f'{OUT}/data_block.ts').read(); b = open(f'{OUT}/data_block.published.ts').read() if os.path.exists(f'{OUT}/data_block.published.ts') else ''
    print('SAME as published' if a == b else 'DIFFERENT from published'); sys.exit(0 if a == b else 1)

J = lambda p: json.load(open(f'{W}/{p}'))
sys.path.insert(0, f'{W}/710labs-mi')
import tiers as TQ          # shared 710 Labs concentrate quality classifier (tier / line / form); see /workspace/710labs-mi/tiers.py

PREFIX = [('https://www.jointcommerce.com/dispensaries/', 'j:'), ('https://live.710labs.com/shop/', 'l:'), ('https://weedmaps.com/dispensaries/', 'w:')]
def short_url(u):
    u = u or ''
    for a, b in PREFIX:
        if u.startswith(a): return b + u[len(a):]
    if '/' not in u.split('?')[0] and u == '': return ''
    return u if u.startswith('http') else 'j:' + u      # stiiizy/other pipelines store bare JC paths

def size_label(sz, g=None, cat=''):
    sz = (sz or '').strip()
    m = re.search(r'\((\d+(?:\.\d+)?g)\)', sz)
    if m: return m.group(1)
    m = re.fullmatch(r'(\d+(?:\.\d+)?)mg', sz)
    if m and cat != 'Edible': return f'{float(m.group(1)) / 1000:g}g'
    if sz: return sz
    if g and cat != 'Edible': return f'{g:g}g'
    return '—'

def R(n, t, sz, p, w, pc, s, c, u):
    w = w or 0; pc = int(pc or 0)
    m = re.search(r'\((\d+(?:\.\d+)?g)\)\s*$', n)
    if m and sz in ('', '—'): sz = m.group(1)                                   # size only given in the name
    n = re.sub(r'\s*\(\s*' + re.escape(sz) + r'\s*\)\s*$', '', n) if sz and sz != '—' else n   # name already ends with its size
    return dict(n=re.sub(r'\s+', ' ', n).strip(), t=t, sz=sz, p=float(p), w=float(w) if w else 0, pc=pc, s=s, c=c, u=short_url(u))

def strip_brand(n, brand_re):
    return re.sub(r'^\s*(' + brand_re + r')\s*[-–]?\s*', '', n, flags=re.I)

HW = re.compile(r'\b(battery|batteries|power case|charger)\b', re.I)   # hardware, not product
def cap_store(rows, n, per):
    out = []; c = Counter()
    for r in rows:
        if c[r['s']] >= per: continue
        c[r['s']] += 1; out.append(r)
        if len(out) >= n: break
    return out

def uniq(rows):
    seen = set(); out = []
    for r in rows:
        if not r['p'] or r['p'] <= 0 or HW.search(r['n']): continue
        k = (r['s'], r['c'], r['n'], r['sz'], r['p'])      # city included: chains reuse one store name (Jars Cannabis in Flint / Madison Heights / Utica)
        uk = r['u'] if r['u'] and not r['u'].startswith('w:') else None     # Weedmaps links are store pages, shared by many items
        if k in seen or (uk and uk in seen): continue
        seen.add(k)
        if uk: seen.add(uk)
        out.append(r)
    return out

def select(rows, cap, per_store=6, per_name=8, seed=10, per_group=4):
    """Headline items, then the cheapest options (regular price or sale) in every type + size, then overall cheapest and
    best-discounted rows, then fill up to `cap` round-robin over types (cheapest / best discount)."""
    rows = uniq(rows)
    cheap = sorted(rows, key=lambda r: (r['p'], -r['pc'], r['s']))
    disc = sorted([r for r in rows if r['pc'] > 0], key=lambda r: (-r['pc'], r['p'], r['s']))
    sel = []; ids = set(); cs = Counter(); cn = Counter()
    def add(r, ps=per_store, pn=per_name):
        if id(r) in ids or len(sel) >= cap or cs[r['s']] >= ps or cn[(r['n'], r['sz'])] >= pn: return False
        ids.add(id(r)); sel.append(r); cs[r['s']] += 1; cn[(r['n'], r['sz'])] += 1; return True
    for r in [cheapest(rows) if rows else None, bestdisc(rows)]:     # the headline's items must be in the table
        if r is not None and id(r) not in ids and len(sel) < cap: ids.add(id(r)); sel.append(r); cs[r['s']] += 1; cn[(r['n'], r['sz'])] += 1
    # cheapest options per type + size, across stores (regular-priced and sale alike)
    groups = {}
    for r in cheap: groups.setdefault((r['t'], r['sz']), []).append(r)
    order = sorted(groups, key=lambda k: (-len(groups[k]), k))
    for k in order:
        g = groups[k]; want = min(per_group + (2 if len(g) >= 150 else 0) + (2 if len(g) >= 600 else 0), len(g))
        have = 0
        for r in g:
            if have >= want or len(sel) >= cap: break
            if id(r) in ids: have += 1; continue
            if add(r): have += 1
    for lst in (cheap, disc):
        k = 0
        for r in lst:
            if k >= seed: break
            if id(r) in ids: k += 1; continue
            if add(r): k += 1
    types = sorted({r['t'] for r in rows})
    qc = {t: iter([r for r in cheap if r['t'] == t]) for t in types}
    qd = {t: iter([r for r in disc if r['t'] == t]) for t in types}
    live = True
    while len(sel) < cap and live:
        live = False
        for t in types:
            for q in (qc[t], qd[t]):
                for r in q:
                    live = True
                    if id(r) in ids: continue
                    if add(r): break
    sel.sort(key=lambda r: (r['p'], -r['pc'], r['s'], r['n']))
    return sel, rows

def deep_select(rows, cap):
    """Every distinct product + size, with its N cheapest store listings (N as large as fits under `cap`),
    then the best discounts that are left, up to `cap`. Headline items are always included."""
    rows = uniq(rows)
    if not rows: return [], rows
    groups = {}
    for r in sorted(rows, key=lambda r: (r['p'], -r['pc'], r['s'])): groups.setdefault((r['t'], r['n'], r['sz']), []).append(r)
    cnt = lambda N: sum(min(N, len(g)) for g in groups.values())
    top = max(len(g) for g in groups.values())
    sel = []; ids = set()
    def add(r):
        if id(r) not in ids and len(sel) < cap: ids.add(id(r)); sel.append(r); return True
        return False
    for r in [cheapest(rows), bestdisc(rows)]:
        if r is not None: add(r)
    if cnt(1) > cap:       # more distinct products than rows: half the cheapest, half the best discounts
        firsts = [g[0] for g in groups.values()]
        for r in sorted(firsts, key=lambda r: (r['p'], -r['pc'])):
            if len(sel) >= cap // 2: break
            add(r)
        for r in sorted(firsts, key=lambda r: (-r['pc'], r['p'])):
            if len(sel) >= cap: break
            add(r)
    else:
        N = 1
        while N < top and cnt(N + 1) <= cap: N += 1
        for g in groups.values():
            for r in g[:N]: add(r)
        for r in sorted(rows, key=lambda r: (-r['pc'], r['p'])):   # leftover room: best discounts
            if len(sel) >= cap: break
            if r['pc'] > 0: add(r)
    sel.sort(key=lambda r: (r['p'], -r['pc'], r['s'], r['n']))
    return sel, rows

def desc(r):
    sz = f" ({r['sz']})" if r['sz'] not in ('', '—') else ''
    return f"{r['n']}{sz} at {r['s']}, {r['c']}"
def money(x): return f'${x:g}' if abs(x - round(x)) < 1e-9 else f'${x:.2f}'
def cheapest(rows): return min(rows, key=lambda r: (r['p'], -r['pc']))
def bestdisc(rows):
    d = [r for r in rows if r['pc'] > 0]
    return max(d, key=lambda r: (r['pc'], r['w'] - r['p'], -r['p'])) if d else None
def headline(rows):
    c = cheapest(rows); b = bestdisc(rows)
    s = f"Cheapest: {money(c['p'])} {desc(c)}"
    if c['pc']: s += f" ({c['pc']}% off)"
    if b is c and c["pc"]: s += " (also the best discount)"
    if b and b is not c: s += f" · Best discount: {b['pc']}% off, {money(b['p'])} (was {money(b['w'])}) {desc(b)}"
    return s

def checked_dt(s): return datetime.datetime.strptime(s.replace(' ET', ''), '%b %d, %Y, %I:%M %p').replace(tzinfo=ET)
def fmt_et(d): return d.strftime('%b %-d, %Y, %-I:%M %p') + ' ET'

# ---- row caps per table (tune here; the data block grows ~100 bytes per row) ----
CAPS = dict(flight=300, backpackboyz=300, fob=300, sd=300, stiiizy=300, bodega=250, muha=300, clout=300, monopoly=300,
            conc=2200, vape=440, preroll=380, flower=190, disc=25, other=40, reg=60, deli=20)

brands = []; checked = {}

# ---- Weedmaps rows (weedmaps-mi/run_all.sh -> weedmaps-mi/rows.json) + cross-source dedupe ----
# Weedmaps supplies item lists, prices, sale prices, discounts, sizes and categories for 710 Labs, Fear of Boof, STIIIZY, Muha Meds and Super Dope
# at MI rec/hybrid stores <= 120 driving min from Monroe. JointCommerce keeps its in/out of stock flags and links; live.710labs.com stays for 710 Labs.
import store_identity as SI
try:
    WMD = J('weedmaps-mi/rows.json'); WMR = WMD['rows']
except Exception as _e:
    print('WARNING: no Weedmaps rows:', _e); WMD = dict(meta={}); WMR = []
NOW = datetime.datetime.now(ET)
def wm_fresh(r):          # the store's Weedmaps menu synced within 24 h -> its prices win over a JointCommerce copy of the same item
    try: return (NOW - datetime.datetime.fromisoformat(r['menu_upd'].replace('Z', '+00:00'))).total_seconds() < 86400
    except Exception: return False
WSZ = re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(g|mg)\b', re.I)
def wm_rows(brand, strip=None):
    out = []
    for r in WMR:
        if r['brand'] != brand: continue
        nm = strip_brand(r['n'], strip) if strip else r['n']
        nm = re.sub(r'^[\s\-–|]+', '', nm).strip() or r['n']
        m_ = WSZ.search(r['n'])         # the size printed in the item name beats Weedmaps' package weight (which is sometimes the device weight)
        sz = f"{float(m_.group(1)):g}{m_.group(2).lower()}" if m_ else r['sz']
        if sz.endswith('mg') and r['t'] != 'Edible': sz = f'{float(sz[:-2]) / 1000:g}g'
        if not re.match(r'^\d', sz or ''): sz = '—'
        if sz == '—' and r['t'] != 'Edible': MERGE['wm_no_size_skipped'] += 1; continue      # no size anywhere: not shown (never guessed)
        nm = re.sub(r'\s*\|\s*\d+(?:\.\d+)?\s*(?:g|mg)\s*(?=\||$)', '', nm, flags=re.I).strip(' |') or nm     # drop "| 1g" name segments
        x = R(nm, r['t'], sz, r['p'], r['w'], r['pc'], r['s'], r['c'], 'https://weedmaps.com/dispensaries/' + r['slug'])
        x.update(wu=r['u'], src='wm', fresh=wm_fresh(r), sub=r.get('sub', '')); out.append(x)
    return out
GENERIC = set('flower buds bud prepack pre pack packed indoor vape vapes cartridge cart carts disposable disposables aio all in one pod pods the and of rec recreational smalls premium oz eighth quarter half gram grams'.split())
def nkey(n):
    n = re.sub(r'\b\d+(?:\.\d+)?\s*(?:mg|g|gram|grams|oz)\b|\b\d/\d\b', ' ', n.lower())
    n = re.sub(r'710 ?labs|fear of boof|super ?dope|stiii?zy|muha ?meds|muha|bodega boyz|clout king|monopoly melts?', ' ', n)
    toks = [t for t in re.split(r'[^a-z0-9#]+', n.replace('#', ' #')) if t and t not in GENERIC]
    return ' '.join(sorted(toks))
_STORE_GROUP = {}
def sgroup(r):
    k = split_url_key(r['u'])
    return _STORE_GROUP.get(k, k or (r['s'], r['c']))
def split_url_key(u):
    if len(u) > 2 and u[1] == ':' and u[0] in 'jlwd': return u[:2] + u[2:].split('/')[0]
    return ''
import glob as _glob
_keys = set()
for _f in _glob.glob(f'{W}/*/jcs/*.html') + _glob.glob(f'{W}/*/raw/menus/*.html'): _keys.add('j:' + os.path.basename(_f)[:-5])
for _f in _glob.glob(f'{W}/710labs-mi/stores/*.html'): _keys.add('l:' + os.path.basename(_f)[:-5])
for _f in (f'{W}/weedmaps-mi/listings.json', f'{W}/superdope-mi/wm_listings.json'):
    try: _keys |= {'w:' + x['slug'] for x in json.load(open(_f))}
    except Exception: pass
_names = {}
try: _names = {k: v.get('name') for k, v in json.load(open(f'{OUT}/store_distances.json'))['stores'].items()}
except Exception: pass
_GRP, _ADDR = SI.build(sorted(_keys), _names)
for _k, _g in _GRP.items(): _STORE_GROUP[_k] = min(_g)
print('store identity:', len(_keys), 'keys,', sum(1 for g in {tuple(sorted(g)) for g in _GRP.values()} if len(g) > 1), 'multi-key stores')
MERGE = Counter()
def merge_wm(rows, wm):
    """rows (JointCommerce / live shop) + Weedmaps rows of one brand. Same item = same store (address/license identity), type, size and
    normalized name. A match keeps the JointCommerce row (link + stock flag) and takes the Weedmaps prices when that store's Weedmaps menu
    is fresh (synced < 24 h). Unmatched Weedmaps rows are added."""
    idx = {}
    for r in rows: idx.setdefault((sgroup(r), r['t'], r['sz'], nkey(r['n'])), r)
    out = list(rows)
    for w in wm:
        k = (sgroup(w), w['t'], w['sz'], nkey(w['n']))
        o = idx.get(k)
        if o is None: idx[k] = w; out.append(w); MERGE['wm_only'] += 1; continue
        if o.get('src') == 'wm': MERGE['wm_dup'] += 1; continue
        MERGE['matched'] += 1
        if w['fresh']:
            o.update(p=w['p'], w=w['w'], pc=w['pc'], wm_price=1); MERGE['wm_price'] += 1
        o.setdefault('wu', w['wu'])
    return out


# ---- Dutchie rows (dutchie-mi/run_all.sh -> dutchie-mi/rows.json), Dec 18 2026 ----
# Dutchie (the stores' own embedded menus) is the main replacement for JointCommerce. Weedmaps rows stay as they are.
# A Dutchie store is matched to the existing JointCommerce / Weedmaps store keys by street address, else by coordinates (< 150 m),
# so the same store+type+size+product from two sources is one listing. JointCommerce rows of a brand are dropped at a store when
# Dutchie (or Weedmaps) lists that brand at that store with at least 60% as many rows: JointCommerce stays only as a fallback.
import math as _math
try:
    DUT = J('dutchie-mi/rows.json'); DUTR = DUT['rows']; DUTS = DUT.get('stores', {})
except Exception as _e:
    print('WARNING: no Dutchie rows:', _e); DUT = dict(meta={}); DUTR = []; DUTS = {}
_DL = {}
try: _DL = J('dutchie-mi/listings.json')
except Exception: pass
def _hav(a, b, c, d):
    R_ = 6371000; p1, p2 = _math.radians(a), _math.radians(c); dp = p2 - p1; dl = _math.radians(d - b)
    return 2 * R_ * _math.asin(_math.sqrt(_math.sin(dp / 2) ** 2 + _math.cos(p1) * _math.cos(p2) * _math.sin(dl / 2) ** 2))
_DMAP = {}      # dutchie cName -> existing store key (j:/w:/l:) or None
try:
    _addr = json.load(open(f'{OUT}/store_addresses.json'))
    _dist = json.load(open(f'{OUT}/store_distances.json'))['stores']
    _ex = []
    for _k in set(_dist) | set(_addr):
        if _k[:2] not in ('j:', 'w:', 'l:'): continue
        _a = _addr.get(_k) or {}; _dd = _dist.get(_k) or {}
        _ex.append((_k, _a.get('addr_id') or SI.addr_id(_a.get('street'), _a.get('zip'), _a.get('city')), _dd.get('lat'), _dd.get('lon')))
    for _cn in set(DUTS) | set(_DL):
        _loc = (_DL.get(_cn) or {}).get('location') or {}
        _st = DUTS.get(_cn) or {}
        _aid = SI.addr_id(_loc.get('ln1') or _st.get('street'), _loc.get('zipcode') or _st.get('zip'), _loc.get('city') or _st.get('city'))
        _m = [_k for _k, _a, _, _ in _ex if _aid and _a == _aid]
        if not _m:
            _la, _lo = _st.get('lat'), _st.get('lon')
            if _la is None:
                _g = (_loc.get('geometry') or {}).get('coordinates') or [None, None]; _lo, _la = _g[0], _g[1]
            if _la is not None:
                _c = sorted((_hav(_la, _lo, _y, _x), _k) for _k, _, _y, _x in _ex if _y is not None)
                _m = [_k for _d, _k in _c[:1] if _d < 150]
        _DMAP[_cn] = (sorted(_m, key=lambda k: (k[0] != 'j', k))[0] if _m else None)
    print('Dutchie stores:', len(_DMAP), 'matched to an existing store:', sum(1 for v in _DMAP.values() if v), 'Dutchie rows:', len(DUTR), 'checked', DUT.get('meta', {}).get('checked'))
except Exception as _e:
    print('WARNING: Dutchie store matching failed:', _e)
DGK = {}        # dutchie row url -> store group
_DKEY_GROUP = {}   # 'd:<cName>' -> store group
def dut_rows(brand, strip=None):
    out = []
    for r in DUTR:
        if r['brand'] != brand: continue
        nm = r['n']
        if strip: nm = strip_brand(nm, strip)
        nm = re.sub(r'\s*\|\s*\d+(?:\.\d+)?\s*(?:g|mg)\s*(?=\||$)', '', nm, flags=re.I)
        nm = re.sub(r'\s*\|\s*', ' | ', nm).strip(' |-–') or r['n']
        sz = r['sz'] or '—'
        if sz == '—' and r['t'] != 'Edible': MERGE['dut_no_size_skipped'] += 1; continue
        x = R(nm, r['t'], sz, r['p'], r['w'], r['pc'], r['s'], r['c'], r['u'])
        x['u'] = 'd:' + r['slug'] + '/!' + r['u']      # key d:<dutchie store> for store identity/distances; tail = the full Dutchie product link
        k = _DMAP.get(r['slug'])
        x.update(src='d', fresh=True, wu=r['u'], gk=(_STORE_GROUP.get(k, k) if k else 'd:' + r['slug'])); DGK[x['u']] = x['gk']; _DKEY_GROUP['d:' + r['slug']] = x['gk']
        out.append(x)
    return out
_sgroup0 = sgroup
def sgroup(r):
    if r.get('gk'): return r['gk']
    if r.get('u') in DGK: return DGK[r['u']]
    return _sgroup0(r)
def _is_jc(r):
    u = r.get('u') or ''
    return not r.get('src') and not r.get('wu') and (u.startswith('j:') or not re.match(r'^[a-z]+:', u) or u.startswith('http') and 'jointcommerce.com' in u)
DSTAT = {}
DUT_CHECKED = DUT.get('meta', {}).get('checked')
def use_dutchie(rows, brand, strip=None):
    """merge Dutchie rows of one brand, then drop JointCommerce rows at stores Dutchie/Weedmaps cover for that brand."""
    dr = dut_rows(brand, strip)
    rows = list(rows)
    if dr: rows = merge_wm(rows, dr)
    cov = Counter(); jc = Counter()
    for r in rows:
        if r.get('src') in ('d', 'wm'): cov[sgroup(r)] += 1
        elif _is_jc(r): jc[sgroup(r)] += 1
    drop = {g for g, n in jc.items() if cov.get(g, 0) >= 0.6 * n}
    out = [r for r in rows if not (_is_jc(r) and sgroup(r) in drop)]
    DSTAT[brand] = dict(dutchie=len(dr), jc_before=sum(jc.values()), jc_dropped=len(rows) - len(out), jc_kept=sum(jc.values()) - (len(rows) - len(out)))
    return out

for _cn, _k in _DMAP.items():
    if _k: _STORE_GROUP['d:' + _cn] = _STORE_GROUP.get(_k, _k)      # Dutchie store key -> same physical store group as its matched j:/w: key
# ---- 1. 710 Labs ----
f = J('710labs-mi/final.json'); checked['710 Labs'] = f['checked']
half = [R(h['n'], 'Flower', '14g', h['p'], h['w'], h['pc'], h['s'], h['c'], h['u']) | {'tier': h['t']} for h in f['half']]
half = uniq(half)
_wm7 = wm_rows('710 Labs', '710 Labs')
half = merge_wm(half, [r | {'tier': 'Deli-style' if re.search(r'\bdeli\b', r['n'], re.I) else 'Regular'} for r in _wm7 if r['t'] == 'Flower' and r['sz'] == '14g'])
_dh = [r | {'tier': 'Deli-style' if re.search(r'\bdeli\b', r['n'], re.I) else 'Regular'} for r in dut_rows('710 Labs', '710 Labs') if r['t'] == 'Flower' and r['sz'] == '14g']
if _dh:   # Dec 18: merge only the Dutchie 14g flower rows, then drop JC 14g rows at stores Dutchie/Weedmaps cover
    half = merge_wm(half, _dh)
    _cov = Counter(sgroup(r) for r in half if r.get('src') in ('d', 'wm')); _jc = Counter(sgroup(r) for r in half if _is_jc(r))
    _drop = {g for g, n in _jc.items() if _cov.get(g, 0) >= 0.6 * n}; _n0 = len(half)
    half = [r for r in half if not (_is_jc(r) and sgroup(r) in _drop)]
    DSTAT['710 Labs (14g)'] = dict(dutchie=len(_dh), jc_before=sum(_jc.values()), jc_dropped=_n0 - len(half), jc_kept=sum(_jc.values()) - (_n0 - len(half)))
for h in half: h.setdefault('tier', 'Deli-style' if re.search(r'\bdeli\b', h['n'], re.I) else 'Regular')
deli_all = sorted([h for h in half if h['tier'] == 'Deli-style'], key=lambda r: (r['p'], -r['pc'], r['s']))
deli = cap_store(deli_all, CAPS['deli'], 8)
reg = sorted([h for h in half if h['tier'] != 'Deli-style'], key=lambda r: (r['p'], -r['pc'], r['s']))
reg_sel = cap_store(reg, CAPS['reg'], 6)
norm = J('710labs-mi/norm.json')
oth = []
TRAIL = r'\s+(Concentrate|Vape|Pre-roll|Pre-Roll|Flower)$'
for r in norm:
    if '(Med)' in r['store'] or not r.get('price') or r['cat'] == 'Other': continue
    cat = 'Pre-roll' if r['cat'].lower() == 'pre-roll' else r['cat']
    if cat == 'Flower' and r.get('g') == 14.0: continue
    if cat == 'Vape' and not r.get('sizeLabel'):          # size missing from the menu facts: recover it from the link (e.g. ...-1000mg-123)
        m_ = re.search(r'-(\d+(?:-\d)?)(mg|g)-\d+$', r.get('url') or '')
        if m_:
            v_ = float(m_.group(1).replace('-', '.'))
            r = dict(r, sizeLabel=f'{v_:g}{m_.group(2)}')
    row = R(re.sub(TRAIL, '', strip_brand(r['name'], '710 Labs')), cat, size_label(r.get('sizeLabel'), r.get('g'), cat), r['price'], r.get('was'), r.get('pct'), r['store'], r['city'], r['url'])
    if cat == 'Concentrate': row['q'] = TQ.code(TQ.classify(strip_brand(r['name'], '710 Labs')))      # quality code (line*100 + tier*10 + form)
    oth.append(row)
# 710 Labs live-shop menus (live.710labs.com): stores that have NO JointCommerce 710 menu. Their concentrates, vapes,
# pre-rolls and non-14g flower were never used before (only their 14g jars were).
nk = lambda x: re.sub(r'[^a-z]', '', x.lower().replace('cannabis', '').replace('recreational', '').replace('company', ''))
jc_stores = {nk(r['store']) for r in norm}
LIVECAT = {'Live Rosin Badder': 'Concentrate', 'Persy Badder': 'Concentrate', 'Persy Sauce': 'Concentrate', 'Persy Rosin': 'Concentrate', 'Close Friends': 'Concentrate',
           'Second Press Rosin': 'Concentrate', 'Live Rosin': 'Concentrate', 'Water Hash': 'Concentrate', 'Live Rosin Disposable': 'Vape', 'Persy Pods': 'Vape',
           'Live Rosin Pods': 'Vape', 'Noodle Doinks': 'Pre-roll', 'Persy Doinks': 'Pre-roll', 'Flower': 'Flower'}
nlive = 0
for r in J('710labs-mi/rows.json'):
    cat = LIVECAT.get(r['fmt'])
    if not cat or nk(r['store']) in jc_stores or not r.get('price') or not r.get('mg'): continue
    if cat == 'Flower' and r['mg'] == 14000: continue
    nm = r['name'] if cat == 'Flower' else f"{r['name']} {r['fmt']}"
    row = R(nm, cat, f"{r['mg'] / 1000:g}g", r['price'], 0, 0, r['store'], r['city'], r['url']); nlive += 1
    if cat == 'Concentrate': row['q'] = TQ.code(TQ.classify(r['name'], r['fmt']))
    oth.append(row)
oth_all = uniq(oth)
_wmo = [r for r in _wm7 if not (r['t'] == 'Flower' and r['sz'] == '14g')]
for r in _wmo:
    if r['t'] == 'Concentrate': r['q'] = TQ.code(TQ.classify(r['n']))
oth_all = merge_wm(oth_all, _wmo)
_do = [r for r in dut_rows('710 Labs', '710 Labs') if not (r['t'] == 'Flower' and r['sz'] == '14g')]
if _do:
    oth_all = merge_wm(oth_all, _do)
    _cov = Counter(sgroup(r) for r in oth_all if r.get('src') in ('d', 'wm')); _jc = Counter(sgroup(r) for r in oth_all if _is_jc(r))
    _drop = {g for g, n in _jc.items() if _cov.get(g, 0) >= 0.6 * n}; _n0 = len(oth_all)
    oth_all = [r for r in oth_all if not (_is_jc(r) and sgroup(r) in _drop)]
    for r in _do:
        if r['t'] == 'Concentrate' and 'q' not in r: r['q'] = TQ.code(TQ.classify(r['n']))
    DSTAT['710 Labs'] = dict(dutchie=len(_do) + len(_dh), jc_before=sum(_jc.values()), jc_dropped=_n0 - len(oth_all))
print('710 other listings:', len(oth_all), 'of which live-shop-only stores:', nlive, Counter(r['t'] for r in oth_all))
oth_tables = []
def cat_table(title, pool, cap, **kw):
    sel, al = deep_select(pool, cap)
    if sel: oth_tables.append(dict(title=title, rows=sel, total=len(al), pool=al))
cat_table('Biggest discounts (non-half-oz items on sale)', [r for r in oth_all if r['pc'] > 0], CAPS['disc'])
cat_table('Concentrates by quality (Close Friends, Persy, numbered tiers, live rosin, 2nd press): every product and size', [r for r in oth_all if r['t'] == 'Concentrate'], CAPS['conc'])
cat_table('Vapes and vape pods, cheapest first', [r for r in oth_all if r['t'] == 'Vape'], CAPS['vape'])
cat_table('Pre-rolls, cheapest first', [r for r in oth_all if r['t'] == 'Pre-roll'], CAPS['preroll'])
cat_table('Flower in other sizes (3.5g, 7g, 28g, deli grams), cheapest first', [r for r in oth_all if r['t'] == 'Flower'], CAPS['flower'])
rest = [r for r in oth_all if r['t'] not in ('Concentrate', 'Vape', 'Pre-roll', 'Flower')]
cat_table('Other 710 Labs items', rest, CAPS['other'])
cr = cheapest(half); cd = cheapest(deli_all) if deli_all else None; cg = cheapest(reg) if reg else None
parts = []
if cd and cd['p'] <= cg['p']: parts.append(f"Cheapest ½ oz jar: {money(cd['p'])} deli-style {desc(cd)}")
else: parts.append(f"Cheapest ½ oz jar: {money(cr['p'])} {desc(cr)}")
if cg and (not cd or cg['p'] != cr['p'] or cd['p'] < cg['p']): parts.append(f"Cheapest regular jar: {money(cg['p'])}" + (f" (was {money(cg['w'])}, {cg['pc']}% off)" if cg['pc'] else '') + f" {desc(cg)}")
bd = bestdisc(half + oth_all)
if bd: parts.append(f"Best discount overall: {bd['pc']}% off, {money(bd['p'])} (was {money(bd['w'])}) {desc(bd)}")
brands.append(dict(id='710-labs', name='710 Labs', source='710 Labs live shop menus + JointCommerce + Weedmaps', headline=' · '.join(parts),
    stats=f"{len(half)} half-oz jars at {len({h['s'] for h in half})} stores ({len(deli_all)} deli-style, {len(reg)} regular); {len(oth_all):,} other 710 Labs listings, {sum(1 for r in oth_all if r['pc']):,} on sale",
    tables=[dict(title='½ oz (14g) flower jars, cheapest first', rows=reg_sel, total=len(reg), pool=reg),
            dict(title='Deli-style ½ oz jars (listed separately)', rows=deli, total=len(deli_all), pool=deli_all),
            ] + oth_tables))

# ---- 2. Fear of Boof ----
f = J('fearofboof-mi/final.json'); m = f['meta']; checked['Fear of Boof'] = m['checked']
rows = [R(r['n'], r['cat'], size_label(r['sz'], r.get('g'), r['cat']), r['p'], r['w'], r['pc'], r['s'], r['c'], r['u']) for r in f['rows']]
rows = merge_wm(uniq(rows), wm_rows('Fear of Boof', 'Fear of Boof'))
rows = use_dutchie(rows, 'Fear of Boof', 'Fear of Boof')
sel, al = deep_select(rows, CAPS['fob'])
brands.append(dict(id='fear-of-boof', name='Fear of Boof', source='JointCommerce + Weedmaps', headline=headline(al),
    stats=f"{len(al)} listings at {m['stores']} stores in {m['cities']} cities; {sum(1 for r in al if r['pc'])} on sale", tables=[dict(title=None, rows=sel, total=len(al), pool=al)]))

# ---- 3. Super Dope ----
f = J('superdope-mi/final.json'); s = f['summary']; checked['Super Dope'] = s['updated']
rows = [R(r['name'], r['cat'], size_label(r.get('size'), r.get('g'), r['cat']), r['price'], r.get('was'), r.get('pct'), r['store'], r['city'], r['url']) for r in f['rows']]
rows = merge_wm(uniq(rows), wm_rows('Super Dope', 'Super ?Dope'))
rows = use_dutchie(rows, 'Super Dope', 'Super ?Dope')
sel, al = deep_select(rows, CAPS['sd'])
nwm = sum(1 for r in f['rows'] if r['src'] == 'WM')
brands.append(dict(id='super-dope', name='Super Dope', source='JointCommerce + Weedmaps', headline=headline(al),
    stats=f"{len(al)} listings at {s['nstores']} stores in {s['cities']} cities ({s['jc_stores']} via JointCommerce, {s['wm_stores']} via Weedmaps; Weedmaps links open the store page); {sum(1 for r in al if r['pc'])} on sale", tables=[dict(title=None, rows=sel, total=len(al), pool=al)]))

# ---- 4. STIIIZY ----
f = J('stiiizy-mi/final.json'); checked['STIIIZY'] = f['updated']
TY = {'Vapes (pods & AIO)': 'Vape', 'Pre-rolls': 'Pre-roll', 'Flower': 'Flower', 'Concentrates': 'Concentrate', 'Edibles': 'Edible'}
rows = []
for r in J('stiiizy-mi/norm.json'):
    if r['type'] not in TY or '(Med)' in r['store'] or not r.get('price'): continue    # batteries / hardware skipped
    t = TY[r['type']]; g = r.get('g')
    sz = f"{round(g * 1000):g}mg" if t == 'Edible' and g else (f'{g:g}g' if g else '—')
    rows.append(R(re.sub(r'^[\s\-–]+', '', strip_brand(r['name'], 'Stiiizy')), t, sz, r['price'], r.get('was'), r.get('pct'), re.split(r' - Recreational', r['store'])[0], r['city'], r['url']))
rows = merge_wm(uniq(rows), wm_rows('STIIIZY', 'Stiii?zy'))
rows = use_dutchie(rows, 'STIIIZY', 'Stiii?zy')
sel, al = deep_select(rows, CAPS['stiiizy'])
brands.append(dict(id='stiiizy', name='STIIIZY', source='JointCommerce + Weedmaps', headline=headline(al),
    stats=f"{len(al):,} product listings (batteries and hardware left out) at {f['withprod']} stores in {f['cities']} cities; {sum(1 for r in al if r['pc']):,} on sale", tables=[dict(title=None, rows=sel, total=len(al), pool=al)]))

# ---- 5. Bodega Boyz ----
f = J('bodegaboyz-mi/final.json'); checked['Bodega Boyz'] = f['checked']
rows = [R(r['n'], r['cat'], size_label(r['sz']), r['p'], r['w'], r['pc'], r['s'], r['c'], r['u']) for r in f['deals']]
_wmb = wm_rows('Bodega Boyz', '(?:The )?Bodega Boyz')   # v1.14: + Weedmaps (brand-tagged), JointCommerce = fallback
if _wmb: rows = merge_wm(uniq(rows), _wmb)
rows = use_dutchie(rows, 'Bodega Boyz', '(?:The )?Bodega Boyz')
sel, al = deep_select(rows, CAPS['bodega'])
brands.append(dict(id='bodega-boyz', name='Bodega Boyz', source='JointCommerce + Weedmaps' if _wmb else 'JointCommerce', headline=headline(al),
    stats=f"{len(al)} unique listings at {len({r['s'] for r in al})} stores in {len({r['c'] for r in al})} cities; {sum(1 for r in al if r['pc'])} on sale", tables=[dict(title=None, rows=sel, total=len(al), pool=al)]))

# ---- 6-8. Muha Meds, Clout King, Monopoly Melts (JointCommerce rows.json pipelines) ----
WMSTRIP = {'Muha Meds': 'Muha Meds|Muha', 'Backpack Boyz': 'Backpack Boyz|BPB', 'Wyld': 'Wyld', 'Covert': 'Covert Cups|Covert', 'Kiva': 'Kiva Confections|Kiva|Camino', 'Lost Farm': 'Lost Farm', 'Peak Extracts': 'Peak Extracts|Peak', 'Cookies': 'Cookies'}
def jc_brand(folder, bid, name, cap, only=None):
    f = J(f'{folder}/rows.json'); m = f['meta']; checked[name] = m['checked']
    if only:      # shared multi-brand pipeline (brands19-mi): keep this brand's rows only (brand = the JointCommerce brand link on each card)
        f = dict(meta=m, rows=[r for r in f['rows'] if r['brand'] == only]); m = dict(m, stores=len({r['slug'] for r in f['rows']}))
    rows = []
    for r in f['rows']:
        if not r.get('price') or r['price'] <= 0 or r['cat'] in ('Other', 'Accessories', 'Merch', 'Gear'): continue
        nm = re.sub(r'\s+(Vape|Pre-roll|Pre-Roll|Edible|Flower|Concentrate)$', '', r['name']).strip()
        cat = 'Pre-roll' if r['cat'].lower() == 'pre-roll' else r['cat']
        rows.append(R(nm, cat, size_label(r.get('size'), None, cat), r['price'], r.get('was'), r.get('pct'), r['store'], r['city'], r['url']))
    # v1.14: every JointCommerce brand also gets its Weedmaps rows (brand-tagged, weedmaps-mi); same store+type+size+name deduped, JointCommerce = fallback
    _wm = wm_rows(name, WMSTRIP.get(name, re.escape(name)))
    if _wm: rows = merge_wm(uniq(rows), _wm)
    rows = use_dutchie(rows, name, WMSTRIP.get(name, re.escape(name)))
    sel, al = deep_select(rows, cap)
    brands.append(dict(id=bid, name=name, source='JointCommerce + Weedmaps' if _wm else 'JointCommerce', headline=headline(al),
        stats=f"{len(al):,} listings at {len({r['s'] for r in al})} stores; {sum(1 for r in al if r['pc']):,} on sale ({m.get('med_skipped', 0)} medical-only menus skipped)", tables=[dict(title=None, rows=sel, total=len(al), pool=al)]))
jc_brand('muhameds-mi', 'muha-meds', 'Muha Meds', CAPS['muha'])
jc_brand('cloutking-mi', 'clout-king', 'Clout King', CAPS['clout'])
jc_brand('monopolymelts-mi', 'monopoly-melts', 'Monopoly Melts', CAPS['monopoly'])
# Bot-only brands (added Dec 12, 2026): NOT part of the Page block (the Page code is built for the 8 brands above), only exported to bot_data.json.
_n0 = len(brands)
jc_brand('flight-mi', 'flight', 'Flight', CAPS['flight'])
jc_brand('backpackboyz-mi', 'backpack-boyz', 'Backpack Boyz', CAPS['backpackboyz'])
# v1.9 brands (Dec 12, 2026), one shared pipeline: brands19-mi (JointCommerce brand-filtered menus). Kiva = Kiva Confections + Camino; Lost Farm is its own brand.
for _bid, _nm, _only in [('cookies', 'Cookies', 'cookies'), ('peak-extracts', 'Peak Extracts', 'peak-extracts'), ('covert', 'Covert', 'covert'),
                         ('kiva', 'Kiva', 'kiva'), ('wyld', 'Wyld', 'wyld'), ('lost-farm', 'Lost Farm', 'lost-farm')]:
    jc_brand('brands19-mi', _bid, _nm, 300, only=_only)

# v1.10 heady / top-shelf brands (Dec 12, 2026): Weedmaps only (heady-mi/run.py). Branded ones by brand tag, the rest by strict product-name match.
HEADY = [('hytek', 'Hytek'), ('peninsula-gardens', 'Peninsula Gardens'), ('local-grove', 'Local Grove'), ('wojo-co', 'Wojo Co'), ('rkive', 'Rkive'), ('yeti-stash', 'Yeti Stash'),
         ('freshy-fine', 'Freshy Fine'), ('michigrown', 'Michigrown'), ('pro-gro', 'Pro Gro'), ('ice-kream', 'Ice Kream Hash Co.'), ('known', 'Known'),
         ('growing-pains', 'Growing Pains'), ('mitten-canna', 'Mitten Canna Co.'), ('favrd', 'Favrd'), ('peachy-hash', 'Peachy Hash Co.'), ('eastside-alchemy', 'Eastside Alchemy'),
         ('exotic-matter', 'Exotic Matter'), ('organic-mechanic', 'Organic Mechanic'), ('tip-top-crop', 'Tip Top Crop')]
HEADY_IDS = [h[0] for h in HEADY]
try:
    _HD = J('heady-mi/rows.json'); WMR += [dict(brand=r['brand'], n=(re.sub(r'^(?:&\s*)?Co\.?\s*[-|–:]+\s*', '', r['n']).strip(' -|–') or r['n']), t=r['t'], sub=r.get('sub', ''), sz=r['sz'], p=r['p'], w=r['w'], pc=r['pc'], s=r['s'], c=r['c'], slug=r['slug'], u=r['u'], id=r['id'], upd=r.get('upd'), menu_upd=r.get('menu_upd'))
                                          for r in _HD['rows']]; _HDM = _HD['meta']
except Exception as _e:
    print('WARNING: no heady rows:', _e); _HDM = None
if _HDM:
    for _bid, _nm in HEADY:
        _rows = uniq(wm_rows(_nm))
        if not _rows: print('WARNING: heady brand with 0 rows:', _nm)
        checked[_nm] = _HDM['checked']
        if not _rows:
            brands.append(dict(id=_bid, name=_nm, source='Weedmaps', headline='No Michigan listings found right now', stats='0 listings', tables=[dict(title=None, rows=[], total=0, pool=[])])); continue
        sel, al = deep_select(_rows, 300)
        brands.append(dict(id=_bid, name=_nm, source='Weedmaps', headline=headline(al),
            stats=f"{len(al):,} listings at {len({r['s'] for r in al})} stores; {sum(1 for r in al if r['pc']):,} on sale (Weedmaps menus)", tables=[dict(title=None, rows=sel, total=len(al), pool=al)]))
BOT_ONLY = brands[_n0:]; del brands[_n0:]
BOT_CHECKED = {b['name']: checked.pop(b['name']) for b in BOT_ONLY}

# ---- emit ----
if DUT_CHECKED and DUTR:   # Dec 18 2026: a brand that got Dutchie rows is as fresh as the Dutchie fetch
    try:
        _dd = checked_dt(DUT_CHECKED)
        for _k in list(checked) + list(BOT_CHECKED):
            if DSTAT.get(_k, {}).get('dutchie') or (_k == '710 Labs' and DSTAT.get('710 Labs (14g)', {}).get('dutchie')):
                _cur = (checked | BOT_CHECKED)[_k]
                if _dd > checked_dt(_cur):
                    if _k in checked: checked[_k] = DUT_CHECKED
                    else: BOT_CHECKED[_k] = DUT_CHECKED
    except Exception as _e: print('WARNING: Dutchie checked time not used:', _e)
for _k, _v in DSTAT.items(): print('  dutchie', _k, _v)
dts = {k: checked_dt(v) for k, v in checked.items()}
updated = fmt_et(min(dts.values()))
spread = (max(dts.values()) - min(dts.values())).total_seconds() / 60
for k, v in checked.items(): print(f'  {k:13s} pipeline checked {v}')
if spread > 120 or (datetime.datetime.now(ET) - min(dts.values())).total_seconds() > 4 * 3600:
    print('WARNING: pipeline outputs are >2h apart or >4h old; re-run the run_all.sh scripts first.')
e = lambda x: json.dumps(x, ensure_ascii=False)
n = lambda x: (str(int(x)) if float(x) == int(x) else repr(round(float(x), 2)))
# Compact format: STORES = [name, city, key, miles(-1 = unknown), minutes]; TYPES = list; rows reference both by index and carry only
# the part of the link after the store slug ("tail"). Link = BASE[prefix] + slug (+ "/menus/" | "/product/" + tail).
dc = json.load(open(f'{OUT}/store_distances.json')) if os.path.exists(f'{OUT}/store_distances.json') else dict(stores={})
MID = {'j': '/menus/', 'l': '/product/', 'w': ''}
def split_url(u):
    if len(u) > 2 and u[1] == ':' and u[0] in 'jlwd':
        k = u[:2] + u[2:].split('/')[0]; rest = u[len(k):]
        if u[0] == 'd': return k, rest.lstrip('/')      # Dec 18: Dutchie rows: tail '!https://dutchie.com/...' (Pages show a tail starting with ! as the full link)
        if u[0] == 'w': return k, ''
        if rest.startswith(MID[u[0]]) and len(rest) > len(MID[u[0]]): return k, rest[len(MID[u[0]]):]
        return k, '!' + rest.lstrip('/')
    return '', '!' + u
types = []; stores = []; sidx = {}; missing = []
def ti(t):
    if t not in types: types.append(t)
    return types.index(t)
def si(r):
    k, tail = split_url(r['u'])
    key = (r['s'], r['c'], k)
    if key not in sidx:
        sidx[key] = len(stores); stores.append(key)
    return sidx[key], tail
def brand_prefix(b):
    """Longest leading run of words (e.g. "710-labs-") shared by >= 60% of a brand's JointCommerce link tails; those tails are stored without it ("~" + rest)."""
    tails = [split_url(r['u'])[1] for t in b['tables'] for r in t['rows'] if r['u'].startswith('j:')]
    tails = [t for t in tails if t and not t.startswith('!')]
    best = ''
    for k in range(1, 6):
        c = Counter('-'.join(t.split('-')[:k]) + '-' for t in tails if t.count('-') >= k)
        if not c: break
        top, nn = c.most_common(1)[0]
        if nn >= 0.6 * len(tails): best = top
        else: break
    return best
PRE = {}
def row_ts(r, pre=''):
    i, tail = si(r)
    if pre and tail.startswith(pre): tail = '~' + tail[len(pre):]
    return '[' + ','.join([e(r['n']), str(ti(r['t'])), e(r['sz']), n(r['p']), n(r['w']), str(r['pc']), str(i), e(tail)] + ([str(r['q'])] if 'q' in r else [])) + ']'
body = ['const BRANDS: Brand[] = [']
for b in brands:
    pre = brand_prefix(b); PRE[b['id']] = pre
    body.append('{' + f'id:{e(b["id"])},pre:{e(pre)},name:{e(b["name"])},source:{e(b["source"])},headline:{e(b["headline"])},stats:{e(b["stats"])},tables:[')
    for t in b['tables']:
        body.append('{' + f'title:{e(t["title"])},total:{t["total"]},rows:[')
        body += [row_ts(r, pre) + ',' for r in t['rows']]
        body.append(']},')
    body.append(']},')
body.append('];')
st_lines = []
for (name, city, k) in stores:
    v = dc['stores'].get(k) if k else None
    if v and v.get('miles') is not None: st_lines.append(f'[{e(name)},{e(city)},{e(k)},{n(v["miles"])},{int(v["minutes"])}],')
    else: st_lines.append(f'[{e(name)},{e(city)},{e(k)},-1,0],'); missing.append(k)
json.dump({k: dict(name=nm, city=c) for (nm, c, k) in stores if k}, open(f'{OUT}/store_keys.json', 'w'), indent=0)     # read by update_distances.py
QUALITY = dict(grades=TQ.GRADES, short=TQ.GRADE_SHORT, forms=TQ.TYPES, lines=TQ.LINES)
out = ['// DATA-START', f'const UPDATED = {e(updated)};', f'const TYPES: string[] = {e(types)};', f'const QUALITY: {{ grades: string[]; short: string[]; forms: string[]; lines: string[] }} = {e(QUALITY)};', 'const STORES: Store[] = [', *st_lines, '];'] + body + ['// DATA-END', '']
if missing: print(f'NOTE: {len(set(missing))} stores have no cached distance (shown as dash). Run: python3 update_distances.py, then build_combined.py again'); print('  ', sorted(set(missing)))
open(f'{OUT}/data_block.ts', 'w').write('\n'.join(out))
print('link prefixes:', PRE)
print(f'UPDATED {updated}; rows per brand:', {b['name']: sum(len(t['rows']) for t in b['tables']) for b in brands}, 'stores', len(stores), 'bytes', len('\n'.join(out)))
for b in brands:
    print(' -', b['name'], '|', b['headline'])
    for t in b['tables']: print('      ', t['title'], len(t['rows']), '/', t['total'])

# ---- additive: JSON export for the Telegram bot (/workspace/telegram-deals-bot reads bot_data.json; does not affect the page block) ----
try:
    _BASE = {'j': 'https://www.jointcommerce.com/dispensaries/', 'l': 'https://live.710labs.com/shop/', 'w': 'https://weedmaps.com/dispensaries/'}
    def _full(u):
        k, tail = split_url(u)
        if not k or k[0] not in _BASE: return tail[1:] if tail.startswith('!') else ''
        slug = k[2:]
        if tail == '': return _BASE[k[0]] + slug
        if tail.startswith('!'): return _BASE[k[0]] + slug + '/' + tail[1:]
        return _BASE[k[0]] + slug + MID[k[0]] + tail
    # bot rows: every listing of every table (the page block above stays capped; the bot is not)
    _bstores = []; _bsidx = {}
    def _bsi(r):
        k, tail = split_url(r['u']); key = (r['s'], r['c'], k)
        if key not in _bsidx:
            d_ = dc['stores'].get(k) or {}
            _bsidx[key] = len(_bstores); _bstores.append(dict(name=r['s'], city=r['c'], key=k, miles=d_.get('miles'), minutes=d_.get('minutes')))
        return _bsidx[key]
    def _brow(r, t=None):
        x = dict(n=r['n'], t=t or r['t'], sz=r['sz'], p=r['p'], w=r['w'], pc=r['pc'], s=_bsi(r), u=r['wu'] if r.get('src') == 'wm' and r.get('wu') else _full(r['u']))
        if 'q' in r: x['q'] = r['q']
        if r.get('src') == 'wm': x['src'] = 'wm'
        elif r.get('wm_price'): x['src'] = 'jc+wm'
        if (r.get('u') or '').startswith('d:'): x['src'] = 'dutchie'
        x['_g'] = sgroup(r)
        return x
    _bd = dict(quality=QUALITY, updated=updated, generated=datetime.datetime.now(ET).isoformat(), types=types, stores=_bstores,
        brands=[dict(id=b['id'], name=b['name'], source=b['source'], headline=b['headline'], stats=b['stats'], checked=(checked | BOT_CHECKED).get(b['name']),
            tables=[dict(title=t['title'], total=len(t.get('pool', t['rows'])), rows=[_brow(r) for r in t.get('pool', t['rows'])]) for t in b['tables']]) for b in brands + BOT_ONLY])
    # bot only: 710 disposables that the menus filed under Concentrates are also shown under Vapes -> Disposables (they stay in Concentrates as well).
    try:
        _b7 = [x for x in _bd['brands'] if x['id'] == '710-labs'][0]
        _vt = [t for t in _b7['tables'] if t['title'].lower().startswith('vapes')]
        if _vt:
            _all = [_brow(r) for r in oth_all if r['t'] == 'Vape']
            _mis = [_brow(r, 'Vape') | {'mis': 1} for r in oth_all if r['t'] == 'Concentrate' and r['sz'] == '1g'
                    and re.search(r'\bdisposables?\b', r['n'], re.I)]
            _vt[0]['rows'] = _all + _mis; _vt[0]['total'] = len(_all) + len(_mis)
            print(f"bot_data: 710 vapes {len(_all)} + {len(_mis)} disposables filed under concentrates")
    except Exception as _ex2:
        print('WARNING: bot-only 710 vape export failed:', _ex2)
    # bot only: stock status from the raw source files (stock.py). 'st' = 1 in stock / 0 out of stock; absent = unknown. No source gives counts.
    try:
        import stock as _stock
        _ix = _stock.index(); _cnt = Counter()
        for _b in _bd['brands']:
            for _t in _b['tables']:
                for _r in _t['rows']:
                    _v = _ix.get(_r['u'])
                    if _v is not None: _r['st'] = _v
                    _cnt['in stock' if _v == 1 else 'out of stock' if _v == 0 else 'unknown'] += 1
        print('bot_data stock status:', dict(_cnt))
    except Exception as _ex3:
        print('WARNING: stock status export failed:', _ex3)
    # bot-only stores (full 710 vape list) must get distances too: add them to store_keys.json for update_distances.py
    try:
        _sk = json.load(open(f'{OUT}/store_keys.json'))
        _add = {x['key']: dict(name=x['name'], city=x['city']) for x in _bd['stores'] if x.get('key') and x['key'] not in _sk}
        if _add:
            _sk.update(_add); json.dump(_sk, open(f'{OUT}/store_keys.json', 'w'), indent=0); print(f'store_keys.json: +{len(_add)} bot-only stores')
    except Exception as _ex4:
        print('WARNING: store_keys update failed:', _ex4)
    # bot only: hide JointCommerce rows that are gone: JC itself says out of stock AND the same store's fresh Weedmaps menu lists that brand but not this item
    try:
        _wmcov = {(_STORE_GROUP.get('w:' + r['slug'], 'w:' + r['slug']), r['brand']) for r in WMR if wm_fresh(r)}
        _gone = 0
        for _b in _bd['brands']:
            for _t in _b['tables']:
                keep = []
                for _r in _t['rows']:
                    if _r.get('st') == 0 and not _r.get('src') and (_r['_g'], _b['name']) in _wmcov: _gone += 1; continue
                    keep.append(_r)
                _t['rows'] = keep; _t['total'] = len(keep)
        print('bot_data: hidden as gone (JC out of stock + not on the fresh Weedmaps menu):', _gone)
    except Exception as _ex5:
        print('WARNING: gone filter failed:', _ex5)
    # bot only: real per-variant counts where a store's own site publishes them (weedmaps-mi/qty.json; Joyology Dutchie relay). Never estimated.
    try:
        _qd = J('weedmaps-mi/qty.json')['rows']
        _a2g = {}
        for _k, _v in _ADDR.items():
            if _v.get('addr_id'): _a2g.setdefault(_v['addr_id'], _STORE_GROUP.get(_k, _k))
        def _optsz(o):
            m_ = re.match(r'^\s*(\d*\.?\d+)\s*(g|mg)?\s*$', o or '', re.I)
            if not m_: return o or ''
            v_ = float(m_.group(1)); return f'{v_ / 1000:g}g' if (m_.group(2) or 'g').lower() == 'mg' and v_ >= 50 else f'{v_:g}g'
        QNOISE = set('pre roll rolls preroll prerolls joint joints gummies gummy pouch pouches badder sauce thumbprint live x pk pack infused'.split())
        def _qt(n): return frozenset(t for t in nkey(n).split() if t not in QNOISE)
        _qi = {}
        for q in _qd:
            g_ = _a2g.get(SI.addr_id(q['street'], q['zip'], q['city']))
            if g_ is None: continue
            sz_ = _optsz(q['option'])
            if (q.get('category') or '').upper() == 'EDIBLES' and sz_.endswith('g') and float(sz_[:-1]) < 1: sz_ = f'{float(sz_[:-1]) * 1000:g}mg'
            _qi.setdefault((g_, q['brand'], sz_), []).append(dict(q, tok=_qt(q['name'])))
        _qn = Counter()
        def _qmatch(r, cands):
            """real count for a bot row: same store + brand + size, same name tokens (Persy / Close Friends must agree), and the
            store's own price within 5% of the row price when the names are not identical. No match -> no count."""
            rt = _qt(r['n']); best = None
            for c in cands:
                pr = [x for x in (c.get('special'), c.get('price')) if x]
                pok = any(abs(x - r['p']) <= max(1.0, 0.05 * r['p']) for x in pr)
                if ('persy' in rt) != ('persy' in c['tok']) or (('close' in rt) != ('close' in c['tok'])): continue
                if rt == c['tok']: sc = 2 + pok
                else:
                    j = len(rt & c['tok']) / max(1, len(rt | c['tok']))
                    if j < 0.6 or not pok: continue
                    sc = j + 0.5
                if best is None or sc > best[0]: best = (sc, c['quantity'])
            return None if best is None else best[1]
        for _b in _bd['brands']:
            for _t in _b['tables']:
                for _r in _t['rows']:
                    cands = _qi.get((_r['_g'], _b['name'], _r['sz']))
                    v_ = _qmatch(_r, cands) if cands else None
                    if v_ is not None: _r['sq'] = v_; _qn[_bstores[_r['s']]['name']] += 1
        print('bot_data: rows with real quantities:', dict(_qn), 'from', len(_qd), 'published variants')
    except Exception as _ex6:
        print('WARNING: qty export failed:', _ex6)
    # bot only: one store per physical store (same address or license): current Weedmaps name shown, other names kept as searchable aliases
    try:
        _grp = {}
        for i_, st_ in enumerate(_bstores):
            g_ = _STORE_GROUP.get(st_['key'], st_['key'] or (st_['name'], st_['city']))
            _grp.setdefault(g_, []).append(i_)
        _new = []; _map = {}
        for g_, ids_ in _grp.items():
            mem = [_bstores[i_] for i_ in ids_]
            prim = next((m_ for m_ in mem if (m_['key'] or '').startswith('w:')), mem[0])
            names = []
            for m_ in [prim] + mem:
                if m_['name'].lower() not in [x.lower() for x in names]: names.append(m_['name'])
            _dk = [m_ for m_ in mem if m_.get('miles') is not None and m_.get('minutes') is not None]
            dist = min(_dk, key=lambda m_: (m_['minutes'], m_['miles'])) if _dk else prim     # several routed keys: shortest OSRM route (a bad road snap only lengthens)
            e_ = dict(name=prim['name'], city=prim['city'], key=prim['key'], miles=dist.get('miles'), minutes=dist.get('minutes'))
            if len(names) > 1: e_['aliases'] = names[1:]
            if len(mem) > 1: e_['keys'] = sorted({m_['key'] for m_ in mem if m_['key']})
            for i_ in ids_: _map[i_] = len(_new)
            _new.append(e_)
        for _b in _bd['brands']:
            for _t in _b['tables']:
                for _r in _t['rows']: _r['s'] = _map[_r['s']]; _r.pop('_g', None)
        print(f'bot_data: stores {len(_bstores)} -> {len(_new)} after address/license merge')
        _bd['stores'] = _new
    except Exception as _ex7:
        print('WARNING: store merge failed:', _ex7)
        for _b in _bd['brands']:
            for _t in _b['tables']:
                for _r in _t['rows']: _r.pop('_g', None)
    _bd['sources'] = dict(weedmaps=WMD.get('meta', {}), merge=dict(MERGE))
    try:    # v1.7: drop same-store/same-product/same-size duplicates inside each table (best row wins); see dedupe.py
        import dedupe as _dd
        print('bot_data: duplicate listings dropped:', _dd.dedupe_tables(_bd))
    except Exception as _ex:
        print('WARNING: dedupe skipped:', _ex)
    json.dump(_bd, open(f'{OUT}/bot_data.json.tmp', 'w'), ensure_ascii=False, separators=(',', ':')); os.replace(f'{OUT}/bot_data.json.tmp', f'{OUT}/bot_data.json')
    print('bot_data.json written')
except Exception as _ex:
    print('WARNING: bot_data.json export failed:', _ex)
