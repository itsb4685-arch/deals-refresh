import json,re,datetime,zoneinfo
from collections import defaultdict,Counter
rows=[r for r in json.load(open('norm.json')) if '(Med)' not in r['store']]
live=json.load(open('rows.json'))
now=datetime.datetime.now(zoneinfo.ZoneInfo('America/New_York'))
def clean(n):
    n=re.sub(r'^710 Labs\s*[-–]?\s*','',n)
    n=re.sub(r'\b(Flower|Buds|Big Buds|Deli|Prepackaged|List|Vape|Concentrate|Persy)\b','',n,flags=re.I) if False else n
    return re.sub(r'\s+',' ',n).strip()
def strain14(n):
    n=re.sub(r'^710 Labs\s*[-–]?\s*','',n)
    tier='Standard'
    if re.search(r'\bDeli\b',n): tier='Deli-style'
    if 'Prepackaged' in n: tier='Prepackaged'
    n=re.sub(r'\b(Flower|Buds|Big Buds|Deli|Prepackaged|List)\b','',n)
    return re.sub(r'\s+',' ',n).strip(),tier
def thc(meta):
    m=re.search(r'(\d+(?:\.\d+)?)% THC',meta); return m.group(1)+'%' if m else ''
half=[]
for r in rows:
    if r['cat']=='Flower' and r['g']==14.0:
        s,t=strain14(r['name'])
        half.append(dict(p=r['price'],w=r['was'] or 0,pc=r['pct'] or 0,n=s,t=t,th=thc(r['meta']),s=r['store'],c=r['city'],u=r['url'],src='JC'))
jcstores_half={h['s'] for h in half}
# live-only stores: skip stores already represented in JC half-oz (match by normalized name)
def norm(s): return re.sub(r'[^a-z]','',s.lower().replace('cannabis','').replace('recreational','').replace('company',''))
jcn={norm(s) for s in jcstores_half}
skipped=set()
for r in live:
    if r['fmt']=='Flower' and r['mg']==14000:
        if norm(r['store']) in jcn or 'houseofdank' in norm(r['store']) and any('houseofdank' in x for x in jcn): skipped.add(r['store']); continue
        half.append(dict(p=r['price'],w=0,pc=0,n=r['name'],t='Standard',th='',s=r['store'],c=r['city'],u=r['url'],src='710'))
half.sort(key=lambda h:(h['p'],-h['pc'],h['s']))
print(len(half),skipped)
for h in half[:6]: print(h)
# other groups
def sz(r): return r['sizeLabel']
def grp(pred,limit=15,per=3,sortkey=lambda r:(r['price'],-(r['pct'] or 0))):
    c=sorted([r for r in rows if pred(r)],key=sortkey); out=[];cnt=Counter();seen=set()
    for r in c:
        k=(r['store'],r['name'],r['price'])
        if k in seen: continue
        seen.add(k)
        if cnt[r['store']]>=per: continue
        cnt[r['store']]+=1; out.append(r)
        if len(out)>=limit: break
    return out
def fmt(r):
    nm=re.sub(r'^710 Labs\s*[-–]?\s*','',r['name'])
    return dict(n=nm,sz=(r['sizeLabel'] or '').replace('1000mg','1g').replace('500mg','0.5g'),th=thc(r['meta']),p=r['price'],w=r['was'] or 0,pc=r['pct'] or 0,s=r['store'],c=r['city'],u=r['url'],cat=r['cat'])
ng=lambda r:r['cat']!='Other' and not (r['cat']=='Flower' and r['g']==14.0) and r['price'] and r['price']>0
groups={
 'Biggest discounts':grp(lambda r:ng(r) and r['pct'] and r['pct']>=30,limit=20,per=2,sortkey=lambda r:(-(r['pct'] or 0),-(r['was']-r['price'] if r['was'] else 0))),
 'Flower 3.5g':grp(lambda r:r['cat']=='Flower' and r['g']==3.5),
 'Flower 28g':grp(lambda r:r['cat']=='Flower' and r['g']==28.0,limit=8),
 'Concentrates 1g':grp(lambda r:r['cat']=='Concentrate' and r['g']==1.0),
 'Vapes 1g':grp(lambda r:r['cat']=='Vape' and r['g'] in (1.0,)),
 'Vape pods 0.5g':grp(lambda r:r['cat']=='Vape' and r['g']==0.5),
 'Pre-rolls 1g':grp(lambda r:r['cat']=='Pre-roll' and r['g']==1.0),
}
G={k:[fmt(r) for r in v] for k,v in groups.items()}
for k,v in G.items(): print(k,len(v),v[:2])
st=json.load(open('jcstores.json'))
stores_jc=len([1 for k,v in st.items() if '(Med)' not in v['name']])
live_stores=len({r['store'] for r in live})
nprod=len(rows)+len(live)
onsale=sum(1 for r in rows if r['was'])
out=dict(checked=now.strftime('%b %-d, %Y, %-I:%M %p ET'),half=half,groups=G,stores_jc=stores_jc,live_stores=live_stores,nprod=nprod,onsale=onsale,nhalf=len(half),halfsale=sum(1 for h in half if h['w']),halfstores=len({h['s'] for h in half}))
json.dump(out,open('final.json','w'),separators=(',',':'))
print({k:v for k,v in out.items() if k not in('half','groups')})
