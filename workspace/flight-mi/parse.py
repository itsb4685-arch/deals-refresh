#!/usr/bin/env python3
import re, json, glob, os, html, datetime, zoneinfo
os.chdir(os.path.dirname(os.path.abspath(__file__)))
BRAND_HREF = 'data-jc-entity="brand" href="/brands/flight"'
rows = []; stores = {}; skipped_med = []
for f in sorted(glob.glob('raw/menus/*.html')):
    base = os.path.basename(f)[:-5]; slug = base.split('__p')[0]
    h = open(f, errors='ignore').read()
    m = re.search(r'"@type":"LocalBusiness","@id":"[^"]*","name":"([^"]*)".*?"addressLocality":"([^"]*)","addressRegion":"([^"]*)"', h)
    if not m: continue
    sname, city, reg = html.unescape(m.group(1)), m.group(2), m.group(3)
    if reg != 'MI': continue
    if '(Med)' in sname:
        skipped_med.append(sname); continue
    n = 0
    for c in h.split('<li class="flex min-w-0">')[1:]:
        if 'jc-u-pc-card' not in c or BRAND_HREF not in c: continue
        al = re.search(r'aria-label="([^"]*) - ([^"]*?) \$([\d,\.]+)"', c)
        href = re.search(r'href="(/dispensaries/[^"]+/menus/[^"]+)"', c)
        meta = re.search(r'data-jc-facts="">([^<]*)<', c)
        amt = re.search(r'jc-u-pc-amt">\$([\d,\.]+)<', c)
        was = re.search(r'jc-u-pc-was"><span class="sr-only">was </span>\$([\d,\.]+)<', c)
        nm = re.search(r'<h3 class="jc-u-pc-name">(.*?)</h3>', c, flags=re.S)
        if not (amt and nm and href): continue
        name = html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', nm.group(1)))).strip()
        name = re.sub(r'^Flight\s*x\s*Chewii\s*[-–|]?\s*', 'Chewii ', name); name = re.sub(r'^Flight\s*[-–|]?\s*', '', name)
        rows.append(dict(slug=slug, store=sname, city=city, name=name, cat=al.group(2) if al else 'Other',
                         meta=html.unescape(meta.group(1)) if meta else '',
                         price=float(amt.group(1).replace(',', '')), was=float(was.group(1).replace(',', '')) if was else None,
                         url='https://www.jointcommerce.com' + html.unescape(href.group(1))))
        n += 1
    if n: stores.setdefault(slug, dict(name=sname, city=city, n=0))['n'] += n
# dedupe
seen = set(); out = []
for r in rows:
    k = r['url']
    if k in seen: continue
    seen.add(k); out.append(r)
rows = out
def size(r):
    m = re.findall(r'(\d+(?:\.\d+)?)\s*(g|mg|oz)\b', r['meta'])
    if m:
        v, u = m[-1]; return v + u
    m = re.search(r'-(\d+)-(\d)g-\d+$', r['url'])
    if m: return f'{m.group(1)}.{m.group(2)}g'.replace('.0g', 'g')
    m = re.search(r'-(\d+)mg-\d+$', r['url'])
    if m: return m.group(1) + 'mg'
    return ''
def thc(meta):
    m = re.search(r'(\d+(?:\.\d+)?)% THC', meta); return m.group(1) + '%' if m else ''
for r in rows:
    r['size'] = size(r); r['thc'] = thc(r['meta'])
    r['pct'] = round((1 - r['price'] / r['was']) * 100) if r['was'] and r['was'] > r['price'] else 0
    if not (r['was'] and r['was'] > r['price']): r['was'] = None
    r['cat'] = {'Pre-Roll': 'Pre-roll', 'Edibles': 'Edible'}.get(r['cat'], r['cat'])
now = datetime.datetime.now(zoneinfo.ZoneInfo('America/New_York'))
meta = dict(checked=now.strftime('%b %-d, %Y, %-I:%M %p ET'), stores=len(stores), products=len(rows),
            on_sale=sum(1 for r in rows if r['was']), med_skipped=len(set(skipped_med)))
json.dump(dict(meta=meta, rows=rows), open('rows.json', 'w'))
from collections import Counter
print(meta); print(Counter(r['cat'] for r in rows))
