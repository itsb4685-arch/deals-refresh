#!/usr/bin/env python3
"""Ohio Deals: Dutchie step. Finds Ohio rec dispensaries on Dutchie (filteredDispensaries geo search) and pulls each store's FULL adult-use (rec pricing)
menu via the same persisted GraphQL query dutchie.com/embedded-menu uses. Needs curl_cffi (venv .venv-cffi) because plain curl gets a Cloudflare check.
Cache: raw/dutchie/<cName>.json reused if < MAX_AGE h. Output: raw/dutchie_listings.json, raw/dutchie_rows.json (same row format as wm_rows)."""
import json, os, sys, time, re, urllib.parse, argparse, concurrent.futures as cf, threading
from curl_cffi import requests as cr
HERE = os.path.dirname(os.path.abspath(__file__)); RAW = f'{HERE}/raw/dutchie'; os.makedirs(RAW, exist_ok=True)
HASH = 'ee29c060826dc41c527e470e9ae502c9b2c169720faa0a9f5d25e1b9a530a4a0'
GRID = [(la / 10, lo / 10) for la in range(386, 420, 4) for lo in range(-848, -804, 5)]   # v1.2: ~0.4 x 0.5 deg grid over Ohio, 30 mi each
CENTERS = [(39.96, -83.0), (41.50, -81.69), (39.10, -84.51), (41.65, -83.54), (39.76, -84.19), (41.08, -81.52), (41.10, -80.65), (39.33, -82.10), (40.74, -84.1), (39.94, -82.0), (40.76, -82.5), (38.73, -82.99), (40.4, -80.8), (41.3, -82.6)]
TYPE = {'Flower': 'Flower', 'Pre-Rolls': 'Pre-roll', 'Concentrate': 'Concentrate', 'Vaporizers': 'Vape', 'Edible': 'Edible'}
lk = threading.Lock(); last = [0.0]; S = cr.Session(impersonate='chrome')
def call(params, tries=5):
    for a in range(tries):
        with lk:
            w = 0.35 - (time.time() - last[0])
            if w > 0: time.sleep(w)
            last[0] = time.time()
        try:
            r = S.get('https://dutchie.com/graphql?' + urllib.parse.urlencode(params), timeout=40, headers={'content-type': 'application/json', 'apollographql-client-name': 'Marketplace (production)'})
            if r.status_code == 200:
                d = r.json()
                if d.get('data'): return d['data']
        except Exception: pass
        time.sleep(2 * (a + 1))
    return None
DQ = 'query D($f: dispensariesFilterInput!){filteredDispensaries(filter:$f){id name cName location{ln1 city state zipcode geometry{coordinates}} recDispensary medicalDispensary status}}'
def discover():
    out = {}
    for la, lo in CENTERS + GRID:
        r = None
        for a in range(4):
            try:
                r = S.post('https://dutchie.com/graphql', json={'query': DQ, 'variables': {'f': {'nearLat': la, 'nearLng': lo, 'distance': 30, 'type': 'Dispensary', 'activeOnly': True}}}, timeout=40)
                if r.status_code == 200: break
            except Exception: pass
            time.sleep(3)
        try: d = r.json()['data']['filteredDispensaries']
        except Exception: continue
        for x in d:
            if (x.get('location') or {}).get('state') in ('OH', 'Ohio'): out[x['id']] = x
        time.sleep(0.5)
    # v1.2: stores found on chain websites (Dutchie embed ids, e.g. Ayr) that the marketplace geo search does not list
    cf_ = f'{HERE}/raw/dutchie_chain_stores.json'
    if os.path.exists(cf_):
        for x in json.load(open(cf_)): out.setdefault(x['id'], x)
    return list(out.values())
