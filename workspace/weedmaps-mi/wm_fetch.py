#!/usr/bin/env python3
"""PROTOTYPE (not wired into any live pipeline). Weedmaps menus for MI dispensaries near Monroe, filtered to our 8 brands.

Uses the public JSON endpoints the weedmaps.com site itself calls (api-g.weedmaps.com/discovery/v1/...), plain curl, polite rate.
  listings near Monroe : /discovery/v1/listings?latlng=..&filter[bounding_latlng]=..&filter[bounding_radius]=130mi&sort_by=distance
  store menu           : /discovery/v1/listings/dispensaries/<slug>/menu_items?page_size=50&page=N   (page_size > 50 -> HTTP 406)
  brand-filtered menu  : ...menu_items?filter[brand_slugs][]=710-labs&filter[brand_slugs][]=muha-meds...   (several brands in one call)
Weedmaps has brand pages (slugs) for 5 of our brands. Bodega Boyz, Clout King and Monopoly Melts have no Weedmaps brand slug, so
finding them needs the full menu + name matching (mode --full).

Usage: python3 wm_fetch.py [--full] [--stores slug1,slug2,...] [--n 10]
Output: out_rows.json  rows {n,t,sz,p,w,pc,s,c,u,brand,key,wm_id,cat_wm,upd,orderable}  (n/t/sz/p/w/pc/s/c/u = same fields as build_combined R())
"""
import json, os, re, subprocess, sys, time, argparse, concurrent.futures as cf

API = 'https://api-g.weedmaps.com/discovery/v1'
HERE = os.path.dirname(os.path.abspath(__file__))
RAW = f'{HERE}/raw/menus'; os.makedirs(RAW, exist_ok=True)
MONROE = (41.9145037, -83.3968252)
WM_BRANDS = {'710-labs': '710 Labs', 'fear-of-boof': 'Fear of Boof', 'stiiizy': 'STIIIZY', 'muha-meds': 'Muha Meds', 'super-dope': 'Super Dope'}
# name patterns, used for items with no Weedmaps brand and for the 3 brands Weedmaps has no brand page for
NAME_RE = [('710 Labs', r'\b710 ?labs\b'), ('Fear of Boof', r'\bfear of boof\b'), ('Super Dope', r'\bsuper ?dope\b'), ('STIIIZY', r'\bstiii?zy\b'),
           ('Bodega Boyz', r'\bbodega boyz\b'), ('Muha Meds', r'\bmuha( meds)?\b'), ('Clout King', r'\bclout ?king\b'), ('Monopoly Melts', r'\bmonopoly( melts)?\b')]
TYPE = {'Flower': 'Flower', 'Pre-rolls': 'Pre-roll', 'Infused Pre-rolls': 'Pre-roll', 'Vape Pens': 'Vape', 'Concentrates': 'Concentrate', 'Edibles': 'Edible', 'Drinks': 'Edible'}
SLEEP = 0.6


def get(url, tries=3):
    for a in range(tries):
        r = subprocess.run(['curl', '-sg', '-m', '40', '-A', 'curl/8', '-w', '\n%{http_code}', url], capture_output=True, text=True)
        body, _, code = r.stdout.rpartition('\n')
        if code == '200':
            try: return json.loads(body)
            except ValueError: pass
        if code in ('403', '429'): print('BLOCKED/RATE', code, url, file=sys.stderr); time.sleep(10 * (a + 1))
        else: time.sleep(2)
    return None


def nearby(radius='130mi'):
    L = []
    for p in range(1, 20):
        d = get(f'{API}/listings?latlng={MONROE[0]},{MONROE[1]}&filter%5Bplural_types%5D%5B%5D=dispensaries&filter%5Bbounding_radius%5D={radius}'
                f'&filter%5Bbounding_latlng%5D={MONROE[0]},{MONROE[1]}&sort_by=distance&page_size=100&page={p}')
        x = (d or {}).get('data', {}).get('listings') or []
        L += x; time.sleep(SLEEP)
        if len(x) < 100: break
    return [l for l in L if l['state'] == 'Michigan' and l.get('license_type') != 'medical' and 'storefront' in (l.get('retailer_services') or [])]


