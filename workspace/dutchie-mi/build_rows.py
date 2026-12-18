#!/usr/bin/env python3
"""Dutchie menus (menus/<cName>.json, written by fetch.py) -> rows.json in the weedmaps-mi row format, for the Michigan brands.
Brand = Dutchie's brand field on the product (never guessed from the name), except untagged products whose name starts with the brand.
Sizes: one row per option (weight). Rec price; special price when lower."""
import json, os, re, glob, datetime, zoneinfo
HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE)
ET = zoneinfo.ZoneInfo('America/New_York')
TYPE = {'Flower': 'Flower', 'Pre-Rolls': 'Pre-roll', 'Concentrate': 'Concentrate', 'Vaporizers': 'Vape', 'Edible': 'Edible'}
BR = [('710 Labs', r'710\s*labs'), ('Fear of Boof', r'fear\s*of\s*boof'), ('STIIIZY', r'stiii?zy'), ('Muha Meds', r'\bmuha\b'), ('Super Dope', r'super\s*dope'),
      ('Bodega Boyz', r'(?:the\s+)?bodega\s*boyz'), ('Clout King', r'clout\s*king'), ('Monopoly Melts', r'monopo?ly\s*melts'), ('Flight', r'^flight(?:\s+sticks)?$'),
      ('Backpack Boyz', r'backpack\s*boyz'), ('Cookies', r'^cookies(?:\s+sf|\s+brand|\s+shop)?$'), ('Wyld', r'^wyld'), ('Covert', r'^covert'),
      ('Kiva', r'^kiva|^camino'), ('Lost Farm', r'lost\s*farm'), ('Peak Extracts', r'^peak\s*extracts?$')]
NAMESTART = [('Clout King', r'^clout\s*king\b'), ('Monopoly Melts', r'^monopo?ly\s*melts?\b'), ('Flight', r'^flight\s*(?:\||x\b|sticks\b)'), ('Backpack Boyz', r'^backpack\s*boyz\b'),
             ('Peak Extracts', r'^peak\s*extracts?\b'), ('Bodega Boyz', r'^(?:the\s+)?bodega\s*boyz\b'), ('710 Labs', r'^710\s*labs\b'), ('Fear of Boof', r'^fear\s*of\s*boof\b'),
             ('STIIIZY', r'^stiii?zy\b'), ('Muha Meds', r'^muha\b'), ('Super Dope', r'^super\s*dope\b'), ('Wyld', r'^wyld\b'), ('Covert', r'^covert(?:\s+cups)?\b'),
             ('Kiva', r'^(?:kiva|camino)\b'), ('Lost Farm', r'^lost\s*farm\b')]
BADSUB = {'shake-trim', 'infused-shake', 'pre-ground'}
def brand_of(p):
    b = (p.get('brand') or p.get('brandName') or '').strip()
    if b:
        for n, rx in BR:
            if re.search(rx, b, re.I): return n
        return None
    for n, rx in NAMESTART:
        if re.search(rx, p.get('Name') or '', re.I): return n
    return None
def sz_of(o, name, t):
    o = (o or '').strip()
    m = re.match(r'^(\d+)\s*/\s*(\d+)\s*oz$', o, re.I)      # Dutchie writes half ounces as '1/2oz'
    if m: return f'{float(m.group(1)) / float(m.group(2)) * 28:g}g'
    m = re.match(r'^([\d.]+)\s*(g|mg|oz)$', o, re.I)
    if m and t == 'Edible' and m.group(2).lower() != 'mg':
        mg = re.findall(r'(?<![\d.])(\d+(?:\.\d+)?)\s*mg\b', name or '', re.I)
        if mg: return f'{float(mg[-1]):g}mg'
    if m:
        v = float(m.group(1)); u = m.group(2).lower()
        if u == 'oz': return f'{v * 28:g}g'
        if u == 'mg' and t != 'Edible': return f'{v / 1000:g}g'
        return f'{v:g}{u}'
    if t == 'Edible':
        mg = re.findall(r'(?<![\d.])(\d+(?:\.\d+)?)\s*mg\b', name or '', re.I)
        if mg: return f'{float(mg[-1]):g}mg'
    m = re.findall(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(g|mg)\b', name or '', re.I)
    if m:
        v, u = m[-1]; v = float(v); u = u.lower()
        if u == 'mg' and t != 'Edible': return f'{v / 1000:g}g'
        return f'{v:g}{u}'
    return '—'
L = json.load(open('listings.json'))
rows = []; stores = {}; per = {}
for cn, st in L.items():
    fn = f'menus/{cn}.json'
    if not os.path.exists(fn) or not st.get('recDispensary'): continue
    try: m = json.load(open(fn))
    except Exception: continue
    loc = st.get('location') or {}
    stores[cn] = dict(name=st['name'].strip(), city=(loc.get('city') or '').strip(), street=loc.get('ln1') or '', zip=loc.get('zipcode') or '',
                      lon=(loc.get('geometry') or {}).get('coordinates', [None, None])[0], lat=(loc.get('geometry') or {}).get('coordinates', [None, None])[1],
                      fetched=datetime.datetime.fromtimestamp(os.path.getmtime(fn), ET).isoformat(), products=len(m))
    for p in m:
        t = TYPE.get(p.get('type') or '')
        if not t or (p.get('subcategory') or '') in BADSUB: continue
        b = brand_of(p)
        if b == 'Fear of Boof' and re.search(r'super\s*dope', p.get('Name') or '', re.I) and not re.search(r'fear\s*of\s*boof|\bfob\b', p.get('Name') or '', re.I):
            b = 'Super Dope'      # some stores file Super Dope under the Fear of Boof brand
        if not b: continue
        opts = p.get('Options') or [None]; rec = p.get('recPrices') or p.get('Prices') or []; spc = p.get('recSpecialPrices') or []
        for i, o in enumerate(opts):
            if i >= len(rec) or not rec[i]: continue
            base = float(rec[i]); sp = float(spc[i]) if i < len(spc) and spc[i] else None
            price = sp if sp and sp < base else base
            pc = round(100 * (1 - price / base)) if price < base else 0
            rows.append(dict(brand=b, n=p['Name'], t=t, sub=p.get('subcategory') or '', sz=sz_of(o, p['Name'], t), p=round(price, 2), w=base if pc else 0, pc=pc,
                             s=st['name'].strip(), c=(loc.get('city') or '').strip(), slug=cn, u=f"https://dutchie.com/dispensary/{cn}/product/{p.get('cName') or ''}", id=p.get('id')))
            per[b] = per.get(b, 0) + 1
meta = dict(checked=datetime.datetime.now(ET).strftime('%b %-d, %Y, %-I:%M %p ET'), stores_listed=len(L), stores_with_menu=len(stores), rows=len(rows), per_brand=per)
if os.path.exists('rows.json'):
    try: prev_n = len(json.load(open('rows.json')).get('rows') or [])
    except Exception: prev_n = 0
    if prev_n and len(rows) < 0.5 * prev_n:   # Dec 18, 2026: empty/short Dutchie fetch -> keep last good rows.json
        raise SystemExit(f'dutchie-mi: only {len(rows)} rows vs {prev_n} last good; previous rows.json kept')
tmp = 'rows.json.tmp'; json.dump(dict(meta=meta, stores=stores, rows=rows), open(tmp, 'w')); os.replace(tmp, 'rows.json')
print(json.dumps(meta))
