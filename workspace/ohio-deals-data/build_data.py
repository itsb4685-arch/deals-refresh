#!/usr/bin/env python3
"""Ohio Deals: build the compact app menu (same v1 format as MI Deals export_data.py) from raw/wm_rows.json (+ raw/jc_rows.json if present).
Brand match = Weedmaps brand field OR product-name regex (many Ohio rows have no brand). Dedupe: same store + normalized name + size -> cheapest.
Stores: coordinates from the Weedmaps listing, county (FCC area API, cached) -> combined sales tax rate (oh_county_tax.json), drive time from
downtown Toledo (OSRM table, cached). Output: deals.json (compact) + brand_counts.json. Usage: build_data.py [OUT]"""
import json, os, re, sys, time, subprocess, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else f'{HERE}/deals.json'
TOLEDO = {'label': 'Toledo, OH', 'lat': 41.6528, 'lon': -83.5379}
# order = home grid order (Tom & Berry first)
BRANDS = [
 ('tom-berry', 'Tom & Berry', r'tom\s*(?:&amp;|&|and|\+|n)?\s*berr', ['tom-berry', 'tom-and-berry', 'tom-berry-premium-reserve']),
 ('klutch', 'Klutch Cannabis', r'\bklutch\b', ['klutch', 'klutch-cannabis']),
 ('woodward', 'Woodward Fine Cannabis', r'\bwoodward\b', ['woodward-fine-cannabis', 'woodward', 'fire-rock-woodward-fine-cannabis']),
 ('riviera-creek', 'Riviera Creek', r'\briviera\s*creek\b|\briviera\b', ['riviera-creek']),
 ('ancient-roots', 'Ancient Roots', r'\bancient\s*roots\b', ['ancient-roots']),
 ('galenas', 'Galenas', r'\bgalenas\b', ['galenas']),
 ('hundred-percent', 'Hundred Percent Labs', r'\bhundred\s*percent\b|\b100\s*%\s*labs\b|\b100 percent labs\b', ['hundred-percent-labs', 'hundred-percent']),
 ('wellspring', 'Wellspring Fields', r'\bwellspring\b', ['wellspring-fields']),
 ('josh-d', 'Josh D', r'\bjosh\s*d\s*(?:farms|genetics|cannabis)\b|^\s*josh\s*d\s*[|\-]', ['josh-d', 'josh-d-farms']),
 ('neighborgoods', 'Neighborgoods', r'\bneighbou?r\s*goods\b', ['neighborgoods', 'neighbor-goods']),
 ('firelands', 'Firelands Scientific', r'\bfirelands\b', ['firelands-scientific', 'firelands']),
 ('wondergrove', 'Wondergrove', r'\bwonder\s*grove\b', ['wondergrove', 'wonder-grove']),
 ('hillfire', 'Hillfire', r'\bhill\s*fire\b', ['hillfire', 'hill-fire']),
]
BRX = [(re.compile(rx, re.I), i) for i, (_, _, rx, _) in enumerate(BRANDS)]
NAMEKEY = {re.sub(r'[^a-z0-9]', '', b[1].lower()): i for i, b in enumerate(BRANDS)}
NAMEKEY.update({'tomberry': 0, 'tomandberry': 0, 'tomberrypremiumreserve': 0, 'tomandberrypremiumreserve': 0, 'klutch': 1, 'woodward': 2, 'hundredpercent': 6, 'firelands': 10, 'joshdfarms': 8})
SLUGS = {s: i for i, b in enumerate(BRANDS) for s in b[3]}
TYPES = ['Flower', 'Pre-roll', 'Concentrate', 'Vape', 'Edible']
def brand_of(r):
    if r.get('bslug') in SLUGS: return SLUGS[r['bslug']]
    bn = re.sub(r'[^a-z0-9]', '', (r.get('brand') or '').lower())
    if bn in NAMEKEY: return NAMEKEY[bn]
    for rx, i in BRX:
        if i == 8 and r.get('brand'): continue          # "Josh D OG" is a strain name: name match only for brandless rows
        if rx.search(r['n']): return i
    return None
def nkey(n): return re.sub(r'[^a-z0-9]', '', n.lower())
def curl_json(u, timeout=40):
    r = subprocess.run(['curl', '-sg', '-m', str(timeout), '-A', 'OhioDeals/1.0 (private hobby app; peonyreed96@mail.grokbot.com)', u], capture_output=True, text=True)
    try: return json.loads(r.stdout)
    except ValueError: return None
