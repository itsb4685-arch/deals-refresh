#!/usr/bin/env python3
"""Ohio Deals: JointCommerce step (v1.3). JointCommerce sits behind an AWS WAF JS challenge, so this drives headless Chrome (playwright,
/usr/bin/google-chrome): warm-up on the Ohio state page (gets the WAF token), then same-origin fetch() of each Ohio store's server-rendered
menu filtered to one of our brands (?brand=<slug>), parsed from the product cards. Medical-only store pages (-med / "(Med)") are skipped.
Output raw/jc_rows.json (wm_rows format) + raw/jc_listings.json; on failure the previous files are kept."""
import json, os, re, time, html
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
BR = ['klutch', 'woodward', 'riviera-creek', 'ancient-roots', 'galenas', 'hundred-percent-labs', 'wellspring-fields', 'josh-d', 'josh-d-farms', 'neighborgoods', 'firelands-scientific', 'wondergrove', 'hillfire']
TYPE = {'flower': 'Flower', 'pre-roll': 'Pre-roll', 'pre-rolls': 'Pre-roll', 'vape': 'Vape', 'vapes': 'Vape', 'concentrate': 'Concentrate', 'concentrates': 'Concentrate', 'edible': 'Edible', 'edibles': 'Edible'}
FETCH = "async (us)=>Promise.all(us.map(async u=>{try{const r=await fetch(u,{credentials:'include'});return [u,r.status,await r.text()]}catch(e){return [u,0,'']}}))"
def cards(h, slug, store, city):
    out = []
    for c in h.split('data-jc-card=""')[1:]:
        c = c.split('</li>')[0]
        al = re.search(r'aria-label="([^"]*) - ([^"$]*?) \$[\d,.]+"', c); href = re.search(r'href="(/dispensaries/[^"]+/menus/[^"]+)"', c)
        br = re.search(r'data-jc-entity="brand"[^>]*>([^<]*)<', c); facts = re.search(r'data-jc-facts=""[^>]*>(.*?)</p>', c, re.S)
        pr = re.search(r'data-jc-price=""[^>]*>(.*?)</span></span>', c + '</span></span>', re.S)
        if not (al and href and pr): continue
        amts = [float(x.replace(',', '')) for x in re.findall(r'\$([\d,]+\.?\d*)', pr.group(1))]
        if not amts: continue
        p = min(amts); w = max(amts) if len(amts) > 1 and max(amts) > p else 0
        t = TYPE.get(html.unescape(al.group(2)).strip().lower())
        if not t: continue
        f = re.sub(r'<[^>]+>', ' ', facts.group(1)) if facts else ''
        m = re.findall(r'(\d+(?:\.\d+)?)\s*(g|mg|oz)\b', f); sz = (m[-1][0] + m[-1][1]) if m else ''
        if sz.endswith('oz'): sz = f'{float(sz[:-2]) * 28:g}g'
        out.append(dict(n=html.unescape(al.group(1)).strip(), t=t, sub='', sz=sz, p=p, w=w, pc=round(100 * (1 - p / w)) if w else 0, s=store, c=city,
                        u='https://www.jointcommerce.com' + html.unescape(href.group(1)), brand=html.unescape(br.group(1)) if br else None, bslug=None, key='jc:' + slug,
                        id=re.search(r'data-jc-item="([^"]+)"', c).group(1) if 'data-jc-item' in c else None))
    return out
