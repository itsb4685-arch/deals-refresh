"""Store identity: which store keys (j: JointCommerce, l: live.710labs.com, w: Weedmaps) are the same physical store.

Two keys are one store when their license number matches (Weedmaps detail listing; rarely available), or when their street address matches
(house number + street name + ZIP, or + city when a ZIP is missing) AND the suite numbers do not conflict AND the two share a name token
(from the store names, the slugs, or the Weedmaps contact email; generic words such as cannabis / dispensary / city names do not count).
The name check stops stores in one plaza (e.g. 14750 Laplaisance Rd: House of Dank, PUFF, Exclusive) from merging; Trap Stars - Monroe
(Weedmaps slug joyology-of-monroe, email @orderjoyology.com) and Joyology - Monroe share "joyology".
Addresses come from files the pipelines already download (no extra requests):
  j: */jcs/<slug>.html, */raw/menus/<slug>.html  (JSON-LD streetAddress / postalCode)
  l: 710labs-mi/stores/<slug>.html                (JSON-LD)
  w: weedmaps-mi/listings.json, superdope-mi/wm_listings.json (address, zip_code, license_number when present)
Cache: combined-mi/store_addresses.json {key: {street, zip, city, addr_id, license}}. Keys without an address stay on their own.
"""
import glob, json, os, re

W = '/workspace'
CACHE = f'{W}/combined-mi/store_addresses.json'
DIRS = {'north': 'n', 'south': 's', 'east': 'e', 'west': 'w', 'n': 'n', 's': 's', 'e': 'e', 'w': 'w'}
SUFFIX = {'road', 'rd', 'street', 'st', 'avenue', 'ave', 'av', 'boulevard', 'blvd', 'drive', 'dr', 'highway', 'hwy', 'lane', 'ln', 'court', 'ct',
          'parkway', 'pkwy', 'place', 'pl', 'trail', 'trl', 'way', 'suite', 'ste', 'unit', 'circle', 'cir', 'center', 'ctr', 'pike'}


def addr_id(street, zipc, city):
    s = re.sub(r'[^a-z0-9 ]', ' ', (street or '').lower())
    w = s.split()
    if not w or not w[0].isdigit(): return None
    num = w[0]; rest = [x for x in w[1:] if x not in DIRS]
    name = []
    for x in rest:
        if x in SUFFIX or x == '#': break
        name.append(x)
    if not name: return None
    z = re.match(r'\d{5}', zipc or '')
    loc = z.group(0) if z else re.sub(r'[^a-z]', '', (city or '').lower())
    return f'{num} {" ".join(name[:2])} {loc}'


GENERIC = set('''cannabis dispensary dispensaries recreational rec medical med adult use co company the of and mi michigan llc inc provisioning provisions
outlet store shop cannabis\'s now open 21 new llc2 ii mmd center'''.split())


def suite(street):
    m = re.search(r'\b(?:ste|suite|unit|units|#)\.?\s*([a-z]?\d+[a-z]?)', (street or '').lower())
    return m.group(1) if m else None


def name_tokens(*texts):
    out = set()
    for t in texts:
        for w in re.split(r'[^a-z0-9]+', (t or '').lower()):
            if len(w) >= 3 and not w.isdigit() and w not in GENERIC: out.add(w)
    return out


def _jsonld(h):
    h = h.replace('\\"', '"').replace('\\/', '/')
    m = re.search(r'"streetAddress":"([^"]*)"', h)
    if not m: return None
    seg = h[m.start():m.start() + 400]
    z = re.search(r'"postalCode":"([^"]*)"', seg); c = re.search(r'"addressLocality":"([^"]*)"', seg)
    return dict(street=m.group(1), zip=z.group(1) if z else '', city=c.group(1) if c else '')


def build(keys, names=None):
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    wm = {}
    for f in (f'{W}/superdope-mi/wm_listings.json', f'{W}/weedmaps-mi/listings.json'):
        try:
            for x in json.load(open(f)): wm[x['slug']] = x
        except Exception: pass
    for k in keys:
        if k in cache and cache[k].get('addr_id') and not k.startswith('w:'): continue
        p, slug = k[0], k[2:]
        rec = None
        if p == 'w' and slug in wm:
            x = wm[slug]; rec = dict(street=x.get('address') or '', zip=x.get('zip_code') or '', city=x.get('city') or '', license=x.get('license_number'), name=x.get('name'), email=x.get('email') or '')
        elif p == 'j':
            for f in glob.glob(f'{W}/*/jcs/{slug}.html') + glob.glob(f'{W}/*/raw/menus/{slug}.html'):
                try: rec = _jsonld(open(f, errors='ignore').read())
                except OSError: rec = None
                if rec: break
        elif p == 'l':
            f = f'{W}/710labs-mi/stores/{slug}.html'
            if os.path.exists(f): rec = _jsonld(open(f, errors='ignore').read())
        if rec:
            rec['addr_id'] = addr_id(rec['street'], rec['zip'], rec['city']); cache[k] = rec
        elif k not in cache: cache[k] = dict(addr_id=None)
    json.dump(cache, open(CACHE, 'w'), indent=0)
    # union-find over shared license, or shared address + compatible suite + a shared name token
    names = names or {}
    def toks(k):
        rec = cache.get(k) or {}
        city = re.split(r'[^a-z]+', (rec.get('city') or '').lower())
        return name_tokens(k[2:], names.get(k), rec.get('name'), (rec.get('email') or '').split('@')[-1].split('.')[0]) - set(city)
    parent = {k: k for k in keys}
    def find(a):
        while parent[a] != a: parent[a] = parent[parent[a]]; a = parent[a]
        return a
    by_lic, by_addr = {}, {}
    for k in keys:
        rec = cache.get(k) or {}
        if rec.get('license'):
            if rec['license'] in by_lic: parent[find(k)] = find(by_lic[rec['license']])
            else: by_lic[rec['license']] = k
        if rec.get('addr_id'): by_addr.setdefault(rec['addr_id'], []).append(k)
    for a, ks in by_addr.items():
        for i, k1 in enumerate(ks):
            for k2 in ks[i + 1:]:
                s1, s2 = suite((cache.get(k1) or {}).get('street')), suite((cache.get(k2) or {}).get('street'))
                if s1 and s2 and s1 != s2: continue
                if not (toks(k1) & toks(k2)): continue
                parent[find(k1)] = find(k2)
    groups = {}
    for k in keys: groups.setdefault(find(k), []).append(k)
    return {k: g for g in groups.values() for k in g}, cache
