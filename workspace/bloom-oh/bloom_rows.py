#!/usr/bin/env python3
"""Bloom own-site menus (raw/<store>.json from fetch_bloom.py) -> ../ohio-deals-data/raw/bloom_rows.json + bloom_listings.json (wm_rows format).
price = current rec price; discountedPrice is the regular price when higher. Kept only if the menus are under 36 h old."""
import json, os, time, datetime, zoneinfo
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = '/workspace/ohio-deals-data/raw'
ST = {'akron': ('Bloom Akron', 'Akron', '737 E North St', '44305', 41.087695, -81.491026),
      'columbus': ('Bloom West Columbus', 'Columbus', '1361 Georgesville Rd', '43228', 39.925857, -83.117527),
      'sevenmile': ('Bloom Seven Mile', 'Seven Mile', '403 South Main Street', '45062', 39.480056, -84.551892)}
TYPE = {'flower': 'Flower', 'pre-roll': 'Pre-roll', 'extract': 'Concentrate', 'vape': 'Vape', 'edible': 'Edible'}
rows, L = [], []
for st, (name, city, street, z, lat, lon) in ST.items():
    fn = f'{HERE}/raw/{st}.json'
    if not os.path.exists(fn) or time.time() - os.path.getmtime(fn) > 36 * 3600: print('bloom', st, 'missing or older than 36 h; skipped'); continue
    L.append(dict(key='b:' + st, name=name, city=city, address=street, zip_code=z, latitude=lat, longitude=lon))
    for p in json.load(open(fn)):
        t = TYPE.get(p.get('category') or '')
        if not t or not p.get('price'): continue
        price = float(p['price']); was = float(p['discountedPrice']) if p.get('discountedPrice') and float(p['discountedPrice']) > price else 0
        pc = round(100 * (1 - price / was)) if was else 0
        rows.append(dict(n=p.get('fullName') or p['name'], t=t, sub=p.get('subcategory') or '', sz=(p.get('categoryWeight') or '').replace(' ', ''), p=round(price, 2), w=was if pc else 0, pc=pc,
                         s=name, c=city, u='https://bloommarijuana.com/oh' + (p.get('productUrl') or ''), brand=p.get('brand'), bslug=p.get('brandSlug'), key='b:' + st, id=p.get('productId')))
if rows:
    meta = dict(generated=datetime.datetime.now(zoneinfo.ZoneInfo('America/New_York')).isoformat())
    json.dump(L, open(f'{OUT}/bloom_listings.json.tmp', 'w')); os.replace(f'{OUT}/bloom_listings.json.tmp', f'{OUT}/bloom_listings.json')
    json.dump(dict(meta=meta, rows=rows), open(f'{OUT}/bloom_rows.json.tmp', 'w')); os.replace(f'{OUT}/bloom_rows.json.tmp', f'{OUT}/bloom_rows.json')
print('bloom rows', len(rows), 'stores', len(L))
