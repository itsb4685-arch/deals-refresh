import json,re,glob,os,datetime,zoneinfo
from collections import Counter
now=datetime.datetime.now(zoneinfo.ZoneInfo('America/New_York'))
FRESH_DAYS=30
def strip(n): return re.sub(r'\s+',' ',re.sub(r'[^\x20-\x7e]','',n)).strip(' -|')
def key(n): return re.sub(r'[^a-z0-9]','',n.lower())
jc=json.load(open('jcrows.json')); jcst=json.load(open('jcstores.json'))
rows=[]
def thc(m):
    x=re.search(r'(\d+(?:\.\d+)?)% THC',m or ''); return x.group(1)+'%' if x else ''
# ---- JointCommerce
catmap={'Pre-Roll':'Pre-roll','Flower':'Flower','Vape':'Vape','Concentrate':'Concentrate','Edible':'Edible'}
for r in jc:
    if '(Med)' in r['store']: continue
    m=re.findall(r'(\d+(?:\.\d+)?)\s*(g|mg)\b',r['meta']); g=None
    if m: g=float(m[-1][0])*(1 if m[-1][1]=='g' else .001)
    nm=re.sub(r'^Super Dope\s*(Prepackaged Flower|Pre-?roll|Flower)?\s*\|?\s*','',r['name'],flags=re.I) or r['name']
    rows.append(dict(src='JC',store=r['store'],city=r['city'],name=strip(nm),cat=catmap.get(r['cat'],'Other'),g=g,thc=thc(r['meta']),price=r['price'],was=r['was'],url=r['url']))
def cleanstore(n):
    n=re.sub(r'\s*[-–]\s*(RECREATION|NOW OPEN|REC\b).*$','',n,flags=re.I)
    return re.sub(r'\s+',' ',n).strip()
# ---- Weedmaps
WL={l['slug']:l for l in json.load(open('wm_listings.json'))}
jcmap=[(key(v['name'].split(' - ')[0].split()[0]),v['city']) for v in jcst.values()]
sizeg={'1/8 oz':3.5,'1/4 oz':7.0,'1/2 oz':14.0,'1 oz':28.0}
ambig=0;nobrand=0;stale=0;wm_stores=0;skipped_jc=0;wm_fresh_stores=set();wm_all_stores=set()
for f in sorted(glob.glob('wm/*.json')):
    slug=os.path.basename(f)[:-5]; l=WL[slug]
    try: d=json.load(open(f))['data']['menu_items']; mu=json.load(open(f))['meta']['updated_at']
    except Exception: continue
    if not d: continue
    wm_all_stores.add(slug)
    age=(now-datetime.datetime.fromisoformat(mu.replace('Z','+00:00'))).days
    if age>FRESH_DAYS: stale+=len(d); continue
    # same store already covered by JointCommerce (same chain word + city)? prefer JC
    if (key(l['name'].split()[0]),l['city']) in jcmap and key(l['name'].split()[0]) in ('puff',) : skipped_jc+=len(d); continue
    wm_fresh_stores.add(slug)
    for i in d:
        be=i.get('brand_endorsement') or {}
        if be.get('brand_slug')!='super-dope' and 'super dope' not in i['name'].lower() and 'super-dope' not in i['slug']: nobrand+=1; continue
        cn=(i['edge_category'] or {}).get('name','') ; cat0=i['category']['name']
        anc=' '.join(a['name'] for a in (i['edge_category'] or {}).get('ancestors',[]))
        if cn in('Disposable',) or 'Vape' in anc or 'Cartridge' in cn: cat='Vape'
        elif cat0=='Preroll' or 'Joint' in cn or 'Pre-roll' in cn: cat='Pre-roll'
        elif cn in('Buds','Smalls','Flower') : cat='Flower'
        elif 'Edible' in cat0 or 'Edible' in anc: cat='Edible'
        elif cat0=='Concentrate': cat='Concentrate'
        else: cat='Other'
        th=(i.get('metrics') or {}).get('aggregates',{}) or {}
        t=th.get('thc'); t=f"{round(t)}%" if t else ''
        pl=[]
        for k,v in (i.get('prices') or {}).items():
            if isinstance(v,list): pl+=v
        if not pl and i.get('price'): pl=[i['price']]
        ents=[]
        for p in pl:
            if not p.get('price'): continue
            w=p.get('weight') or {}; lab=p.get('label','')
            g=sizeg.get(lab)
            if g is None and w.get('unit')=='g': g=float(w['value'])
            if g is None:
                mm=re.match(r'([\d.]+)\s*g$',lab); g=float(mm.group(1)) if mm else None
            ents.append((p,g))
        ng=[float(x) for x in re.findall(r'(\d+(?:\.\d+)?)\s*g\b',i['name'])]
        sel=[]
        byprice={}
        for p,g in ents: byprice.setdefault(p['price'],[]).append((p,g))
        for pr,grp in byprice.items():
            if len(ents)==1 and ng and grp[0][1] and abs(ng[-1]-grp[0][1])>0.01: ambig+=1; continue
            if len(grp)>1:
                m=[x for x in grp if ng and x[1] and abs(x[1]-ng[-1])<0.01]
                if len(m)==1: sel.append(m[0])
                else: ambig+=1
            else: sel.append(grp[0])
        nm=i['name']
        if len(ents)>1: nm=re.sub(r'(?i)\s*\(\d+(?:\.\d+)?\s*g\)|\s*\|\s*\d+(?:\.\d+)?\s*g\b','',nm)
        for p,g in sel:
            was=p.get('original_price') if p.get('on_sale') and p.get('original_price') and p['original_price']>p['price'] else None
            rows.append(dict(src='WM',store=cleanstore(l['name']),city=l['city'],name=strip(re.sub(r'(?i)super dope','',nm)) or strip(nm),cat=('Flower' if cat=='Pre-roll' and g and g>=3 else cat),g=g,thc=t,price=float(p['price']),was=float(was) if was else None,url=l['web_url']))
