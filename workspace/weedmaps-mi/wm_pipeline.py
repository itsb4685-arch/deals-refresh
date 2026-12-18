#!/usr/bin/env python3
"""Weedmaps pipeline step for the MI deals pages + Telegram bot (run by run_all.sh; feeds combined-mi/build_combined.py).

1. Store list: Weedmaps listings near downtown Monroe (public api-g.weedmaps.com discovery JSON, the same calls weedmaps.com makes),
   MI recreational/hybrid storefronts within 90 straight-line miles, then OSRM driving time (router.project-osrm.org table API,
   cached in osrm_cache.json by slug; only new stores are routed). Kept: <= 120 driving minutes. A store OSRM cannot route is dropped (never guessed).
2. Menus: one brand-filtered menu call per store (filter[brand_slugs][] for the 5 brands Weedmaps has brand pages for:
   710 Labs, Fear of Boof, STIIIZY, Muha Meds, Super Dope), 50 items per page. Global rate limit ~2 requests/s, 3 workers.
   Bodega Boyz, Clout King and Monopoly Melts have no Weedmaps brand page; finding them would need every full menu
   (~6,500+ requests, ~55 min at 2 req/s, over the 25 min budget), so those three stay on JointCommerce only.
3. Weedmaps lists many items several times (one per POS batch): collapsed on (brand, name, size, price), newest updated_at kept.
4. Items that were in the previous run but are no longer listed go to gone.json (not shown anywhere).
Outputs: listings.json (store list incl. address/zip), rows.json {meta, stores, rows}, gone.json. No stock field exists on Weedmaps.
"""
import json, os, re, subprocess, sys, time, threading, datetime, zoneinfo, concurrent.futures as cf

HERE = os.path.dirname(os.path.abspath(__file__))
API = 'https://api-g.weedmaps.com/discovery/v1'
ET = zoneinfo.ZoneInfo('America/New_York')
MONROE = (41.9145037, -83.3968252)
CROW_MI, MAX_MIN = 90, 120
BRANDS = {'710-labs': '710 Labs', 'fear-of-boof': 'Fear of Boof', 'stiiizy': 'STIIIZY', 'muha-meds': 'Muha Meds', 'super-dope': 'Super Dope',
          # v1.14 (Dec 13, 2026): JointCommerce is now a fallback; these brands' Weedmaps brand tags are added to the same brand-filtered call
          'the-bodega-boyz': 'Bodega Boyz', 'backpack-boyz': 'Backpack Boyz', 'cookies': 'Cookies', 'wyld': 'Wyld', 'covert-cups': 'Covert',
          'camino': 'Kiva', 'kiva-confections': 'Kiva', 'lost-farm': 'Lost Farm', 'peak-extracts': 'Peak Extracts'}
TYPE = {'Flower': 'Flower', 'Pre-rolls': 'Pre-roll', 'Infused Pre-rolls': 'Pre-roll', 'Vape Pens': 'Vape', 'Concentrates': 'Concentrate', 'Edibles': 'Edible', 'Drinks': 'Edible'}
RATE = 0.35         # seconds between requests, all workers together (~2 req/s)
_lock = threading.Lock(); _last = [0.0]; STATS = dict(req=0, fail=0, blocked=0)


def get(url, tries=3):
    for a in range(tries):
        with _lock:
            w = RATE - (time.time() - _last[0])
            if w > 0: time.sleep(w)
            _last[0] = time.time()
        r = subprocess.run(['curl', '-sg', '-m', '40', '-A', 'curl/8', '-w', '\n%{http_code}', url], capture_output=True, text=True)
        STATS['req'] += 1
        body, _, code = r.stdout.rpartition('\n')
        if code == '200':
            try: return json.loads(body)
            except ValueError: pass
        if code in ('403', '429'):
            STATS['blocked'] += 1; print('blocked/rate-limited', code, url, file=sys.stderr); time.sleep(15 * (a + 1))
        else: time.sleep(2)
    STATS['fail'] += 1
    return None


def listings():
    L = []
    for p in range(1, 20):
        d = get(f'{API}/listings?latlng={MONROE[0]},{MONROE[1]}&filter%5Bplural_types%5D%5B%5D=dispensaries&filter%5Bbounding_radius%5D={CROW_MI}mi'
                f'&filter%5Bbounding_latlng%5D={MONROE[0]},{MONROE[1]}&sort_by=distance&page_size=100&page={p}')
        if d is None: raise SystemExit('listing fetch failed')
        x = d['data']['listings']; L += x
        if len(x) < 100: break
    return [l for l in L if l['state'] == 'Michigan' and l.get('license_type') in ('recreational', 'hybrid') and 'storefront' in (l.get('retailer_services') or [])
            and l.get('latitude') and (l.get('distance') or 0) <= CROW_MI]


def osrm(L):
    cf_ = f'{HERE}/osrm_cache.json'
    cache = json.load(open(cf_)) if os.path.exists(cf_) else {}
    todo = [l for l in L if l['slug'] not in cache or cache[l['slug']].get('ll') != [l['latitude'], l['longitude']]]
    for i in range(0, len(todo), 80):
        b = todo[i:i + 80]
        coords = f'{MONROE[1]},{MONROE[0]};' + ';'.join(f"{l['longitude']},{l['latitude']}" for l in b)
        r = subprocess.run(['curl', '-s', '-m', '60', '-A', 'grokbot-mi-deals-distance/1.0', f'https://router.project-osrm.org/table/v1/driving/{coords}?sources=0&annotations=distance,duration'], capture_output=True, text=True)
        try: res = json.loads(r.stdout)
        except ValueError: res = {}
        if res.get('code') != 'Ok': print('OSRM batch failed', i, res.get('code'), file=sys.stderr); continue
        for l, d, t in zip(b, res['distances'][0][1:], res['durations'][0][1:]):
            cache[l['slug']] = dict(ll=[l['latitude'], l['longitude']], miles=round(d / 1609.344, 1) if d is not None else None, minutes=int(round(t / 60)) if t is not None else None)
        time.sleep(1)
    json.dump(cache, open(cf_, 'w'), indent=0)
    return cache


