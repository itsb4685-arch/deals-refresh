import re,json,glob,html,os
rows=[];stores={}
for f in sorted(glob.glob('stores/*.html')):
    h=open(f).read(); slug=os.path.basename(f)[:-5]
    info={}
    for s in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>',h,flags=re.S):
        try:d=json.loads(s)
        except: continue
        if d.get('@type')=='Store' and 'address' in d:
            info=dict(name=d['name'],city=d['address'].get('addressLocality'),street=d['address'].get('streetAddress'),phone=d.get('telephone'))
    if not info: stores[slug]=None; continue
    stores[slug]=info
    for sec in re.finditer(r'<h3[^>]*>([^<]*)</h3><ul>(.*?)</ul>',h,flags=re.S):
        fmt=html.unescape(sec.group(1))
        for li in re.finditer(r'<li><a href="([^"]+)">([^<]*)</a> &ndash; \$([\d,\.]+)</li>',sec.group(2)):
            url,name,price=li.groups()
            m=re.search(r'-(\d+)mg(?:-\d+)?/?$',url.rstrip('/'))
            mg=int(m.group(1)) if m else None
            rows.append(dict(store=info['name'],city=info['city'],slug=slug,fmt=fmt,name=html.unescape(name),price=float(price.replace(',','')),mg=mg,url=url))
json.dump(rows,open('rows.json','w'))
print(len(rows),len([s for s in stores.values() if s]),[k for k,v in stores.items() if not v])
fl=[r for r in rows if r['fmt']=='Flower' and r['mg']==14000]
fl.sort(key=lambda r:r['price'])
print(len(fl))
for r in fl[:25]: print(r['price'],r['store'],r['city'],r['name'])
from collections import Counter
print(Counter(r['fmt'] for r in rows).most_common(40))
