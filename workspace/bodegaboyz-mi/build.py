import json,re,datetime,zoneinfo
from collections import Counter
rows=[r for r in json.load(open('jcrows.json')) if '(Med)' not in r['store'] and r['price'] and r['price']>0]
st=json.load(open('jcstores.json'))
def size(r):
    m=re.findall(r'(\d+(?:\.\d+)?)\s*(mg|g)\b',r['meta'])
    if m:
        v,u=m[-1]; g=float(v)*(1 if u=='g' else 0.001)
        return g,(('%g'%g)+'g')
    return None,'?'
def thc(meta):
    m=re.search(r'(\d+(?:\.\d+)?)% THC',meta); return m.group(1)+'%' if m else ''
def clean(n):
    n=re.sub(r'^Bodega Boyz\s*[-–]?\s*','',n)
    n=re.sub(r'\s+(Vape|Disposable)$','',n)
    return re.sub(r'\s+',' ',n).strip()
seen=set(); deals=[]
for r in rows:
    if r['url'] in seen: continue
    seen.add(r['url'])
    g,sl=size(r)
    cat={'Vape':'Vape','Concentrate':'Disposable / concentrate'}.get(r['cat'],r['cat'] or 'Other')
    pct=round((1-r['price']/r['was'])*100) if r['was'] and r['was']>r['price'] else 0
    was=r['was'] if pct else 0
    deals.append(dict(n=clean(r['name']),cat=cat,sz=sl,th=thc(r['meta']),p=r['price'],w=was,pc=pct,s=r['store'],c=r['city'],u=r['url']))
deals.sort(key=lambda d:(d['p'],-d['pc'],d['s'],d['n']))
now=datetime.datetime.now(zoneinfo.ZoneInfo('America/New_York'))
out=dict(checked=now.strftime('%b %-d, %Y, %-I:%M %p ET'),deals=deals,
 nstores=len({d['s'] for d in deals}),nsale=sum(1 for d in deals if d['w']),ncities=len({d['c'] for d in deals}),
 cats=dict(Counter(d['cat'] for d in deals)),sizes=dict(Counter(d['sz'] for d in deals)),
 stores_found=len([1 for v in st.values() if '(Med)' not in v['name']]),med_skipped=len([1 for v in st.values() if '(Med)' in v['name']]))
json.dump(out,open('final.json','w'),separators=(',',':'))
print({k:v for k,v in out.items() if k!='deals'})
for d in deals[:5]: print(d)
print('sale:',[ (d['p'],d['w'],d['pc'],d['s']) for d in sorted(deals,key=lambda d:(-d['pc'],d['p']))[:5]])
