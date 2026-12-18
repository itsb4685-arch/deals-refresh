#!/usr/bin/env python3
"""Heady / top-shelf brands for the MI deals bot + app (v1.10). Weedmaps only (public discovery API, same calls as weedmaps-mi/wm_pipeline.py).
Stores: weedmaps-mi/listings.json (MI rec/hybrid storefronts <= 120 driving min from Monroe).
A) Branded (11): one brand-filtered menu call per store (filter[brand_slugs][]), like wm_pipeline.
B) Unbranded (8 + Pure Options): these brands are mostly NOT tagged on menus, so product names are matched. Matching is strict:
   the item must have NO brand tag and its name must contain the brand's full name as whole words (never a strain/word alone:
   not "peachy", not "tip top", not "mitten"). Finding them needs every full menu: scanned store by store with a time budget per run
   (oldest cached store first); stores not rescanned this run keep their cached matches (<= 36 h old) so a run never loses data.
Output: rows.json {meta, rows}. Never touches the other pipelines."""
import json, os, re, sys, time, glob, datetime, zoneinfo, concurrent.futures as cf
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, '/workspace/weedmaps-mi')
import wm_pipeline as W
ET = zoneinfo.ZoneInfo('America/New_York')
BUDGET = float(os.environ.get('HEADY_BUDGET_S', 840))      # seconds for the full-menu scan part
BRANDED = {'hytek-cultivation': ('hytek', 'Hytek'), 'peninsula-agriculture-llc': ('peninsula-gardens', 'Peninsula Gardens'), 'localgrove': ('local-grove', 'Local Grove'),
           'wojo-co': ('wojo-co', 'Wojo Co'), 'rkive-reserve': ('rkive', 'Rkive'), 'yeti-stash': ('yeti-stash', 'Yeti Stash'), 'freshy-fine': ('freshy-fine', 'Freshy Fine'),
           'michigrown': ('michigrown', 'Michigrown'), 'pro-gro': ('pro-gro', 'Pro Gro'), 'ice-kream-hash-co': ('ice-kream', 'Ice Kream Hash Co.'), 'known': ('known', 'Known')}
NAMEMATCH = [   # (id, display name, regex on the item name; item must have no brand tag)
    ('growing-pains', 'Growing Pains', r'\bgrowing pains\b'), ('mitten-canna', 'Mitten Canna Co.', r'\bmitten canna\b'), ('favrd', 'Favrd', r'\bfavrd\b'),
    ('peachy-hash', 'Peachy Hash Co.', r'\bpeachy hash\b'), ('eastside-alchemy', 'Eastside Alchemy', r'\beastside alchemy\b'), ('exotic-matter', 'Exotic Matter', r'\bexotic matter\b'),
    ('organic-mechanic', 'Organic Mechanic', r'\borganic mechanic\b'), ('tip-top-crop', 'Tip Top Crop', r'\btip top crop\b'),
    ('pro-gro', 'Pro Gro', r'\bpure options\b|\bpro gro\b')]
NM = [(i, n, re.compile(p, re.I)) for i, n, p in NAMEMATCH]
PREFIX = {i: re.compile(r'^\W*(?:' + p + r')\W*', re.I) for i, n, p in NAMEMATCH}
PREFIX.update({v[0]: re.compile(r'^\W*' + re.escape(v[1].rstrip('.')).replace(r'\ ', r'\s+') + r'\W*', re.I) for v in BRANDED.values()})

def clean(n): return re.sub(r'^(?:&\s*)?Co\.?\s*[-|–:]+\s*', '', n).strip(' -|–')      # "Peachy Hash & Co - X" leaves "& Co - X" after the brand is cut

def row(l, i, bid, bname, upd):
    p = i.get('price') or {}
    if not p.get('price'): return None
    ec = i.get('edge_category') or {}
    root = (ec.get('ancestors') or [{}])[0].get('name') or ec.get('name') or ''
    t = W.TYPE.get(root)
    if not t: return None
    w = p.get('original_price') if p.get('on_sale') else 0
    pc = round(100 * (1 - p['price'] / w)) if w and w > p['price'] else 0
    n = i['name']; n2 = clean(PREFIX[bid].sub('', n).strip(' -|–')) or n
    sz = W.size(p, n)
    return dict(bid=bid, brand=bname, n=n2, t=t, sub=ec.get('name') or '', sz=sz, p=float(p['price']), w=float(w or 0), pc=pc, s=l['name'], c=l['city'], slug=l['slug'],
                u=f"https://weedmaps.com/dispensaries/{l['slug']}/menu/{i['slug']}", id=i['id'], upd=i.get('updated_at'), menu_upd=upd)

