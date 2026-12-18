import json,re
rows=json.load(open('jcrows.json'))
def size(r):
    m=re.findall(r'(\d+(?:\.\d+)?)\s*(g|mg)\b',r['meta'])
    if m: v,u=m[-1]; return float(v)*(1 if u=='g' else 0.001)
    m=re.search(r'-(\d+(?:\.\d+)?)-(\d)g-\d+$',r['url'] or '')
    if m: return float(f'{m.group(1)}.{m.group(2)}')
    m=re.search(r'-(\d{3,4})mg-\d+$',r['url'] or '')
    if m: return int(m.group(1))/1000
    return None
SKIP_CAT={'Apparel','Footwear','Accessories'}
SKIP_NAME=re.compile(r'sticker|merch|tray|lanyard|lighter|drawstring|\b1 1/4\b|blazy|hat\b|tee\b|hoodie|beanie',re.I)
HW=re.compile(r'battery|starter kit|\bkit\b|power case|prol\b|vaporizer|\bbar black\b',re.I)
def typ(r):
    n=r['name']; c=r['cat']
    if c in SKIP_CAT or SKIP_NAME.search(n): return None
    if HW.search(n) and not re.search(r'pre-?roll',n,re.I): return 'Batteries & hardware'
    if c in('Pre-roll','Pre-Roll') or re.search(r'\b40s\b|pre-?roll|\bjoint\b|\bblunt|^stiiizy pr ',n,re.I): return 'Pre-rolls'
    if c=='Vape' or re.search(r'all in one|\baio\b|\bpen\b|\bpod|disposable',n,re.I): return 'Vapes (pods & AIO)'
    if c=='Flower': return 'Flower'
    if c=='Concentrate': return 'Concentrates'
    if c=='Edible': return 'Edibles'
    return None
out=[];dropped=[]
for r in rows:
    if '(Med)' in r['store'] or not r['price'] or r['price']<=0: continue
    t=typ(r)
    if not t: continue
    if r['price']<4: dropped.append(r); continue  # implausible placeholder price (e.g. $3 pod), left out
    g=size(r)
    r['g']=g
    if t=='Concentrates' and g and g>=3.5: t='Flower'  # retailers mislabel 7g STIIIZY flower as concentrate
    r['type']=t
    r['pct']=round((1-r['price']/r['was'])*100) if r['was'] and r['was']>r['price'] else 0
    if r['pct']==0: r['was']=None
    r['ppg']=round(r['price']/g,2) if g and t in('Vapes (pods & AIO)','Pre-rolls','Flower','Concentrates') else None
    out.append(r)
json.dump(out,open('norm.json','w'));json.dump(dropped,open('dropped.json','w'))
from collections import Counter
print(len(out),Counter(r['type'] for r in out))