def geocode(L):
    """US Census one-line geocoder, cached in raw/jc_geo.json (JointCommerce pages carry no coordinates)."""
    import subprocess, urllib.parse
    gf = f'{HERE}/raw/jc_geo.json'; g = json.load(open(gf)) if os.path.exists(gf) else {}
    for k, v in L.items():
        a = f"{v.get('address')}, {v.get('city')}, OH {v.get('zip_code') or ''}"
        if a not in g:
            try:
                d = json.loads(subprocess.run(['curl', '-s', '-m', '30', 'https://geocoding.geo.census.gov/geocoder/locations/onelineaddress?benchmark=Public_AR_Current&format=json&address=' + urllib.parse.quote(a)], capture_output=True, text=True).stdout)
                m = d['result']['addressMatches']; g[a] = [m[0]['coordinates']['y'], m[0]['coordinates']['x']] if m else None
            except Exception: g[a] = None
        if not g.get(a):   # fallback: OpenStreetMap Nominatim (1 req/s policy)
            try:
                time.sleep(1.1)
                d = json.loads(subprocess.run(['curl', '-s', '-m', '30', '-A', 'OhioDeals/1.3 (peonyreed96@mail.grokbot.com)', 'https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=us&q=' + urllib.parse.quote(a)], capture_output=True, text=True).stdout)
                if d: g[a] = [float(d[0]['lat']), float(d[0]['lon'])]
            except Exception: pass
        if not g.get(a):   # last resort: town centre (county + tax stay right; drive time approximate)
            try:
                time.sleep(1.1)
                d = json.loads(subprocess.run(['curl', '-s', '-m', '30', '-A', 'OhioDeals/1.3 (peonyreed96@mail.grokbot.com)', 'https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=us&q=' + urllib.parse.quote(f"{v.get('city')}, Ohio {v.get('zip_code') or ''}")], capture_output=True, text=True).stdout)
                if d: g[a] = [float(d[0]['lat']), float(d[0]['lon'])]
            except Exception: pass
        if g.get(a): v['latitude'], v['longitude'] = g[a]
    json.dump(g, open(gf, 'w'))
def main():
    t0 = time.time(); rows = []; L = {}; st = {}
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox', '--disable-blink-features=AutomationControlled'], headless=True)
        ctx = b.new_context(user_agent='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36')
        ctx.add_init_script("Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")
        p = ctx.new_page()
        for a in range(3):
            p.goto('https://www.jointcommerce.com/dispensaries/state/ohio', wait_until='domcontentloaded', timeout=60000); time.sleep(6 + 4 * a)
            slugs = sorted(set(re.findall(r'/dispensaries/([a-z0-9\-]+)"', p.content())) - {'state'})
            if len(slugs) > 10: break
        slugs = [s for s in slugs if not s.endswith('-med') and 'doctor' not in s]
        only = [x for x in os.environ.get('JC_ONLY', '').split(',') if x]   # v1.3.1: fallback stores only (no Weedmaps/Dutchie/Jane menu)
        if only: slugs = [s for s in slugs if s in only] or only
        print(len(slugs), 'Ohio JointCommerce stores', flush=True)
        for s in slugs:
            us = [f'/dispensaries/{s}/menu?brand={x}' for x in BR]; n = 0
            res = []
            for i in range(0, len(us), 7): res += p.evaluate(FETCH, us[i:i + 7])
            store = city = None
            for u, code, h in res:
                if code != 200: continue
                if store is None:
                    m = re.search(r'"@type":"LocalBusiness"(.{0,900})', h)
                    if m:
                        g = lambda k: (re.search('"' + k + '":"([^"]*)"', m.group(1)) or [None, None])[1]
                        store, city = html.unescape(g('name') or s), g('addressLocality')
                        L['jc:' + s] = dict(name=store, address=g('streetAddress'), city=city, zip_code=g('postalCode'), state=g('addressRegion'))
                if store is None or '(med)' in (store or '').lower(): continue
                r = cards(h, s, store, city); rows += r; n += len(r)
            st[s] = dict(name=store, rows=n, ok=sum(1 for _, c, _ in res if c == 200), of=len(res)); print(s, store, n, st[s]['ok'], '/', len(res), round(time.time() - t0), flush=True)
        b.close()
    if not rows: print('no JointCommerce rows; keeping previous files'); return
    geocode(L)
    seen = set(); rows = [r for r in rows if not ((r['key'], r['u']) in seen or seen.add((r['key'], r['u'])))]
    json.dump(list(L.values()) and [dict(v, key=k) for k, v in L.items()], open(f'{HERE}/raw/jc_listings.json.tmp', 'w')); os.replace(f'{HERE}/raw/jc_listings.json.tmp', f'{HERE}/raw/jc_listings.json')
    json.dump(dict(generated=time.strftime('%Y-%m-%dT%H:%M:%S%z'), rows=rows, status=st), open(f'{HERE}/raw/jc_rows.json.tmp', 'w')); os.replace(f'{HERE}/raw/jc_rows.json.tmp', f'{HERE}/raw/jc_rows.json')
    print('rows', len(rows), 'in', round(time.time() - t0), 's')
if __name__ == '__main__': main()