def main():
    wm = json.load(open(f'{HERE}/raw/wm_rows.json'))
    rows = list(wm['rows']); src = ['Weedmaps']
    L = {('w:' + l['slug']): l for l in json.load(open(f'{HERE}/raw/wm_listings.json'))}
    # v1.1/v1.2: extra sources (stores' own menu platforms). Stores are deduped by address against everything already loaded: same street number +
    # zip, or same street number within ~300 m. A matched store reuses the existing key, so identical product/size rows collapse to the cheapest.
    def akey(street, z): m = re.match(r'\s*(\d+)', street or ''); return (m.group(1) if m else (street or '').lower()[:12], (z or '')[:5])
    def find_same(lst):
        wk = next((k for k, l in L.items() if akey(l.get('address'), l.get('zip_code')) == akey(lst['address'], lst['zip_code'])), None)
        if wk or not lst.get('latitude'): return wk
        n0 = akey(lst['address'], '')[0]
        for k2, l2 in L.items():
            if akey(l2.get('address'), '')[0] == n0 and l2.get('latitude') and abs(l2['latitude'] - lst['latitude']) < 0.003 and abs(l2['longitude'] - lst['longitude']) < 0.004: return k2
        return None
    def jane_l(x):
        fa = [p.strip() for p in (x.get('full_address') or '').split(',')]; g = x.get('_geoloc') or {}
        return 'j:' + str(x.get('id') or x['objectID']), dict(name=x['name'], city=x.get('city'), latitude=g.get('lat'), longitude=g.get('lng'), address=fa[0] if fa else '', zip_code=fa[-1] if fa else '')
    def dut_l(x):
        lo = x.get('location') or {}; c = (lo.get('geometry') or {}).get('coordinates') or [None, None]
        return 'd:' + x['cName'], dict(name=x['name'], city=lo.get('city'), latitude=c[1], longitude=c[0], address=lo.get('ln1'), zip_code=lo.get('zipcode'))
    def bloom_l(x): return x['key'], dict(name=x['name'], city=x.get('city'), latitude=x.get('latitude'), longitude=x.get('longitude'), address=x.get('address'), zip_code=x.get('zip_code'))
    def jc_l(x): return x['key'], dict(name=x['name'], city=x.get('city'), latitude=x.get('latitude'), longitude=x.get('longitude'), address=x.get('address'), zip_code=x.get('zip_code'))
    for nm, rf, lf, conv in [('Dutchie', 'dutchie_rows.json', 'dutchie_listings.json', dut_l), ('Jane', 'jane_rows.json', 'jane_listings.json', jane_l), ('Bloom site', 'bloom_rows.json', 'bloom_listings.json', bloom_l), ('JointCommerce', 'jc_rows.json', 'jc_listings.json', jc_l)]:
        rf, lf = f'{HERE}/raw/{rf}', f'{HERE}/raw/{lf}'
        if not (os.path.exists(rf) and os.path.exists(lf) and time.time() - os.path.getmtime(rf) < 36 * 3600): continue
        remap = {}
        for x in json.load(open(lf)):
            k, lst = conv(x); wk = find_same(lst)
            if wk: remap[k] = wk
            else: L[k] = lst
        rr = json.load(open(rf)).get('rows', [])
        if nm == 'JointCommerce':
            for r0 in rr: r0['_jc'] = 1   # v1.3.1: JointCommerce is a last-resort fallback (see below)
        for r0 in rr: r0['key'] = remap.get(r0['key'], r0['key'])
        rows += rr; src.append(nm); print(nm.lower(), 'rows', len(rr), 'stores merged into an existing store by address', len(remap))
    # brand match + dedupe
    # v1.3.1: JointCommerce rows of a store are used only when no other source has that store's menu, or the other source shows
    # under 60% as many of our brands' rows as JointCommerce's last good menu did (then both are merged, cheapest wins).
    from collections import Counter as _C
    _jc = _C(r['key'] for r in rows if r.get('_jc') and brand_of(r) is not None); _ot = _C(r['key'] for r in rows if not r.get('_jc') and brand_of(r) is not None)
    _drop = {k for k in _jc if _ot.get(k, 0) >= 0.6 * _jc[k]}
    print('JointCommerce fallback: stores dropped (covered by another source)', len(_drop), '; kept as fallback', len(set(_jc) - _drop), sorted(set(_jc) - _drop))
    rows = [r for r in rows if not (r.get('_jc') and r['key'] in _drop)]
    best = {}
    for r in rows:
        bi = brand_of(r)
        if bi is None or not r.get('p') or r['t'] not in TYPES: continue
        k = (r['key'], bi, nkey(r['n']), r.get('sz') or '')
        o = best.get(k)
        if not o or r['p'] < o[1]['p']: best[k] = (bi, r)
    # stores
    skeys = sorted({r['key'] for _, r in best.values()})
    cache_f = f'{HERE}/store_cache.json'; cache = json.load(open(cache_f)) if os.path.exists(cache_f) else {}
    tax = json.load(open(f'{HERE}/oh_county_tax.json'))['rates']
    for k in skeys:
        l = L.get(k) or {}; c = cache.setdefault(k, {})
        c.update(name=l.get('name') or c.get('name') or k, city=l.get('city') or c.get('city'), lat=l.get('latitude') or c.get('lat'), lon=l.get('longitude') or c.get('lon'),
                 street=(f"{l['address']}, {l['city']}, OH {l.get('zip_code') or ''}".strip() if l.get('address') else c.get('street')))
        if c.get('lat') and not c.get('county'):
            d = curl_json(f"https://geo.fcc.gov/api/census/area?lat={c['lat']}&lon={c['lon']}&format=json")
            try: c['county'] = d['results'][0]['county_name'].replace(' County', '')
            except Exception: pass
            time.sleep(0.2)
    need = [k for k in skeys if cache[k].get('lat') and cache[k].get('min') is None]
    for i in range(0, len(need), 80):
        ch = need[i:i + 80]
        coords = ';'.join([f"{TOLEDO['lon']},{TOLEDO['lat']}"] + [f"{cache[k]['lon']},{cache[k]['lat']}" for k in ch])
        d = curl_json(f'https://router.project-osrm.org/table/v1/driving/{coords}?sources=0&annotations=duration,distance', 60)
        if d and d.get('code') == 'Ok':
            for j, k in enumerate(ch):
                du, di = d['durations'][0][j + 1], d['distances'][0][j + 1]
                if du is not None: cache[k]['min'] = round(du / 60); cache[k]['mi'] = round(di / 1609.344, 1)
        time.sleep(1)
    json.dump(cache, open(cache_f, 'w'), indent=0)
    avg = round(sum(tax.values()) / max(1, len(tax)) - 0, 2)
    stores = []; sidx = {}
    for k in skeys:
        c = cache[k]; county = c.get('county'); rate = tax.get(county) if county else None
        sidx[k] = len(stores)
        stores.append([c['name'], c.get('city') or '', c.get('min'), c.get('mi'), c.get('lat') and round(c['lat'], 6), c.get('lon') and round(c['lon'], 6), c.get('street'), rate, county])
    brands = [{'id': b[0], 'name': b[1], 'tables': ['All listings'], 'headline': ''} for b in BRANDS]
    items = []; counts = {b[1]: {'listings': 0, 'stores': set(), 'on_sale': 0} for b in BRANDS}
    for (key, bi, _, _), (_, r) in sorted(best.items(), key=lambda x: (x[1][0], x[1][1]['p'])):
        items.append([bi, 0, TYPES.index(r['t']), r['n'], r.get('sz') or '', r['p'], r.get('w') or 0, r.get('pc') or 0, sidx[key], r.get('u') or '', -1, None, None, 0])
        c = counts[BRANDS[bi][1]]; c['listings'] += 1; c['stores'].add(key); c['on_sale'] += 1 if r.get('pc') else 0
    now = time.time()
    upd = time.strftime('%b %-d, %Y, %-I:%M %p ET', time.localtime(now))
    o = {'v': 1, 'updated': upd, 'generated': time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(now)), 'types': TYPES, 'qgrades': [], 'qforms': [],
         'origin': TOLEDO, 'state': 'OH', 'sources': src, 'stores': stores, 'brands': brands, 'items': items}
    json.dump(o, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
    bc = {k: {'listings': v['listings'], 'stores': len(v['stores']), 'on_sale': v['on_sale']} for k, v in counts.items()}
    json.dump(bc, open(f'{HERE}/brand_counts.json', 'w'), indent=1)
    print(OUT, os.path.getsize(OUT), 'items', len(items), 'stores', len(stores), 'with county', sum(1 for s in stores if s[8]), 'with drive time', sum(1 for s in stores if s[2] is not None))
    for k, v in bc.items(): print(f"  {k:24s} {v['listings']:5d} listings at {v['stores']:3d} stores ({v['on_sale']} on sale)" + ('  <-- ZERO' if not v['listings'] else ''))
if __name__ == '__main__': main()
