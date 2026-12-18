import json,re
rows=json.load(open('jcrows.json'))
def size(r):
    m=re.findall(r'(\d+(?:\.\d+)?)\s*(g|mg)\b',r['meta'])
    if m: v,u=m[-1]; return float(v)*(1 if u=='g' else 0.001), (v+u)
    m=re.search(r'-(\d+)-(\d)g-\d+$',r['url'] or '')
    if m: return float(f'{m.group(1)}.{m.group(2)}'), f'{m.group(1)}.{m.group(2)}g'.replace('.0g','g')
    m=re.search(r'(\d+(?:\.\d+)?)g\b',r['name'])
    if m: return float(m.group(1)), m.group(0)
    return None,None
for r in rows:
    r['g'],r['sizeLabel']=size(r)
    r['cat']='Pre-roll' if r['cat']=='Pre-Roll' else r['cat']
    r['pct']=round((1-r['price']/r['was'])*100) if r['was'] else None
json.dump(rows,open('norm.json','w'))
fl=[r for r in rows if r['cat']=='Flower']
h=[r for r in fl if r['g']==14.0]
h.sort(key=lambda r:r['price'])
print(len(fl),len(h))
for r in h[:30]: print(r['price'],r['was'],r['pct'],r['store'],r['city'],'|',r['name'],'|',r['meta'])
print([ (r['meta'],r['name']) for r in fl if r['g'] is None])
