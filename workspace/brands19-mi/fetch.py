#!/usr/bin/env python3
"""Michigan stores on JointCommerce -> each store's brand-filtered menu for the six brands added in v1.9:
Cookies, Peak Extracts, Covert (Covert Cups), Kiva (Kiva Confections + Camino), Wyld, Lost Farm.
One request per store: ?brand=a,b,c (comma list works on JointCommerce). Modeled on ../flight-mi/fetch.py."""
import re, os, glob, subprocess, time, concurrent.futures as cf
BRANDS = 'wyld,lost-farm,camino,kiva-confections,peak-extracts,cookies-shop,covert-cups'   # 7 slugs: a 13-slug list makes JointCommerce silently drop most brands
BASE = 'https://www.jointcommerce.com'
UA = 'Mozilla/5.0'
os.chdir(os.path.dirname(os.path.abspath(__file__)))
RESUME = os.environ.get('RESUME') == '1'
for d in ('raw/state', 'raw/menus'):
    os.makedirs(d, exist_ok=True)
    if not RESUME:
        for f in glob.glob(d + '/*.html'): os.remove(f)

def get(url, out, retries=3, timeout=45):
    for i in range(retries):
        r = subprocess.run(['curl', '-sL', '-m', str(timeout), '-A', UA, '-o', out, '-w', '%{http_code}', url], capture_output=True, text=True)
        if r.stdout.strip() == '200': return True
        if r.stdout.strip() == '404': return False
        time.sleep(1.5 * (i + 1))
    return False

SLUG = re.compile(r'"url":"https://www\.jointcommerce\.com/dispensaries/([a-z0-9\-]+)"')
get(f'{BASE}/dispensaries/state/michigan', 'raw/state/_michigan.html')
cities = sorted(set(re.findall(r'href="/dispensaries/state/michigan/([a-z0-9\-]+)"', open('raw/state/_michigan.html').read())))
def city(c): get(f'{BASE}/dispensaries/state/michigan/{c}', f'raw/state/{c}.html')
if not RESUME:
    with cf.ThreadPoolExecutor(10) as ex: list(ex.map(city, cities))
cand = set()
for f in glob.glob('raw/state/*.html'): cand |= set(SLUG.findall(open(f, errors='ignore').read()))
cand = sorted(cand)
open('slugs.txt', 'w').write('\n'.join(cand))
print(f'cities={len(cities)} MI store slugs={len(cand)}')

FAILED = set(); UNLISTED = set()
def menu(s):
    out = f'raw/menus/{s}.html'
    if not (os.path.exists(out) and os.path.getsize(out) > 1000):
        if not get(f'{BASE}/dispensaries/{s}/menu?brand={BRANDS}', out, retries=5, timeout=60): FAILED.add(s); return
    h = open(out, errors='ignore').read()
    for _try in range(3):     # JointCommerce sometimes answers "This store's menu isn't listed on JointCommerce right now" for a moment: ask again
        if "menu isn't listed on JointCommerce right now" not in h and 'No menu items available' not in h: break
        time.sleep(4 * (_try + 1)); get(f'{BASE}/dispensaries/{s}/menu?brand={BRANDS}', out, retries=3, timeout=60); h = open(out, errors='ignore').read()
    if 'No menu items available' in h: UNLISTED.add(s)
    m = re.search(r'Showing (\d+) to (\d+) of (\d+)', h)      # JointCommerce pages hold 20 cards when a store has more than that
    if not m: return
    per = max(1, int(m.group(2)) - int(m.group(1)) + 1); pages = min(40, -(-int(m.group(3)) // per))
    for p in range(2, pages + 1):
        o = f'raw/menus/{s}__p{p}.html'
        if os.path.exists(o) and os.path.getsize(o) > 1000: continue
        if not get(f'{BASE}/dispensaries/{s}/menu?brand={BRANDS}&page={p}', o, retries=5, timeout=60): FAILED.add(s)
# up to 3 sweeps: a sweep only re-fetches what is missing (files already on disk are kept)
for sweep in range(3):
    FAILED.clear()
    with cf.ThreadPoolExecutor(16) as ex: list(ex.map(menu, cand))
    print(f'sweep {sweep + 1}: {len(FAILED)} stores still incomplete, {len(UNLISTED)} stores with no menu on JointCommerce right now')
    if not FAILED: break
print('menus fetched', len(glob.glob('raw/menus/*.html')))
