import json
d=json.load(open('final.json'));S=d['summary'];rows=d['rows']
e=lambda s:json.dumps(s,ensure_ascii=False)
n=lambda x:str(int(x)) if x==int(x) else str(x)
def u(x): return x.replace('https://www.jointcommerce.com/dispensaries/','j:').replace('https://weedmaps.com/dispensaries/','w:')
# union of the per-type / per-sort top views; the Page sorts and filters these client-side
seen=set();U=[]
for v in d['views'].values():
    for r in v:
        k=(r['store'],r['city'],r['name'],r['g'],r['price'])
        if k in seen: continue
        seen.add(k);U.append(r)
U.sort(key=lambda r:(r['price'],r['store']))
D="const DEALS: Deal[] = [\n"+"\n".join("["+",".join([e(r['name']),e(r['size']),n(r['g'] or 0),n(r['price']),n(r['was'] or 0),str(r['pct']),e(r['store']),e(r['city']),e(u(r['url'])),e(r['cat'])])+"]," for r in U)+"\n];\n"
T="const TYPES: TypeRow[] = [\n"
for t in ['Flower','Pre-roll','Vape','Concentrate','Edible']:
    rs=[r for r in rows if r['cat']==t]
    if not rs: continue
    lo=min(rs,key=lambda r:(r['price'],r['store']))
    sale=[r for r in rs if r['was']]
    best=max(sale,key=lambda r:(r['pct'],-r['price'])) if sale else None
    T+="["+",".join([e(t),str(len(rs)),str(len({(r['store'],r['city']) for r in rs})),str(len(sale)),e(f"${n(lo['price'])} - {lo['name']} ({lo['size'] or 'size n/a'}), {lo['store']}, {lo['city']}"),e(f"-{best['pct']}%: ${n(best['price'])} (was ${n(best['was'])}) - {best['name']} ({best['size'] or 'size n/a'}), {best['store']}, {best['city']}" if best else "")])+"],\n"
T+="];\n"
M=f"const UPDATED = {e(S['updated'])};\nconst STATS = {json.dumps(dict(listings=S['nrows'],stores=S['nstores'],cities=S['cities'],onsale=S['nsale'],cheapest=S['cheapest'],maxpct=S['maxpct'],jcStores=S['jc_stores'],wmStores=S['wm_stores'],wmAll=S['wm_all_stores'],wmStaleItems=S['wm_stale_stores_items']))};\n"
open('data.ts','w').write(M+D+T)
print(len(M+D+T),len(U))