# dedupe
seen=set();out=[]
for r in rows:
    r['pct']=round((1-r['price']/r['was'])*100) if r['was'] else 0
    r['ppg']=round(r['price']/r['g'],2) if r['g'] else None
    k=(r['store'],r['city'],key(r['name']),r['g'],r['price'])
    if k in seen: continue
    seen.add(k); out.append(r)
rows=[r for r in out if r['price']>0 and r['cat']!='Other']
def lab(g):
    if g is None: return ''
    if g==3.5: return '1/8 oz (3.5g)'
    if g==7: return '1/4 oz (7g)'
    if g==14: return '1/2 oz (14g)'
    if g==28: return '1 oz (28g)'
    return (str(int(g)) if g==int(g) else str(g))+'g'
for r in rows: r['size']=lab(r['g'])
types=[t for t in ['Flower','Pre-roll','Vape','Concentrate','Edible'] if any(r['cat']==t for r in rows)]
def view(pred,sk,limit=16,per=2):
    c=Counter();o=[]
    for r in sorted([r for r in rows if pred(r)],key=sk):
        k=(r['store'],r['city'])
        if c[k]>=per: continue
        c[k]+=1;o.append(r)
        if len(o)>=limit: break
    return o
sorts={'Cheapest price':lambda r:(r['price'],-r['pct'],r['store']),
       'Biggest % off':lambda r:(-r['pct'],r['price'],r['store']),
       'Lowest $ per gram':lambda r:(r['ppg'] if r['ppg'] else 1e9,r['price'],r['store'])}
V={}
for t in ['All']+types:
    for s,sk in sorts.items():
        pr=(lambda r:True) if t=='All' else (lambda r,t=t:r['cat']==t)
        if s=='Biggest % off': base=lambda r,pr=pr:pr(r) and r['pct']>0
        elif s=='Lowest $ per gram': base=lambda r,pr=pr:pr(r) and r['ppg']
        else: base=pr
        v=view(base,sk)
        if v: V[(t,s)]=v
allstores={(r['store'],r['city']) for r in rows}
summ=dict(updated=now.strftime('%b %-d, %Y, %-I:%M %p ET'),nrows=len(rows),nstores=len(allstores),
 nsale=sum(1 for r in rows if r['was']),jc_stores=len({r['slug'] for r in jc}) if jc else 0,jc_rows=sum(1 for r in rows if r['src']=='JC'),
 wm_stores=len(wm_fresh_stores),wm_rows=sum(1 for r in rows if r['src']=='WM'),wm_stale_stores_items=stale,wm_all_stores=len(wm_all_stores),wm_skipped_overlap=skipped_jc,wm_not_brand=nobrand,wm_ambiguous_size=ambig,
 types=Counter(r['cat'] for r in rows),maxpct=max((r['pct'] for r in rows),default=0),cheapest=min(r['price'] for r in rows),
 cities=len({r['city'] for r in rows}))
json.dump(dict(summary=summ,rows=rows,views={f'{k[0]}|{k[1]}':v for k,v in V.items()}),open('final.json','w'),default=dict)
print(summ)
for k,v in V.items():
    if k[0]=='All':
        print(k)
        for r in v[:6]: print('  ',r['price'],r['was'],r['pct'],r['size'],r['name'],'|',r['store'],r['city'],r['src'])
