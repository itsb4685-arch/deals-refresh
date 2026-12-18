#!/usr/bin/env python3
"""Export /workspace/combined-mi/bot_data.json (+ addresses, coordinates) to the compact MI Deals app format.
Output: deals.json (compact). Read-only on the bot's files."""
import json, sys, os
SRC = os.environ.get('DEALS_DATA', '/workspace/combined-mi/bot_data.json')
ADDR = '/workspace/combined-mi/store_addresses.json'
DIST = '/workspace/combined-mi/store_distances.json'
out = sys.argv[1] if len(sys.argv) > 1 else 'deals.json'
d = json.load(open(SRC))
sys.path.insert(0, '/workspace/combined-mi')
import dedupe                                   # v1.7: same store + product + size = one listing
_w = dedupe.dedupe_tables(d); _g = dedupe.mark_global(d)
print('dedupe: dropped', _w, 'same-table duplicates;', _g, 'cross-table copies hidden from global lists')
addr = json.load(open(ADDR)); dist = json.load(open(DIST))
coords = dist.get('stores') or {}
types = list(d['types'])
stores = []
for st in d['stores']:
    keys = [st.get('key')] + list(st.get('keys') or [])
    lat = lon = None; street = None
    for k in keys:
        c = coords.get(k) if k else None
        if c and lat is None and c.get('lat') is not None: lat, lon = round(c['lat'], 6), round(c['lon'], 6)
        a = addr.get(k) if k else None
        if a and street is None and a.get('street'):
            street = f"{a['street']}, {a.get('city') or st['city']}, MI {a.get('zip') or ''}".strip()
    stores.append([st['name'], st['city'], st.get('minutes'), st.get('miles'), lat, lon, street])
brands = []; items = []
for bi, b in enumerate(d['brands']):
    brands.append({'id': b['id'], 'name': b['name'], 'tables': [t['title'] or '' for t in b['tables']], 'headline': b.get('headline', '')})
    for ti, t in enumerate(b['tables']):
        for r in t['rows']:
            tp = r['t']
            if tp not in types: types.append(tp)
            q = r.get('q')
            st = 1 if r.get('st') == 1 else (0 if r.get('st') == 0 else None)
            items.append([bi, ti, types.index(tp), r['n'], r['sz'], r['p'], r.get('w') or 0, r.get('pc') or 0, r['s'], r.get('u') or '',
                          q if q is not None else -1, st, r.get('sq'), 1 if r.get('dg') else 0])
qd = d.get('quality') or {}
o = {'v': 1, 'updated': d['updated'], 'generated': d['generated'], 'types': types, 'qgrades': qd.get('grades', []), 'qforms': qd.get('forms', []),
     'origin': dist.get('origin'), 'stores': stores, 'brands': brands, 'items': items}
json.dump(o, open(out, 'w'), separators=(',', ':'), ensure_ascii=False)
print(out, os.path.getsize(out), 'items', len(items), 'stores', len(stores), 'with addr', sum(1 for s in stores if s[6]), 'with coords', sum(1 for s in stores if s[4] is not None))
