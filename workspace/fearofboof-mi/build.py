import json,re,datetime,zoneinfo
from collections import Counter
rows=[r for r in json.load(open('jcrows.json')) if '(Med)' not in r['store'] and r['price'] and r['price']>0]
st={k:v for k,v in json.load(open('jcstores.json')).items() if '(Med)' not in v['name']}
now=datetime.datetime.now(zoneinfo.ZoneInfo('America/New_York'))
def size(r):
    m=re.findall(r'(\d+(?:\.\d+)?)\s*g\b',r['meta'])
    if m: return float(m[-1])
    if '1/8oz' in r['meta']: return 3.5
    m=re.search(r'-(\d+)-(\d)g-\d+$',r['url'] or '')
    if m: return float(f'{m.group(1)}.{m.group(2)}')
    m=re.search(r'(\d+(?:\.\d+)?)g\b',r['name'])
    return float(m.group(1)) if m else None
def clean(n):
    n=re.sub(r'^Fear of Boof\s*','',n)
    pre='Prepackaged' if re.search(r'Prepack|Pre Packaged',n) else ''
    m=re.match(r'\|\s*[\d.]+g Prepackaged Flower \|\s*(.*)',n)
    if m: n=m.group(1)
    n=re.sub(r'\bPrepack(?:aged|ed)?\b','',n)
    n=re.sub(r'\s*\b(Flower|Pre-roll)\s*$','',n.strip())
    n=re.sub(r'\bPre Packaged\b','',n);n=re.sub(r'^Flower \|\s*','',n.strip());n=re.sub(r'\s+',' ',n);n=re.sub(r'\bFob Fob\b','Fob',n)
    n=re.sub(r'\s+',' ',n).strip()
    if pre and 'Prepackaged' not in n: n+=' (prepackaged)'
    return n
def thc(meta):
    m=re.search(r'(\d+(?:\.\d+)?)% THC',meta); return m.group(1)+'%' if m else ''
def gl(g): return (str(int(g)) if g==int(g) else str(g))+'g'
out=[]
for r in rows:
    g=size(r)
    if g is None: continue
    cat='Pre-roll' if r['cat'] in('Pre-roll','Pre-Roll') else r['cat']
    pct=round((1-r['price']/r['was'])*100) if r['was'] and r['was']>r['price'] else 0
    out.append(dict(p=r['price'],w=r['was'] if pct else 0,pc=pct,n=clean(r['name']),cat=cat,sz=gl(g),g=g,th=thc(r['meta']),s=r['store'],c=r['city'],u=r['url'],ppg=round(r['price']/g,2)))
out.sort(key=lambda x:(x['p'],-x['pc'],x['s']))
types=Counter((x['cat'],x['sz']) for x in out)
meta=dict(checked=now.strftime('%b %-d, %Y, %-I:%M %p ET'),n=len(out),stores=len({x['s'] for x in out}),stores_checked=len(st),onsale=sum(1 for x in out if x['pc']),cities=len({x['c'] for x in out}),types={f'{k[0]} {k[1]}':v for k,v in types.items()},max_pct=max([x['pc'] for x in out] or [0]),min=out[0] if out else None)
# cap rows embedded in the page: top 18 per type by price, by % off and by $/g (union)
keep=set()
for t in {(x['cat'],x['sz']) for x in out}:
    g=[x for x in out if (x['cat'],x['sz'])==t]
    for key in (lambda x:(x['p'],-x['pc']),lambda x:(-x['pc'],x['p']),lambda x:(x['ppg'],x['p'])):
        keep|={id(x) for x in sorted(g,key=key)[:18]}
emb=[x for x in out if id(x) in keep]
meta['embedded']=len(emb)
e=lambda s:json.dumps(s,ensure_ascii=False)
nn=lambda x:str(int(x)) if x==int(x) else str(x)
u=lambda x:x.replace('https://www.jointcommerce.com/dispensaries/','')
ts="const UPDATED = "+e(meta['checked'])+";\nconst ROWS: Row[] = [\n"+"\n".join("["+",".join([nn(x['p']),nn(x['w']),str(x['pc']),e(x['n']),e(x['cat']),e(x['sz']),nn(x['g']),e(x['th']),e(x['s']),e(x['c']),e(u(x['u']))])+"]," for x in emb)+"\n];\n"
open('data.ts','w').write(ts)
json.dump(dict(meta=meta,rows=out),open('final.json','w'),separators=(',',':'))
print({k:v for k,v in meta.items() if k!='min'}); print(out[:3])
