#!/usr/bin/env python3
"""Fill /workspace/combined-mi/store_distances.json with driving distance/time from downtown Monroe, MI.

Keyed by store key "<prefix>:<slug>" as used in the data block links (j: = JointCommerce, l: = 710 Labs shop, w: = Weedmaps).
Only stores that are not already cached (with a resolved distance) are looked up, so refreshes are cheap.
Coordinates: JointCommerce store pages embed {"store":{"slug":..,"lat":..,"lng":..}}; 710 Labs shop pages have JSON-LD geo;
Weedmaps listings (superdope-mi/wm_listings.json) carry latitude/longitude. If no coordinates are found, Nominatim geocodes the
store address (max 1 request/second). Routing: public OSRM demo server (router.project-osrm.org) table API, driving profile.
A store that cannot be located or routed is cached with miles = null and shown as a dash. Nothing is guessed.
Usage: python3 build_combined.py && python3 update_distances.py && python3 build_combined.py   (build writes store_keys.json first)
"""
import json, os, re, glob, sys, time, subprocess, urllib.parse, datetime, zoneinfo

OUT = '/workspace/combined-mi'
CACHE = f'{OUT}/store_distances.json'
ORIGIN = dict(label='Downtown Monroe, MI (Monroe city centre)', lat=41.9145037, lon=-83.3968252,
              source='OpenStreetMap/Nominatim "Monroe, Monroe County, Michigan"')
UA = 'grokbot-mi-deals-distance/1.0'

cache = json.load(open(CACHE)) if os.path.exists(CACHE) else dict(origin=ORIGIN, stores={})
cache['origin'] = ORIGIN
stores = cache.setdefault('stores', {})

# stores referenced by the data block (build_combined.py writes store_keys.json)
KEYS = sys.argv[sys.argv.index('--keys') + 1] if '--keys' in sys.argv else f'{OUT}/store_keys.json'     # --keys FILE: another page's store list (e.g. /workspace/710labs-mi/store_keys_710.json); results go into the same shared cache
need = json.load(open(KEYS))     # {key: {name, city}} written by build_combined.py (or a pipeline's own store_keys file)
todo = [k for k in need if not (k in stores and stores[k].get('miles') is not None)]
print(f'{len(need)} stores on the page, {len(todo)} to look up')

def curl(url):
    r = subprocess.run(['curl', '-sL', '-m', '40', '-A', UA, url], capture_output=True, text=True)
    return r.stdout

def jc_coords(slug):
    for f in glob.glob(f'/workspace/*/jcs/{slug}.html') + glob.glob(f'/workspace/*/raw/menus/{slug}.html'):
        h = open(f, errors='ignore').read().replace('\\"', '"')
        m = re.search(r'"store":\{"slug":"%s","lat":([-\d.]+),"lng":([-\d.]+)\}' % re.escape(slug), h)
        if m: return float(m.group(1)), float(m.group(2)), 'JointCommerce store page'
        m = re.search(r'"streetAddress":"([^"]*)".*?"addressLocality":"([^"]*)","addressRegion":"([^"]*)","postalCode":"([^"]*)"', h)
        if m: ADDR[slug] = f'{m.group(1)}, {m.group(2)}, {m.group(3)} {m.group(4)}'
    return None

def live_coords(slug):
    f = f'/workspace/710labs-mi/stores/{slug}.html'
    if not os.path.exists(f): return None
    h = open(f, errors='ignore').read().replace('\\/', '/')
    m = re.search(r'"geo":\{"@type":"GeoCoordinates","latitude":"([-\d.]+)","longitude":"([-\d.]+)"\}', h)
    if m: return float(m.group(1)), float(m.group(2)), '710 Labs shop page'
    return None

WM = None
def wm_coords(slug):
    global WM
    if WM is None:
        WM = {x['slug']: x for x in json.load(open('/workspace/superdope-mi/wm_listings.json'))}
        try: WM.update({x['slug']: x for x in json.load(open('/workspace/weedmaps-mi/listings.json'))})     # Weedmaps step store list (has lat/lon)
        except Exception: pass
    x = WM.get(slug)
    if x and x.get('latitude') and x.get('longitude'): return float(x['latitude']), float(x['longitude']), 'Weedmaps listing'
    if x and x.get('address'): ADDR[slug] = f"{x['address']}, {x.get('city', '')}, MI {x.get('zip_code', '')}"
    return None

ADDR = {}
last_nom = [0.0]
def nominatim(q):
    wait = 1.1 - (time.time() - last_nom[0])
    if wait > 0: time.sleep(wait)
    last_nom[0] = time.time()
    try:
        res = json.loads(curl('https://nominatim.openstreetmap.org/search?' + urllib.parse.urlencode(dict(q=q, format='json', limit=1, countrycodes='us'))))
    except Exception:
        return None
    if res: return float(res[0]['lat']), float(res[0]['lon']), 'Nominatim geocode of ' + q
    return None

located = {}
for k in todo:
    p, slug = k[0], k[2:]
    if p == 'd':      # Dec 18: Dutchie store key -> coordinates from the Dutchie store list
        try:
            _g = ((json.load(open('/workspace/dutchie-mi/listings.json')).get(slug) or {}).get('location') or {}).get('geometry', {}).get('coordinates')
            c = (_g[1], _g[0], 'Dutchie listing') if _g and _g[0] is not None else None
        except Exception: c = None
        if not c and (stores.get(k) or {}).get('lat') is not None: c = (stores[k]['lat'], stores[k]['lon'], stores[k].get('coord_source') or 'cached')
    else:
        c = jc_coords(slug) if p == 'j' else live_coords(slug) if p == 'l' else wm_coords(slug)
    if not c and slug in ADDR: c = nominatim(ADDR[slug])
    if not c and p == 'j':
        c = None
    rec = dict(name=need[k]['name'], city=need[k]['city'])
    if c: rec.update(lat=c[0], lon=c[1], coord_source=c[2]); located[k] = c
    else: rec.update(lat=None, lon=None, coord_source=None, note='could not locate')
    rec.update(miles=None, minutes=None)
    stores[k] = rec

# routing in batches (one origin + up to 80 destinations per call)
keys = list(located)
for i in range(0, len(keys), 80):
    b = keys[i:i + 80]
    coords = f"{ORIGIN['lon']},{ORIGIN['lat']};" + ';'.join(f"{located[k][1]},{located[k][0]}" for k in b)
    url = f'https://router.project-osrm.org/table/v1/driving/{coords}?sources=0&annotations=distance,duration'
    try:
        res = json.loads(curl(url))
    except Exception:
        res = {}
    if res.get('code') != 'Ok':
        print('OSRM failed for batch', i, res.get('code')); continue
    dist = res['distances'][0][1:]; dur = res['durations'][0][1:]
    for k, d, t in zip(b, dist, dur):
        if d is None or t is None: stores[k]['note'] = 'no route'; continue
        stores[k]['miles'] = round(d / 1609.344, 1); stores[k]['minutes'] = int(round(t / 60))
    time.sleep(1)

cache['updated'] = datetime.datetime.now(zoneinfo.ZoneInfo('America/New_York')).strftime('%b %-d, %Y, %-I:%M %p ET')
json.dump(cache, open(CACHE, 'w'), indent=1, ensure_ascii=False)
ok = sum(1 for k in need if stores.get(k, {}).get('miles') is not None)
print(f'located+routed {ok}/{len(need)}; missing:', [k for k in need if stores.get(k, {}).get('miles') is None])
