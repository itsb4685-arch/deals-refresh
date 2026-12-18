#!/usr/bin/env python3
"""Ohio Deals: Weedmaps step. Finds Ohio adult-use (recreational/hybrid) storefronts and fetches their FULL menus
(public JSON endpoints weedmaps.com itself uses), polite rate. Menu files are cached in raw/wm/<slug>.json and reused if < MAX_AGE h old.
Output: raw/wm_listings.json, raw/wm_rows.json  rows {n,t,sub,sz,p,w,pc,s,c,u,brand,bslug,key,id,upd}
Usage: python3 fetch_wm.py [--max-age-h 6] [--workers 4] [--skip-discovery]"""
import json, os, re, subprocess, sys, time, threading, argparse, concurrent.futures as cf
API = 'https://api-g.weedmaps.com/discovery/v1'
HERE = os.path.dirname(os.path.abspath(__file__)); RAW = f'{HERE}/raw/wm'; os.makedirs(RAW, exist_ok=True)
TYPE = {'Flower': 'Flower', 'Pre-rolls': 'Pre-roll', 'Infused Pre-rolls': 'Pre-roll', 'Vape Pens': 'Vape', 'Concentrates': 'Concentrate', 'Edibles': 'Edible', 'Drinks': 'Edible'}
CENTERS = {'Columbus': (39.96, -83.0), 'Cleveland': (41.50, -81.69), 'Cincinnati': (39.10, -84.51), 'Toledo': (41.65, -83.54), 'Dayton': (39.76, -84.19), 'Akron': (41.08, -81.52),
           'Youngstown': (41.10, -80.65), 'Athens': (39.33, -82.10), 'Lima': (40.74, -84.1), 'Zanesville': (39.94, -82.0), 'Mansfield': (40.76, -82.5), 'Portsmouth': (38.73, -82.99)}
lk = threading.Lock(); last = [0.0]; codes = {}
def get(u, tries=8):
    for a in range(tries):
        with lk:
            w = 0.3 - (time.time() - last[0])
            if w > 0: time.sleep(w)
            last[0] = time.time()
        r = subprocess.run(['curl', '-sg', '-m', '40', '-A', 'curl/8', '-w', '\n%{http_code}', u], capture_output=True, text=True)
        b, _, c = r.stdout.rpartition('\n'); codes[c] = codes.get(c, 0) + 1
        if c == '200':
            try: return json.loads(b)
            except ValueError: pass
        time.sleep(min(10, 1.5 * (a + 1)) if c not in ('403', '429') else 10 * (a + 1))
    return None
def discover():
    allL = {}
    for n, (la, lo) in CENTERS.items():
        for p in range(1, 8):
            d = get(f'{API}/listings?latlng={la},{lo}&filter%5Bplural_types%5D%5B%5D=dispensaries&filter%5Bbounding_radius%5D=60mi&filter%5Bbounding_latlng%5D={la},{lo}&sort_by=distance&page_size=100&page={p}')
            x = (d or {}).get('data', {}).get('listings') or []
            for l in x:
                if l.get('state') == 'Ohio': allL[l['slug']] = l
            if len(x) < 100: break
    return list(allL.values())
def size(p):
    if not p: return ''
    mg = p.get('compliance_net_mg')
    if mg and p.get('unit') in ('ounce', 'gram'): return f'{mg / 1000:g}g'
    return p.get('label') or ''
def menu(slug):
    out, p = [], 1
    while True:
        d = get(f'{API}/listings/dispensaries/{slug}/menu_items?page_size=50&page={p}')
        if d is None: return None
        x = d['data']['menu_items']; out += x
        if len(x) < 50 or p * 50 >= d['meta']['total_menu_items'] or p > 200: break
        p += 1
    return out
def row(i, l):
    p = i.get('price') or {}; ec = i.get('edge_category') or {}
    root = (ec.get('ancestors') or [{}])[0].get('name') or ec.get('name') or ''
    w = p.get('original_price') if p.get('on_sale') else None
    pc = round(100 * (1 - p['price'] / w)) if w and p.get('price') and w > p['price'] else 0
    be = i.get('brand_endorsement') or {}
    return dict(n=i['name'], t=TYPE.get(root, 'Other'), sub=ec.get('name', ''), sz=size(p), p=p.get('price'), w=w if pc else 0, pc=pc, s=l['name'], c=l['city'],
                u=f"https://weedmaps.com/dispensaries/{l['slug']}/menu/{i.get('slug', '')}", brand=be.get('brand_name'), bslug=be.get('brand_slug'), key='w:' + l['slug'],
                id=i.get('id'), upd=i.get('updated_at'), lt=i.get('license_type'))
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--max-age-h', type=float, default=6); ap.add_argument('--workers', type=int, default=4); ap.add_argument('--skip-discovery', action='store_true'); a = ap.parse_args()
    t0 = time.time(); lf = f'{HERE}/raw/wm_listings.json'
    L = None
    if not a.skip_discovery:
        L = discover()
        if len(L) < 60: print('discovery looks short (%d), keeping previous list' % len(L)); L = None
    if L is None: L = json.load(open(lf)) if os.path.exists(lf) else json.load(open('/workspace/ohio-research/oh_listings_raw.json'))
    L = [l for l in L if l.get('license_type') in ('recreational', 'hybrid') and 'storefront' in (l.get('retailer_services') or [])]
    json.dump(L, open(lf, 'w'))
    print(len(L), 'adult-use storefronts', flush=True)
    def job(l):
        fn = f"{RAW}/{l['slug']}.json"
        if os.path.exists(fn) and time.time() - os.path.getmtime(fn) < a.max_age_h * 3600: return l, json.load(open(fn)), 'cached'
        if not l.get('menu_items_count'): return l, [], 'empty'
        m = menu(l['slug'])
        if m is None: return l, (json.load(open(fn)) if os.path.exists(fn) else []), 'fail(kept old)'
        json.dump(m, open(fn + '.tmp', 'w')); os.replace(fn + '.tmp', fn); return l, m, 'ok'
    rows = []; done = 0
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for l, m, st in ex.map(job, L):
            done += 1; seen = set(); k = 0
            for i in m:
                if i.get('id') in seen: continue
                seen.add(i.get('id')); r = row(i, l)
                if r['lt'] == 'medical' or not r['p'] or r['t'] == 'Other': continue
                rows.append(r); k += 1
            print(done, l['slug'], st, len(m), k, round(time.time() - t0), flush=True)
    json.dump(dict(generated=time.strftime('%Y-%m-%dT%H:%M:%S%z'), rows=rows), open(f'{HERE}/raw/wm_rows.json', 'w'))
    print('rows', len(rows), 'in', round(time.time() - t0), 's', codes)
if __name__ == '__main__': main()
