import json,re,datetime,zoneinfo
from collections import Counter,defaultdict
rows=json.load(open('norm.json'))
st=json.load(open('jcstores.json'))
now=datetime.datetime.now(zoneinfo.ZoneInfo('America/New_York'))
if not [r for r in rows if r['type']!='Batteries & hardware']:   # Dec 18, 2026: empty fetch -> keep last good final.json / data.ts instead of crashing on min()
    raise SystemExit('no STIIIZY rows (empty fetch); last good final.json kept')
def thc(m):
    x=re.search(r'(\d+(?:\.\d+)?)% THC',m); return x.group(1)+'%' if x else ''
def szl(g,t=''):
    if g is None or t=='Batteries & hardware': return ''
    if t=='Edibles': return f'{round(g*1000):g}mg'
    return (f'{g:g}g')
def shortstore(s): return re.split(r' - Recreational',s)[0]
def nm(r): return re.sub(r'^[\s\-–]+','',re.sub(r'^Stiiizy\s*','',r['name'],flags=re.I)).strip()
def pick(rs,key,n,per=3):
    seen=set(); cnt=Counter(); out=[]
    for r in sorted(rs,key=key):
        k=(r['store'],nm(r),r['price'])
        if k in seen or cnt[r['store']]>=per: continue
        seen.add(k); cnt[r['store']]+=1; out.append(r)
        if len(out)>=n: break
    return out
sel={}
types=sorted({r['type'] for r in rows})
for t in types:
    rs=[r for r in rows if r['type']==t]
    for key,flt in ((lambda r:(r['price'],-r['pct']),None),(lambda r:(-r['pct'],r['price']),lambda r:r['pct']>0),(lambda r:(r['ppg'],r['price']),lambda r:r['ppg'])):
        sub=[r for r in rs if (flt is None or flt(r))]
        for r in pick(sub,key,15): sel[id(r)]=r
def short(u): return u.replace('https://www.jointcommerce.com/dispensaries/','')
items=[dict(t=r['type'],n=nm(r),sz=szl(r['g'],r['type']),th=thc(r['meta']),p=r['price'],w=r['was'] or 0,pc=r['pct'],g=r['ppg'] or 0,s=shortstore(r['store']),c=r['city'],u=short(r['url'] or '')) for r in sel.values()]
items.sort(key=lambda x:(x['p'],-x['pc']))
stores=[k for k,v in st.items() if '(Med)' not in v['name']]
withprod=len({r['slug'] for r in rows})
sale=[r for r in rows if r['pct']>0]
own=[v['name'] for k,v in st.items() if v['name'].upper().startswith('STIIIZY')]
out=dict(updated=now.strftime('%b %-d, %Y, %-I:%M %p ET'),items=items,nstores=len(stores),withprod=withprod,
 nlist=len(rows),nsale=len(sale),cities=len({r['city'] for r in rows}),own=own,
 bytype=dict(Counter(r['type'] for r in rows)),salebytype=dict(Counter(r['type'] for r in sale)),
 mn=min((r['price'] for r in rows if r['type']!='Batteries & hardware')),
 maxpct=max(r['pct'] for r in rows),
 dropped=len(json.load(open('dropped.json'))),flower_sizes=dict(Counter(szl(r['g']) for r in rows if r['type']=='Flower')))
json.dump(out,open('final.json','w'),separators=(',',':'))
print({k:v for k,v in out.items() if k!='items'}); print(len(items))
