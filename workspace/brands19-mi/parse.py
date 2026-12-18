#!/usr/bin/env python3
"""raw menus -> rows.json. Brand = the JointCommerce brand link on each product card (never the product name), so strains like
"Girl Scout Cookies" from other brands never match. JC brand slug -> our brand:
  cookies-shop/cookies-brand/cookies -> Cookies; peak-extracts -> Peak Extracts; covert-cups/covert-extracts/covert -> Covert;
  kiva/kiva-confections/camino -> Kiva (Camino is Kiva's line); lost-farm/lost-farms -> Lost Farm; wyld -> Wyld."""
import re, json, glob, os, html, datetime, zoneinfo
os.chdir(os.path.dirname(os.path.abspath(__file__)))
MAP = {'cookies-shop': 'cookies', 'cookies-brand': 'cookies', 'cookies': 'cookies', 'peak-extracts': 'peak-extracts',
       'covert-cups': 'covert', 'covert-extracts': 'covert', 'covert': 'covert', 'kiva': 'kiva', 'kiva-confections': 'kiva', 'camino': 'kiva',
       'lost-farm': 'lost-farm', 'lost-farms': 'lost-farm', 'wyld': 'wyld'}
PREFIX = {'cookies': r'Cookies(?:\s+Shop)?', 'peak-extracts': r'Peak\s+Extracts?', 'covert': r'Covert(?:\s+Cups)?', 'kiva': r'Kiva(?:\s+Confections)?',
          'lost-farm': r'Lost\s+Farms?', 'wyld': r'Wyld'}
import time
CACHE = 'store_cache.json'; TTL = 36 * 3600       # a store whose JointCommerce menu is down right now keeps its last good rows for up to 36 h
cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
SEED = os.environ.get('SEED_DIR')                 # optional: extra raw dir (older fetch) used only to seed the cache for stores empty right now
def parse_dir(d):
    rows = []; skipped = []
    for f in sorted(glob.glob(d + '/menus/*.html')):
        rows_f, sk = parse_file(f); rows += rows_f; skipped += sk
    return rows, skipped
def parse_file(f):
    rows = []; skipped_med = []
    slug = os.path.basename(f)[:-5].split('__p')[0]
    h = open(f, errors='ignore').read()
    m = re.search(r'"@type":"LocalBusiness","@id":"[^"]*","name":"([^"]*)".*?"addressLocality":"([^"]*)","addressRegion":"([^"]*)"', h)
    if not m: return rows, skipped_med
    sname, city, reg = html.unescape(m.group(1)), m.group(2), m.group(3)
    if reg != 'MI': return rows, skipped_med
    if '(Med)' in sname: skipped_med.append(sname); return rows, skipped_med
    for c in h.split('<li class="flex min-w-0">')[1:]:
        if 'jc-u-pc-card' not in c: continue
        bm = re.search(r'data-jc-entity="brand" href="/brands/([a-z0-9-]+)"', c)
        b = MAP.get(bm.group(1)) if bm else None
        if not b: continue
        al = re.search(r'aria-label="([^"]*) - ([^"]*?) \$([\d,\.]+)"', c)
        href = re.search(r'href="(/dispensaries/[^"]+/menus/[^"]+)"', c)
        meta = re.search(r'data-jc-facts="">([^<]*)<', c)
        amt = re.search(r'jc-u-pc-amt">\$([\d,\.]+)<', c)
        was = re.search(r'jc-u-pc-was"><span class="sr-only">was </span>\$([\d,\.]+)<', c)
        nm = re.search(r'<h3 class="jc-u-pc-name">(.*?)</h3>', c, flags=re.S)
        if not (amt and nm and href): continue
        name = html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', nm.group(1)))).strip()
        name = re.sub(r'^' + PREFIX[b] + r'\s*[-–|:]?\s+', '', name, flags=re.I) or name
        rows.append(dict(brand=b, jcb=bm.group(1), slug=slug, store=sname, city=city, name=name, cat=al.group(2) if al else 'Other',
                         meta=html.unescape(meta.group(1)) if meta else '',
                         price=float(amt.group(1).replace(',', '')), was=float(was.group(1).replace(',', '')) if was else None,
                         url='https://www.jointcommerce.com' + html.unescape(href.group(1))))
    return rows, skipped_med
rows, skipped_med = parse_dir('raw')
now_ts = time.time(); have = {r['slug'] for r in rows}
alive = {os.path.basename(f)[:-5].split('__p')[0] for f in glob.glob('raw/menus/*.html') if 'jc-u-pc-card' in open(f, errors='ignore').read()}    # stores whose menu answered with products now
for sl in have: cache[sl] = dict(ts=now_ts, rows=[r for r in rows if r['slug'] == sl])
if SEED and os.path.isdir(SEED):
    for r in parse_dir(SEED)[0]:
        if r['slug'] not in alive and '__seed__' + r['slug'] not in cache and r['slug'] not in cache: cache.setdefault('__seed__' + r['slug'], dict(ts=now_ts, rows=[]))['rows'].append(r)
revived = 0
for k, v in list(cache.items()):
    sl = k.replace('__seed__', '')
    if sl in have or sl in alive or now_ts - v['ts'] > TTL: continue
    rows += v['rows']; revived += 1
print('stores revived from the last good fetch (menu down on JointCommerce right now):', revived)
json.dump(cache, open(CACHE, 'w'))
seen = set(); out = []
for r in rows:
    if r['url'] in seen: continue
    seen.add(r['url']); out.append(r)
rows = out
def size(r):
    m = re.findall(r'(\d+(?:\.\d+)?)\s*(g|mg|oz)\b', r['meta'])
    if m:
        v, u = m[-1]; return v + u
    m = re.search(r'-(\d+)-(\d)g-\d+$', r['url'])
    if m: return f'{m.group(1)}.{m.group(2)}g'.replace('.0g', 'g')
    m = re.search(r'-(\d+(?:-\d+)?)(mg|g)-\d+$', r['url'])
    if m: return m.group(1).replace('-', '.') + m.group(2)
    m = re.search(r'(\d+(?:\.\d+)?)\s*(mg|g)\b', r['name'])
    if m: return m.group(1) + m.group(2)
    return ''
def thc(meta):
    m = re.search(r'(\d+(?:\.\d+)?)% THC', meta); return m.group(1) + '%' if m else ''
for r in rows:
    r['size'] = size(r); r['thc'] = thc(r['meta'])
    r['pct'] = round((1 - r['price'] / r['was']) * 100) if r['was'] and r['was'] > r['price'] else 0
    if not (r['was'] and r['was'] > r['price']): r['was'] = None
    r['cat'] = {'Pre-Roll': 'Pre-roll', 'Edibles': 'Edible'}.get(r['cat'], r['cat'])
now = datetime.datetime.now(zoneinfo.ZoneInfo('America/New_York'))
meta = dict(checked=now.strftime('%b %-d, %Y, %-I:%M %p ET'), products=len(rows), med_skipped=len(set(skipped_med)),
            per_brand={b: dict(stores=len({r['slug'] for r in rows if r['brand'] == b}), products=sum(1 for r in rows if r['brand'] == b)) for b in sorted({r['brand'] for r in rows})})
json.dump(dict(meta=meta, rows=rows), open('rows.json', 'w'))
from collections import Counter
print(meta); print(Counter((r['brand'], r['cat']) for r in rows)); print(Counter(r['jcb'] for r in rows))
