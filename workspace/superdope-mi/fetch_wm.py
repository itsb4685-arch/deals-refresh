import json,subprocess,concurrent.futures as cf,os,time
BRAND='super-dope'
os.makedirs('wm',exist_ok=True)
for f in os.listdir('wm'): os.remove('wm/'+f)
L=[]
for p in (1,2,3,4):
    r=subprocess.run(['curl','-sg','-m','40','-A','curl/8',f'https://api-g.weedmaps.com/discovery/v1/brands/{BRAND}/listings?page_size=100&page={p}'],capture_output=True,text=True).stdout
    try: x=json.loads(r)['data']['listings']
    except Exception: break
    if not x: break
    L+=x
json.dump(L,open('wm_listings.json','w'))
mi=[l for l in L if l['state']=='Michigan' and l['type']=='dispensary' and l['license_type']!='medical']
def g(l):
    for _ in range(2):
        subprocess.run(['curl','-sg','-m','40','-A','curl/8','-o',f"wm/{l['slug']}.json",f"https://api-g.weedmaps.com/discovery/v1/listings/dispensaries/{l['slug']}/menu_items?filter[brand_slugs][]={BRAND}&page_size=50"])
        try: json.load(open(f"wm/{l['slug']}.json")); break
        except Exception: time.sleep(1)
with cf.ThreadPoolExecutor(8) as ex: list(ex.map(g,mi))
print('WM listings total',len(L),'MI storefront rec/hybrid',len(mi))
