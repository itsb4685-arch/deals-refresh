#!/usr/bin/env python3
"""Dutchie step for the Michigan brands (Dec 18, 2026). Weedmaps has been refusing this box (HTTP 406) and JointCommerce menus need a
headless browser, so Dutchie (the stores' own embedded menus, rec pricing) is the main replacement source.
1) store list: Dutchie marketplace geo search over Michigan (listings.json; previous list kept if discovery comes back short)
2) each rec store's full menu -> menus/<cName>.json (per-store cache, reused if younger than DUTCHIE_MI_MAX_AGE_H, default 3 h;
   a failed store keeps its previous file if that file is under 36 h old)
3) build_rows.py -> rows.json (weedmaps-mi row format) for combined-mi/build_combined.py
Hard time budget DUTCHIE_MI_BUDGET_S (default 1200 s): stores not reached in time keep their previous menu. Needs curl_cffi."""
import json, os, sys, time, urllib.parse, threading, concurrent.futures as cf
from curl_cffi import requests as cr
HERE = os.path.dirname(os.path.abspath(__file__)); MEN = f'{HERE}/menus'; os.makedirs(MEN, exist_ok=True)
T0 = time.time(); BUDGET = int(os.environ.get('DUTCHIE_MI_BUDGET_S', '1200')); MAX_AGE = float(os.environ.get('DUTCHIE_MI_MAX_AGE_H', '3')) * 3600
HASH = 'ee29c060826dc41c527e470e9ae502c9b2c169720faa0a9f5d25e1b9a530a4a0'
S = cr.Session(impersonate='chrome'); lk = threading.Lock(); last = [0.0]
def left(): return BUDGET - (time.time() - T0)
def call(params, tries=4):
    for a in range(tries):
        if left() < 20: return None
        with lk:
            w = 0.25 - (time.time() - last[0])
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
    for la10 in range(417, 477, 3):
        for lo10 in range(-905, -823, 3):
            if left() < BUDGET * 0.75: return out
            try:
                r = S.post('https://dutchie.com/graphql', json={'query': DQ, 'variables': {'f': {'nearLat': la10 / 10, 'nearLng': lo10 / 10, 'distance': 25, 'type': 'Dispensary', 'activeOnly': True}}}, timeout=40)
                for x in r.json()['data']['filteredDispensaries']:
                    if (x.get('location') or {}).get('state') in ('MI', 'Michigan'): out[x['cName']] = x
            except Exception: pass
    return out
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
lf = f'{HERE}/listings.json'
prev = json.load(open(lf)) if os.path.exists(lf) else {}
L = discover() if os.environ.get('DUTCHIE_MI_REDISCOVER', '1') == '1' else {}
if len(L) < 0.8 * max(1, len(prev)): print(f'dutchie-mi: discovery short ({len(L)} vs {len(prev)}), keeping previous store list'); L = prev or L
else:
    json.dump(L, open(lf + '.tmp', 'w')); os.replace(lf + '.tmp', lf)
L = [x for x in L.values() if x.get('recDispensary')]
print(len(L), 'Michigan rec Dutchie stores', flush=True)
st = {'cached': 0, 'ok': 0, 'kept': 0, 'failed': 0}
def job(s):
    fn = f"{MEN}/{s['cName']}.json"
    age = time.time() - os.path.getmtime(fn) if os.path.exists(fn) else None
    if age is not None and age < MAX_AGE: return 'cached'
    m = menu(s['id']) if left() > 30 else None
    if not m:
        return 'kept' if age is not None and age < 36 * 3600 else 'failed'
    json.dump(m, open(fn + '.tmp', 'w')); os.replace(fn + '.tmp', fn); return 'ok'
with cf.ThreadPoolExecutor(4) as ex:
    for r in ex.map(job, L): st[r] += 1
print('dutchie-mi menus:', st, round(time.time() - T0), 's', flush=True)
