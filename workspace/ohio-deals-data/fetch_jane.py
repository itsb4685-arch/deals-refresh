#!/usr/bin/env python3
"""Ohio Deals: Jane (iHeartJane) step. Ohio adult-use Jane stores (stores-production index, recreational=true) and their full menus from the
public Algolia search the Jane embed widget uses (search.iheartjane.com; app id + search-only key are published in the embed page config).
Uses curl_cffi (venv .venv-cffi). Cache raw/jane/<id>.json (< MAX_AGE h). Output raw/jane_listings.json, raw/jane_rows.json (wm_rows format)."""
import json, os, time, argparse, re
from curl_cffi import requests as cr
HERE = os.path.dirname(os.path.abspath(__file__)); RAW = f'{HERE}/raw/jane'; os.makedirs(RAW, exist_ok=True)
S = cr.Session(impersonate='chrome')
def keys():
    try:
        h = S.get('https://www.iheartjane.com/embed/stores/6011/menu', timeout=30).text
        a = re.search(r'algoliaAppId["\']?\s*[:=]\s*["\']([A-Za-z0-9]+)', h).group(1); k = re.search(r'algoliaApiKey["\']?\s*[:=]\s*["\']([A-Za-z0-9]+)', h).group(1); return a, k
    except Exception: return 'VFM4X0N23A', 'edc5435c65d771cecbd98bbd488aa8d3'
APP, KEY = keys()
H = {'X-Algolia-Application-Id': APP, 'X-Algolia-API-Key': KEY, 'Content-Type': 'application/json', 'Origin': 'https://www.iheartjane.com', 'Referer': 'https://www.iheartjane.com/'}
def q(idx, p, tries=4):
    for a in range(tries):
        try:
            r = S.post(f'https://search.iheartjane.com/1/indexes/{idx}/query', headers=H, data=json.dumps({'params': p}), timeout=40)
            if r.status_code == 200: return r.json()
        except Exception: pass
        time.sleep(2 * (a + 1))
    return None
TYPE = {'flower': 'Flower', 'pre-roll': 'Pre-roll', 'extract': 'Concentrate', 'vape': 'Vape', 'edible': 'Edible'}
W = [('half_gram', '0.5g'), ('gram', '1g'), ('two_gram', '2g'), ('eighth_ounce', '3.5g'), ('quarter_ounce', '7g'), ('half_ounce', '14g'), ('ounce', '28g'), ('each', '')]
def menu(sid):
    out, pg = [], 0
    while True:
        d = q('menu-products-production', f'filters=store_id%3D{sid}&hitsPerPage=1000&page={pg}')
        if d is None: return None
        out += d['hits']; pg += 1
        if pg >= d.get('nbPages', 1) or pg > 20: break
    return out
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--max-age-h', type=float, default=6); a = ap.parse_args(); t0 = time.time()
    lf = f'{HERE}/raw/jane_listings.json'; st = []; pg = 0
    while True:
        d = q('stores-production', f'hitsPerPage=200&page={pg}&filters=state%3AOhio')
        if d is None: st = None; break
        st += d['hits']; pg += 1
        if pg >= d.get('nbPages', 1): break
    if not st: print('jane store list failed, keeping previous'); st = json.load(open(lf)) if os.path.exists(lf) else []
    st = [s for s in st if s.get('recreational')]
    json.dump(st, open(lf, 'w')); print(len(st), 'Ohio adult-use Jane stores', flush=True)
    rows = []; status = {}
    for s in st:
        sid = s.get('id') or s['objectID']; fn = f'{RAW}/{sid}.json'
        if os.path.exists(fn) and time.time() - os.path.getmtime(fn) < a.max_age_h * 3600: m, how = json.load(open(fn)), 'cached'
        else:
            m = menu(sid); how = 'ok'
            if m is None: m, how = (json.load(open(fn)) if os.path.exists(fn) else []), 'fail(kept old)'
            else: json.dump(m, open(fn + '.tmp', 'w')); os.replace(fn + '.tmp', fn)
        k = 0
        for h in m:
            t = TYPE.get(h.get('kind'))
            if not t: continue
            for w, sz in W:
                base = h.get('price_' + w)
                if not base: continue
                base = float(base); dp = h.get('discounted_price_' + w); price = float(dp) if dp and float(dp) < base else base
                pc = round(100 * (1 - price / base)) if price < base else 0
                if w == 'each' and h.get('net_weight_grams'): sz = f"{h['net_weight_grams']:g}g"
                rows.append(dict(n=h.get('name') or '', t=t, sub=h.get('kind_subtype') or '', sz=sz, p=round(price, 2), w=base if pc else 0, pc=pc, s=s['name'], c=s.get('city'),
                                 u=f"https://www.iheartjane.com/stores/{sid}/{s.get('url_slug', '')}/products/{h.get('product_id')}/{h.get('url_slug', '')}", brand=h.get('brand'), bslug=None, key=f'j:{sid}', id=h.get('product_id'))); k += 1
        status[str(sid)] = dict(name=s['name'], status=how, products=len(m), rows=k); print(sid, s['name'], how, len(m), k, round(time.time() - t0), flush=True)
    json.dump(dict(generated=time.strftime('%Y-%m-%dT%H:%M:%S%z'), rows=rows, status=status), open(f'{HERE}/raw/jane_rows.json.tmp', 'w')); os.replace(f'{HERE}/raw/jane_rows.json.tmp', f'{HERE}/raw/jane_rows.json')
    print('rows', len(rows), 'in', round(time.time() - t0), 's')
if __name__ == '__main__': main()
