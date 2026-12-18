#!/usr/bin/env python3
"""Discover Michigan stores carrying Monopoly Melts on JointCommerce and download each store's ?brand=monopoly-melts menu."""
import re, os, glob, subprocess, json, time, concurrent.futures as cf
BRAND = 'monopoly-melts'
BASE = 'https://www.jointcommerce.com'
UA = 'Mozilla/5.0'
os.chdir(os.path.dirname(os.path.abspath(__file__)))
for d in ('raw/brand', 'raw/state', 'raw/menus'):
    os.makedirs(d, exist_ok=True)
    for f in glob.glob(d + '/*.html'): os.remove(f)

def get(url, out, retries=3, timeout=45):
    for i in range(retries):
        r = subprocess.run(['curl', '-sL', '-m', str(timeout), '-A', UA, '-o', out, '-w', '%{http_code}', url], capture_output=True, text=True)
        if r.stdout.strip() == '200': return True
        if r.stdout.strip() == '404': return False
        time.sleep(1.5 * (i + 1))
    return False

SLUG = re.compile(r'"url":"https://www\.jointcommerce\.com/dispensaries/([a-z0-9\-]+)"')
def slugs(path):
    return set(SLUG.findall(open(path, errors='ignore').read()))

# 1) brand pages (all + categories) for Michigan
cats = ['', '/flower', '/concentrates', '/vapes', '/pre-rolls', '/edibles', '/gummies']
for c in cats:
    get(f'{BASE}/brands/{BRAND}{c}/michigan', f'raw/brand/mi{c.replace("/", "_")}.html')
# 2) brand city pages for every Michigan city (only exist where >=3 stores carry the brand)
get(f'{BASE}/dispensaries/state/michigan', 'raw/state/_michigan.html')
cities = sorted(set(re.findall(r'href="/dispensaries/state/michigan/([a-z0-9\-]+)"', open('raw/state/_michigan.html').read())))
def city(c):
    get(f'{BASE}/brands/{BRAND}/michigan/{c}', f'raw/brand/city_{c}.html')
    get(f'{BASE}/dispensaries/state/michigan/{c}', f'raw/state/{c}.html')
with cf.ThreadPoolExecutor(10) as ex: list(ex.map(city, cities))
brand_slugs, all_slugs = set(), set()
for f in glob.glob('raw/brand/*.html'):
    if os.path.exists(f): brand_slugs |= slugs(f)
for f in glob.glob('raw/state/*.html'): all_slugs |= slugs(f)
cand = sorted(brand_slugs | all_slugs)
open('slugs.txt', 'w').write('\n'.join(cand))
print(f'cities={len(cities)} brand-listed stores={len(brand_slugs)} all MI store slugs seen={len(cand)}')

# 3) fetch each store's brand-filtered menu (page 2.. when 100+ cards)
def menu(s):
    out = f'raw/menus/{s}.html'
    if not get(f'{BASE}/dispensaries/{s}/menu?brand={BRAND}', out): return
    h = open(out, errors='ignore').read()
    n = h.count('jc-u-pc-card')
    p = 2
    while n >= 100 * (p - 1) and p <= 6 and re.search(r'Showing \d+ to \d+ of', h):
        m = re.search(r'Showing \d+ to (\d+) of (\d+)', h)
        if m and int(m.group(1)) >= int(m.group(2)): break
        o = f'raw/menus/{s}__p{p}.html'
        if not get(f'{BASE}/dispensaries/{s}/menu?brand={BRAND}&page={p}', o): break
        h = open(o, errors='ignore').read(); n = h.count('jc-u-pc-card'); p += 1
# v1.14 (Dec 13, 2026): JointCommerce menus now need a WAF JS challenge (curl gets no menu), and JointCommerce is only a fallback next to Weedmaps.
# Menus come via headless Chrome (/workspace/jc-chrome/jc_chrome.py) for stores listed for the brand + stores that had it last run; hard time budget.
import sys; from collections import Counter
sys.path.insert(0, '/workspace/jc-chrome'); from jc_chrome import fetch_many
try: prev = {r['slug'] for r in json.load(open('rows.json'))['rows']}
except Exception: prev = set()
want = sorted(brand_slugs | prev)
st = fetch_many([(f'{BASE}/dispensaries/{s}/menu?brand={BRAND}', f'raw/menus/{s}.html') for s in want], int(os.environ.get('JC_BUDGET_S', '300')))
more = []
for s in want:
    out = f'raw/menus/{s}.html'
    if not os.path.exists(out): continue
    m = re.search(r'Showing \d+ to (\d+) of (\d+)', open(out, errors='ignore').read())
    if m and int(m.group(1)) < int(m.group(2)):
        more += [(f'{BASE}/dispensaries/{s}/menu?brand={BRAND}&page={p}', f'raw/menus/{s}__p{p}.html') for p in range(2, min(6, -(-int(m.group(2)) // 100)) + 1)]
if more: fetch_many(more, 120)
print('JointCommerce (Chrome) menus:', len(want), 'stores asked', dict(Counter(st.values())))
if len([s for s in want if os.path.exists(f'raw/menus/{s}.html')]) < 0.5 * max(1, len(prev)):
    raise SystemExit('too few JointCommerce menus fetched; previous rows.json kept')
print('menus fetched', len(glob.glob('raw/menus/*.html')))
