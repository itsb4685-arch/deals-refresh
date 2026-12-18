#!/usr/bin/env python3
"""Ohio Bloom stores from Bloom's own site (bloommarijuana.com), Dec 18 2026. The site's menu pages load products from its public
/api/products/menu-list endpoint (rec prices; each answer holds at most 50 products), so the menu is pulled per category + subcategory,
and split further by brand when a slice has more than 50. Output: raw/<store>.json (full product list) - written only when complete;
on failure the previous file stays. Hard overall time budget (BLOOM_BUDGET_S, default 240 s)."""
import json, os, sys, time, urllib.parse, concurrent.futures as cf
from curl_cffi import requests as cr
HERE = os.path.dirname(os.path.abspath(__file__)); RAW = f'{HERE}/raw'; os.makedirs(RAW, exist_ok=True)
S = cr.Session(impersonate='chrome')
STORES = {'akron': 'Bloom Akron', 'columbus': 'Bloom West Columbus', 'sevenmile': 'Bloom Seven Mile'}
BUDGET = int(os.environ.get('BLOOM_BUDGET_S', '240')); T0 = time.time()
def get(store, filters, tries=3):
    q = urllib.parse.urlencode({'store': store, 'userType': 'rec', 'filters': json.dumps(filters)})
    for a in range(tries):
        if time.time() - T0 > BUDGET: return None
        try:
            r = S.get('https://bloommarijuana.com/api/products/menu-list?' + q, timeout=30)
            if r.status_code == 200:
                d = r.json()
                if isinstance(d.get('products'), list): return d
        except Exception: pass
        time.sleep(1.5 * (a + 1))
    return None
def page_conf(store):
    import re
    r = S.get(f'https://bloommarijuana.com/oh/{store}-dispensary/products', timeout=40)
    h = r.text
    cats = {}
    for m in re.finditer(r'\\"category\\":\\"([a-z-]+)\\",\\"subcategories\\":\[(.*?)\]', h):
        cats[m.group(1)] = re.findall(r'\\"value\\":\\"([^\\]+)\\"', m.group(2))
    brands = sorted(set(re.findall(r'\\"display\\":\\"[^\\]*\\",\\"value\\":\\"([^\\]+)\\",\\"image\\":\\"https://api\.bloommarijuana\.com/images\?src=[^\\]*catalog-logos', h)))
    return cats, brands
def key(p): return (p.get('productUrl'), p.get('fullName'))
def store_menu(store):
    cats, brands = page_conf(store)
    if not cats: return None, 'no menu config'
    out = {}; incomplete = 0
    for cat, subs in cats.items():
        if cat in ('gear',): continue
        for sub in subs or [None]:
            f = {'category': cat}
            if sub: f['subcategory'] = sub
            d = get(store, f)
            if d is None: incomplete += 1; continue
            ps = d['products']
            if d['total'] > len(ps):
                got = {}
                for b in brands:
                    d2 = get(store, dict(f, brand=b))
                    if d2 is None: incomplete += 1; continue
                    for p in d2['products']: got[key(p)] = p
                    if d2['total'] > len(d2['products']): incomplete += 1
                for p in ps: got.setdefault(key(p), p)
                if len(got) < d['total']: incomplete += 1
                ps = list(got.values())
            for p in ps: out[key(p)] = p
    return list(out.values()), f'incomplete slices {incomplete}'
rc = 0
for st, name in STORES.items():
    ps, note = store_menu(st)
    fn = f'{RAW}/{st}.json'
    if not ps:
        print(st, 'FAILED', note, '(previous kept)'); rc = 1; continue
    old = len(json.load(open(fn))) if os.path.exists(fn) else 0
    if old and len(ps) < 0.5 * old:
        print(st, f'only {len(ps)} products vs {old} last good; previous kept'); rc = 1; continue
    json.dump(ps, open(fn + '.tmp', 'w')); os.replace(fn + '.tmp', fn)
    print(st, name, len(ps), 'products;', note, round(time.time() - T0), 's')
sys.exit(rc)
