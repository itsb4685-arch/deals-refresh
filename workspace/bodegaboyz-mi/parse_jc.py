import re,json,glob,os,html
rows=[];stores={}
for f in sorted(glob.glob('jcs/*.html')):
    slug=os.path.basename(f)[:-5]; h=open(f).read(); slug=slug.replace('__p2','')
    m=re.search(r'"@type":"LocalBusiness","@id":"[^"]*","name":"([^"]*)".*?"addressLocality":"([^"]*)","addressRegion":"([^"]*)"',h)
    if not m: print('nostore',slug); continue
    sname,city,reg=html.unescape(m.group(1)),m.group(2),m.group(3)
    mc=re.search(r'data-jc-menu-showing[^>]*>([^<]*)<',h)
    if '__p2' in f:
        pass
    else: stores[slug]=dict(name=sname,city=city,region=reg,showing=mc.group(1) if mc else None)
    for c in h.split('<li class="flex min-w-0">')[1:]:
        if 'jc-u-pc-card' not in c: continue
        if 'data-jc-entity="brand" href="/brands/bodega-boyz"' not in c: continue
        al=re.search(r'aria-label="([^"]*) - ([^"]*?) \$([\d,\.]+)"',c)
        href=re.search(r'class="jc-u-pc-well"[^>]*href="([^"]+)"',c) or re.search(r'href="(/dispensaries/[^"]+/menus/[^"]+)"',c)
        meta=re.search(r'data-jc-facts="">([^<]*)<',c)
        amt=re.search(r'jc-u-pc-amt">\$([\d,\.]+)<',c)
        was=re.search(r'jc-u-pc-was"><span class="sr-only">was </span>\$([\d,\.]+)<',c)
        name=re.sub(r'<[^>]+>','',re.search(r'<h3 class="jc-u-pc-name">(.*?)</h3>',c,flags=re.S).group(1))
        rows.append(dict(page2='__p2' in f,slug=slug,store=sname,city=city,region=reg,name=html.unescape(re.sub(r'\s+',' ',name)).strip(),cat=al.group(2) if al else None,meta=html.unescape(meta.group(1)) if meta else '',price=float(amt.group(1).replace(',','')) if amt else None,was=float(was.group(1).replace(',','')) if was else None,url='https://www.jointcommerce.com'+html.unescape(href.group(1)) if href else None))
json.dump(rows,open('jcrows.json','w'));json.dump(stores,open('jcstores.json','w'))
print(len(stores),len(rows))
from collections import Counter
print(Counter(s['region'] for s in stores.values()))
print(Counter(r['cat'] for r in rows))
print(sum(1 for r in rows if r['was']))