def branded_menu(l):
    q = ''.join(f'&filter%5Bbrand_slugs%5D%5B%5D={b}' for b in BRANDED)
    out, p, upd = [], 1, None
    while True:
        d = W.get(f"{W.API}/listings/dispensaries/{l['slug']}/menu_items?page_size=50&page={p}{q}")
        if d is None: return None
        upd = d['meta'].get('updated_at'); x = d['data']['menu_items']; out += x
        if len(x) < 50 or p * 50 >= d['meta']['total_menu_items']: break
        p += 1
    rows = []
    for i in out:
        be = i.get('brand_endorsement') or {}; b = BRANDED.get(be.get('brand_slug'))
        if b:
            r = row(l, i, b[0], b[1], upd)
            if r: rows.append(r)
    return rows

def full_scan(l):
    """every item of a store; keeps the name-matched, untagged ones"""
    rows, p, upd = [], 1, None
    while True:
        d = W.get(f"{W.API}/listings/dispensaries/{l['slug']}/menu_items?page_size=50&page={p}")
        if d is None: return None
        upd = d['meta'].get('updated_at'); x = d['data']['menu_items']
        for i in x:
            if (i.get('brand_endorsement') or {}).get('brand_slug'): continue
            for bid, bname, rx in NM:
                if rx.search(i['name']):
                    r = row(l, i, bid, bname, upd)
                    if r: rows.append(r)
                    break
        if len(x) < 50 or p * 50 >= d['meta']['total_menu_items']: break
        p += 1
    return rows

def main():
    t0 = time.time(); L = json.load(open('/workspace/weedmaps-mi/listings.json'))
    L = [l for l in L if l.get('menu_items_count')]
    rows, failed = [], []
    def job(l): return l, branded_menu(l)
    with cf.ThreadPoolExecutor(3) as ex:
        for l, r in ex.map(job, L):
            if r is None: failed.append(l['slug']); continue
            rows += r
    print(f'branded: {len(rows)} rows from {len(L) - len(failed)}/{len(L)} stores in {time.time() - t0:.0f}s', flush=True)
    if len(failed) > 0.3 * len(L): raise SystemExit('too many store failures; previous rows.json kept')
    # unbranded: cached store scans, oldest first, within the time budget
    cdir = HERE + '/full'; now = time.time(); cache = {}
    for l in L:
        f = f"{cdir}/{l['slug']}.json"
        cache[l['slug']] = json.load(open(f)) if os.path.exists(f) else dict(ts=0, rows=[])
    order = sorted(L, key=lambda l: cache[l['slug']]['ts']); scanned = 0; t1 = time.time()
    def scan(l):
        if time.time() - t1 > BUDGET: return l, 'skip'
        return l, full_scan(l)
    with cf.ThreadPoolExecutor(3) as ex:
        for l, r in ex.map(scan, order):
            if r == 'skip' or r is None: continue
            cache[l['slug']] = dict(ts=time.time(), rows=r); json.dump(cache[l['slug']], open(f"{cdir}/{l['slug']}.json", 'w')); scanned += 1
    stale = 0; um = []
    for l in L:
        c = cache[l['slug']]
        if now - c['ts'] > 36 * 3600 and c['ts'] and time.time() - c['ts'] > 36 * 3600: stale += 1; continue
        um += c['rows']
    print(f'unbranded: {len(um)} rows; scanned {scanned}/{len(L)} stores this run ({time.time() - t1:.0f}s), {stale} stores too old to use', flush=True)
    rows += um
    best = {}
    for r in rows:
        k = (r['bid'], r['slug'], r['n'].lower(), r['sz'], r['p'])
        if k not in best or (r['upd'] or '') > (best[k]['upd'] or ''): best[k] = r
    rows = list(best.values())
    meta = dict(checked=datetime.datetime.now(ET).strftime('%b %-d, %Y, %-I:%M %p ET'), rows=len(rows), stores=len({r['slug'] for r in rows}), scanned=scanned, stores_listed=len(L))
    json.dump(dict(meta=meta, rows=rows), open(HERE + '/rows.json.tmp', 'w'), ensure_ascii=False); os.replace(HERE + '/rows.json.tmp', HERE + '/rows.json')
    print(json.dumps(meta))

if __name__ == '__main__': main()