def menu(slug):
    q = ''.join(f'&filter%5Bbrand_slugs%5D%5B%5D={b}' for b in BRANDS)
    out, p, upd = [], 1, None
    while True:
        d = get(f'{API}/listings/dispensaries/{slug}/menu_items?page_size=50&page={p}{q}')
        if d is None: return None, None
        upd = d['meta'].get('updated_at'); x = d['data']['menu_items']; out += x
        if len(x) < 50 or p * 50 >= d['meta']['total_menu_items']: break
        p += 1
    return out, upd


def size(p, name=''):
    m = re.search(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(g|mg)\b', name or '', re.I)     # size printed in the name first (compliance weight is sometimes the device)
    if m: return f'{float(m.group(1)):g}{m.group(2).lower()}'
    mg = p.get('compliance_net_mg')
    if mg and p.get('unit') in ('ounce', 'gram'): return f'{mg / 1000:g}g'
    m = re.search(r'(\d+(?:\.\d+)?)\s*(mg|g)\b', p.get('label') or '', re.I)
    return f'{m.group(1)}{m.group(2).lower()}' if m else (p.get('label') or '—')


def brand_of(i):
    be = i.get('brand_endorsement') or {}
    return BRANDS.get(be.get('brand_slug'))


def main():
    t0 = time.time()
    L = listings()
    oc = osrm(L)
    keep = []
    for l in L:
        o = oc.get(l['slug']) or {}
        if o.get('minutes') is not None and o['minutes'] <= MAX_MIN: keep.append(l | dict(miles=o['miles'], minutes=o['minutes']))
    json.dump([dict(slug=l['slug'], name=l['name'], city=l['city'], address=l.get('address'), zip_code=l.get('zip_code'), latitude=l['latitude'], longitude=l['longitude'],
                    license_type=l['license_type'], miles=l['miles'], minutes=l['minutes'], menu_items_count=l.get('menu_items_count'), phone=l.get('phone_number')) for l in keep],
              open(f'{HERE}/listings.json.tmp', 'w'), indent=0)
    print(f'{len(L)} MI rec/hybrid storefronts within {CROW_MI} straight-line mi; {len(keep)} within {MAX_MIN} driving min')
    rows, stores, failed = [], [], []
    def job(l):
        if not l.get('menu_items_count'): return l, [], None
        m, upd = menu(l['slug']); return l, m, upd
    with cf.ThreadPoolExecutor(3) as ex:
        for l, m, upd in ex.map(job, keep):
            if m is None: failed.append(l['slug']); continue
            best = {}
            for i in m:
                b = brand_of(i); p = i.get('price') or {}
                if not b or not p.get('price'): continue
                ec = i.get('edge_category') or {}
                root = (ec.get('ancestors') or [{}])[0].get('name') or ec.get('name') or ''
                t = TYPE.get(root)
                if not t: continue
                w = p.get('original_price') if p.get('on_sale') else 0
                pc = round(100 * (1 - p['price'] / w)) if w and w > p['price'] else 0
                r = dict(brand=b, n=i['name'], t=t, sub=ec.get('name') or '', sz=size(p, i['name']), p=float(p['price']), w=float(w or 0), pc=pc, s=l['name'], c=l['city'], slug=l['slug'],
                         u=f"https://weedmaps.com/dispensaries/{l['slug']}/menu/{i['slug']}", id=i['id'], upd=i.get('updated_at'), menu_upd=upd)
                k = (b, r['n'].lower(), r['sz'], r['p'])
                if k not in best or (r['upd'] or '') > (best[k]['upd'] or ''): best[k] = r
            rows += best.values()
            stores.append(dict(slug=l['slug'], name=l['name'], items=len(m), ours=len(best), menu_upd=upd))
    prev = {}
    if os.path.exists(f'{HERE}/rows.json'):
        try: prev = {(r['slug'], r['brand'], r['n'], r['sz']): r for r in json.load(open(f'{HERE}/rows.json'))['rows']}
        except Exception: prev = {}
    now = {(r['slug'], r['brand'], r['n'], r['sz']) for r in rows}
    ok_slugs = {s['slug'] for s in stores}
    gone = [r | dict(gone_at=datetime.datetime.now(ET).isoformat()) for k, r in prev.items() if k not in now and k[0] in ok_slugs]
    checked = datetime.datetime.now(ET).strftime('%b %-d, %Y, %-I:%M %p ET')
    meta = dict(checked=checked, stores_listed=len(keep), stores_ok=len(stores), stores_failed=failed, rows=len(rows), gone=len(gone), seconds=round(time.time() - t0), **STATS,
                brands=list(BRANDS.values()), not_covered=['Clout King', 'Monopoly Melts', 'Flight'])
    if len(stores) < 0.7 * len(keep): raise SystemExit(f'too many store failures ({len(failed)}/{len(keep)}); previous rows.json kept')
    json.dump(dict(meta=meta, stores=stores, rows=rows), open(f'{HERE}/rows.json.tmp', 'w'), ensure_ascii=False)
    json.dump(gone, open(f'{HERE}/gone.json', 'w'), ensure_ascii=False, indent=0)
    os.replace(f'{HERE}/rows.json.tmp', f'{HERE}/rows.json'); os.replace(f'{HERE}/listings.json.tmp', f'{HERE}/listings.json')
    print(json.dumps(meta))


if __name__ == '__main__': main()