def menu(slug, full):
    q = '' if full else ''.join(f'&filter%5Bbrand_slugs%5D%5B%5D={b}' for b in WM_BRANDS)
    out, p = [], 1
    while True:
        d = get(f'{API}/listings/dispensaries/{slug}/menu_items?page_size=50&page={p}{q}')
        if d is None: return out, 'error'
        x = d['data']['menu_items']; out += x; time.sleep(SLEEP)
        if len(x) < 50 or p * 50 >= d['meta']['total_menu_items']: break
        p += 1
    json.dump(out, open(f'{RAW}/{slug}{"" if full else ".brands"}.json', 'w'))
    return out, 'ok'


def brand_of(i):
    be = i.get('brand_endorsement') or {}
    if be.get('brand_slug') in WM_BRANDS: return WM_BRANDS[be['brand_slug']]
    if be.get('brand_name'): return None             # endorsed by some other brand (e.g. "Super Boof" strain by Peninsula) -> not ours
    for b, rx in NAME_RE:
        if re.search(rx, i['name'], re.I): return b
    return None


def size(p):
    if not p: return ''
    mg = p.get('compliance_net_mg')
    if mg and p.get('unit') in ('ounce', 'gram'): return f'{mg / 1000:g}g'
    return p.get('label') or ''


def row(i, l):
    p = i.get('price') or {}
    ec = i.get('edge_category') or {}
    root = (ec.get('ancestors') or [{}])[0].get('name') or ec.get('name') or ''
    t = TYPE.get(root, 'Other')
    w = p.get('original_price') if p.get('on_sale') else None
    pc = round(100 * (1 - p['price'] / w)) if w and p.get('price') and w > p['price'] else 0
    return dict(n=i['name'], t=t, sz=size(p), p=p.get('price'), w=w or 0, pc=pc, s=l['name'], c=l['city'], u=f"https://weedmaps.com/dispensaries/{l['slug']}/menu/{i['slug']}",
                brand=brand_of(i), key='w:' + l['slug'], wm_id=i['id'], cat_wm=f"{root} > {ec.get('name', '')}", upd=i.get('updated_at'), orderable=i.get('is_online_orderable'),
                miles_crow=round(l.get('distance') or 0, 1))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--full', action='store_true'); ap.add_argument('--stores'); ap.add_argument('--n', type=int, default=10)
    ap.add_argument('--workers', type=int, default=2); a = ap.parse_args()
    t0 = time.time()
    L = nearby(); json.dump(L, open(f'{HERE}/raw/nearby_mi.json', 'w'))
    if a.stores: want = a.stores.split(','); L = [l for l in L if l['slug'] in want]
    else: L = [l for l in L if l.get('menu_items_count')][:a.n]
    print(f'{len(L)} stores; mode={"full menu" if a.full else "brand filter"}')
    rows, stat = [], {}
    def job(l):
        cache = f'{RAW}/{l["slug"]}{"" if a.full else ".brands"}.json'
        if os.path.exists(cache) and time.time() - os.path.getmtime(cache) < 3 * 3600: return l, json.load(open(cache)), 'cached'
        m, s = menu(l['slug'], a.full); return l, m, s
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for l, m, s in ex.map(job, L):
            seen = set(); keep = []
            for i in m:
                if i['id'] in seen: continue
                seen.add(i['id']); r = row(i, l)
                if r['brand'] and r['t'] != 'Other' and r['p']: keep.append(r)
            rows += keep; stat[l['slug']] = dict(name=l['name'], status=s, menu_items=len(m), ours=len(keep))
            print(f"  {l['slug']:40s} {s:6s} menu={len(m):5d} ours={len(keep)}")
    json.dump(dict(generated=time.strftime('%Y-%m-%d %H:%M %Z'), stores=stat, rows=rows), open(f'{HERE}/out_rows.json', 'w'), indent=0)
    print(f'{len(rows)} rows -> out_rows.json in {time.time() - t0:.0f}s')


if __name__ == '__main__': main()