def menu(did):
    out, page = [], 0
    while True:
        v = {'includeEnterpriseSpecials': False, 'productsFilter': {'dispensaryId': did, 'pricingType': 'rec', 'strainTypes': [], 'subcategories': [], 'Status': 'Active', 'types': [], 'useCache': False,
             'isDefaultSort': True, 'sortBy': 'popularSortIdx', 'sortDirection': 1, 'bypassOnlineThresholds': False, 'isKioskMenu': False, 'removeProductsBelowOptionThresholds': True}, 'page': page, 'perPage': 100}
        d = call({'operationName': 'FilteredProducts', 'variables': json.dumps(v), 'extensions': json.dumps({'persistedQuery': {'version': 1, 'sha256Hash': HASH}})})
        if d is None: return None
        fp = d['filteredProducts']; ps = fp.get('products') or []
        out += [{k: p.get(k) for k in ('id', 'Name', 'brandName', 'type', 'subcategory', 'Options', 'recPrices', 'recSpecialPrices', 'Prices', 'special', 'cName')} | {'brand': (p.get('brand') or {}).get('name')} for p in ps]
        tp = (fp.get('queryInfo') or {}).get('totalPages') or 1
        page += 1
        if not ps or page >= tp or page > 60: break
    return out
def sz(o):
    o = (o or '').strip()
    m = re.match(r'^([\d.]+)\s*(g|oz|mg)$', o, re.I)
    if m and m.group(2).lower() == 'oz': return f'{float(m.group(1)) * 28:g}g'
    return o.replace(' ', '')
def rows_for(st, m):
    out = []
    for p in m:
        t = TYPE.get(p.get('type') or '')
        if not t: continue
        opts = p.get('Options') or [None]; rec = p.get('recPrices') or p.get('Prices') or []; spc = p.get('recSpecialPrices') or []
        for i, o in enumerate(opts):
            if i >= len(rec) or not rec[i]: continue
            base = float(rec[i]); sp = float(spc[i]) if i < len(spc) and spc[i] else None
            price = sp if sp and sp < base else base
            pc = round(100 * (1 - price / base)) if price < base else 0
            out.append(dict(n=p['Name'], t=t, sub=p.get('subcategory') or '', sz=sz(o), p=round(price, 2), w=base if pc else 0, pc=pc, s=st['name'], c=st['location']['city'],
                            u=f"https://dutchie.com/dispensary/{st['cName']}/product/{p.get('cName') or ''}", brand=p.get('brand') or p.get('brandName'), bslug=None, key='d:' + st['cName'], id=p.get('id')))
    return out
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--max-age-h', type=float, default=6); ap.add_argument('--workers', type=int, default=3); a = ap.parse_args()
    t0 = time.time(); lf = f'{HERE}/raw/dutchie_listings.json'
    L = discover()
    if len(L) < 30: print('dutchie discovery short (%d), keeping previous list' % len(L)); L = json.load(open(lf)) if os.path.exists(lf) else L
    L = [x for x in L if x.get('recDispensary')]
    json.dump(L, open(lf, 'w')); print(len(L), 'Ohio rec Dutchie stores', flush=True)
    def job(st):
        fn = f"{RAW}/{st['cName']}.json"
        if os.path.exists(fn) and time.time() - os.path.getmtime(fn) < a.max_age_h * 3600: return st, json.load(open(fn)), 'cached'
        m = menu(st['id'])
        if m is None: return st, (json.load(open(fn)) if os.path.exists(fn) else []), 'fail(kept old)'
        json.dump(m, open(fn + '.tmp', 'w')); os.replace(fn + '.tmp', fn); return st, m, 'ok'
    rows = []; status = {}
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for i, (st, m, s) in enumerate(ex.map(job, L)):
            r = rows_for(st, m); rows += r; status[st['cName']] = dict(status=s, products=len(m), rows=len(r))
            print(i + 1, st['cName'], s, len(m), len(r), round(time.time() - t0), flush=True)
    json.dump(dict(generated=time.strftime('%Y-%m-%dT%H:%M:%S%z'), rows=rows, status=status), open(f'{HERE}/raw/dutchie_rows.json.tmp', 'w')); os.replace(f'{HERE}/raw/dutchie_rows.json.tmp', f'{HERE}/raw/dutchie_rows.json')
    print('rows', len(rows), 'in', round(time.time() - t0), 's')
if __name__ == '__main__': main()
