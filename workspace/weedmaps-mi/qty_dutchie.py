#!/usr/bin/env python3
"""Real per-variant stock counts from chains whose own website exposes a public Dutchie Plus relay (no sign-in, no captcha).
Currently: Joyology (joyology.com, relay https://headless-query-proxy.service-9b2.workers.dev/, the endpoint the site's own menu calls).
Only Joyology locations served headlessly by that site are covered (Lake Orion / Auburn Hills and Mt. Clemens Malow St as of Dec 11, 2026;
Joyology Monroe is now Trap Stars and is not on it). Counts are copied as published (Dutchie may cap the displayed value); nothing is estimated.
Output: qty.json {meta, rows:[{chain, retailer, street, zip, city, brand, name, category, option, price, special, quantity}]}
"""
import json, os, re, subprocess, time, datetime, zoneinfo

HERE = os.path.dirname(os.path.abspath(__file__))
ET = zoneinfo.ZoneInfo('America/New_York')
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36'
OURS = re.compile(r'^(710 labs|fear of boof|super ?dope|stiii?zy|bodega boyz|muha meds|clout king|monopoly melts?)\b', re.I)
CANON = {'710 labs': '710 Labs', 'fear of boof': 'Fear of Boof', 'super dope': 'Super Dope', 'superdope': 'Super Dope', 'stiiizy': 'STIIIZY', 'stiizy': 'STIIIZY',
         'bodega boyz': 'Bodega Boyz', 'muha meds': 'Muha Meds', 'clout king': 'Clout King', 'monopoly melts': 'Monopoly Melts', 'monopoly melt': 'Monopoly Melts'}
Q = ('query MenuQuery($retailerId: ID!, $offset: Int!, $limit: Int!) { menu(retailerId: $retailerId, pagination: {offset: $offset, limit: $limit}) '
     '{ productsCount products { id name brand { name } category subcategory variants { option priceRec specialPriceRec quantity } } } }')


def post(url, body, origin):
    r = subprocess.run(['curl', '-s', '-m', '40', '-A', UA, '-H', 'Content-Type: application/json', '-H', f'Origin: {origin}', '-H', f'Referer: {origin}/shop/',
                        '-d', json.dumps(body), '-w', '\n%{http_code}', url], capture_output=True, text=True)
    b, _, code = r.stdout.rpartition('\n')
    if code != '200': return None
    try: return json.loads(b)
    except ValueError: return None


def joyology():
    r = subprocess.run(['curl', '-sL', '-m', '40', '-A', UA, 'https://joyology.com/shop/'], capture_output=True, text=True).stdout
    api = re.search(r'"apiEndpoint":"([^"]+)"', r)
    api = api.group(1).replace('\\/', '/') if api else 'https://headless-query-proxy.service-9b2.workers.dev/'
    rets = re.findall(r'"retailers":\{|"([0-9a-f-]{36})":\{"niceName":"([^"]+)","menuSlug":"[^"]*","address":"([^"]+)"', r)
    rets = [x for x in rets if x and x[0]]
    out = []
    for rid, nice, addr in rets:
        m = re.match(r'(.+?),\s*([^,]+),\s*MI\s*(\d{5})', addr)
        street, city, zipc = (m.group(1), m.group(2), m.group(3)) if m else (addr, '', '')
        off, n = 0, None
        while n is None or off < n:
            d = post(api, dict(operationName='MenuQuery', query=Q, variables=dict(retailerId=rid, offset=off, limit=100)), 'https://joyology.com')
            if not d or not (d.get('data') or {}).get('menu'): print('joyology relay failed for', nice); break
            mm = d['data']['menu']; n = mm['productsCount']
            for p in mm['products']:
                bn = (p.get('brand') or {}).get('name') or ''
                mb = OURS.match(bn) or OURS.match(p['name'])
                if not mb: continue
                brand = CANON.get(re.sub(r'\s+', ' ', mb.group(1).lower()), mb.group(1))
                for v in p.get('variants') or []:
                    if v.get('quantity') is None: continue
                    out.append(dict(chain='Joyology', retailer=nice, street=street, zip=zipc, city=city, brand=brand, name=p['name'], category=p.get('category'),
                                    sub=p.get('subcategory'), option=v.get('option'), price=v.get('priceRec'), special=v.get('specialPriceRec'), quantity=int(v['quantity'])))
            off += 100; time.sleep(0.6)
    return out


def main():
    t0 = time.time(); rows = joyology()
    json.dump(dict(meta=dict(checked=datetime.datetime.now(ET).strftime('%b %-d, %Y, %-I:%M %p ET'), rows=len(rows), seconds=round(time.time() - t0),
                             sources=['Joyology Dutchie relay']), rows=rows), open(f'{HERE}/qty.json.tmp', 'w'), indent=0)
    os.replace(f'{HERE}/qty.json.tmp', f'{HERE}/qty.json')
    print('qty rows', len(rows), 'in', round(time.time() - t0), 's', sorted({(r['retailer'], r['brand']) for r in rows}))


if __name__ == '__main__': main()
