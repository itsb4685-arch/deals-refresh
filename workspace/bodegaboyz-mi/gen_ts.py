import json,re
d=json.load(open('final.json'))
e=lambda s:json.dumps(s,ensure_ascii=False)
n=lambda x:str(int(x)) if x==int(x) else str(x)
stores={}
for x in d['deals']:
    slug=re.search(r'/dispensaries/([^/]+)/',x['u']).group(1)
    stores.setdefault(slug,(x['s'],x['c']))
order=list(stores)
S="const STORES: [string, string, string][] = [\n"+"\n".join("["+",".join([e(stores[k][0]),e(stores[k][1]),e(k)])+"]," for k in order)+"\n];"
def clean(x):
    nm=re.sub(r'\bBodegaboyz\s+','',x['n']); return nm
L="const DEALS: Deal[] = [\n"+"\n".join("["+",".join([e(clean(x)),str(0 if x['cat']=='Vape' else 1),e(x['th']),n(x['p']),n(x['w']),str(x['pc']),str(order.index(re.search(r'/dispensaries/([^/]+)/',x['u']).group(1)))])+"]," for x in d['deals'])+"\n];"
open('data.ts','w').write('const UPDATED = '+e(d['checked'])+';\n'+S+'\n'+L+'\n')
print('data.ts',len(d['deals']),'rows',len(order),'stores')
