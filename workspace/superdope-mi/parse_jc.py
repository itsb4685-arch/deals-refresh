import re,json,glob,os,html
BRAND='super-dope'
rows=[];stores={}
for f in sorted(glob.glob('jcs/*.html')):
    slug=os.path.basename(f)[:-5].replace('__p2',''); h=open(f).read()
    m=re.search(r'"@type":"LocalBusiness","@id":"[^"]*","name":"([^"]*)".*?"addressLocality":"([^"]*)","addressRegion":"([^"]*)"',h)
    if not m: print('nostore',slug); continue
    sname,city,reg=html.unescape(m.group(1)),m.group(2),m.group(3)
    if '__p2' not in f: stores[slug]=dict(name=sname,city=city,region=reg)
    for c in h.split('<li class="flex min-w-0">')[1:]:
        if 'jc-u-pc-card' not in c or f'data-jc-entity="brand" href="/brands/{BRAND}"' not in c: continue
        al=re.search(r'aria-label="([^"]*) - ([^"]*?) \$([\d,\.]+)"',c)
        href=re.search(r'class="jc-u-pc-well"[^>]*href="([^"]+)"',c) or re.search(r'href="(/dispensaries/[^"]+/menus/[^"]+)"',c)
        meta=re.search(r'data-jc-facts="">([^<]*)<',c)
        amt=re.search(r'jc-u-pc-amt">\$([\d,\.]+)<',c)
        was=re.search(r'jc-u-pc-was"><span class="sr-only">was </span>\$([\d,\.]+)<',c)
        nm=re.search(r'<h3 class="jc-u-pc-name">(.*?)</h3>',c,flags=re.S)
        if not nm or not amt: continue
        name=re.sub(r'<[^>]+>','',nm.group(1))
        rows.append(dict(slug=slug,store=sname,city=city,region=reg,name=html.unescape(re.sub(r'\s+',' ',name)).strip(),cat=al.group(2) if al else None,meta=html.unescape(meta.group(1)) if meta else '',price=float(amt.group(1).replace(',','')),was=float(was.group(1).replace(',','')) if was else None,url='https://www.jointcommerce.com'+html.unescape(href.group(1)) if href else None))
json.dump(rows,open('jcrows.json','w'));json.dump(stores,open('jcstores.json','w'))
print('JC stores',len(stores),'rows',len(rows))
