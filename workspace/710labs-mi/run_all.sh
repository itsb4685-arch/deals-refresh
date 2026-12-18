#!/bin/bash
# Refresh pipeline for 710 Labs MI deals. Output: data.ts (paste into canvas) + final.json
cd /workspace/710labs-mi
mkdir -p stores jcs jc
# 1) 710 Labs live shop pages (MI)
curl -sL -A "Mozilla/5.0" -o mi.html https://live.710labs.com/dispensaries/michigan/
python3 - <<'PY'
import re,subprocess,concurrent.futures as cf
h=open('mi.html').read()
urls=sorted(set(re.findall(r'https://live\.710labs\.com/shop/[a-z0-9\-]+/',h)))
def get(u):
    n=u.rstrip('/').split('/')[-1]; subprocess.run(['curl','-sL','-m','40','-A','Mozilla/5.0','-o',f'stores/{n}.html',u])
with cf.ThreadPoolExecutor(8) as ex: list(ex.map(get,urls))
PY
python3 parse.py
# 2) JointCommerce: discover MI store slugs, fetch ?brand=710-labs menus (+page=2 when "Showing 1 to 100 of N")
for p in "" /flower /concentrates /vapes /pre-rolls /edibles; do n=$(echo "$p"|tr '/' '_'); curl -sL -A "Mozilla/5.0" -o "jc/mi$n.html" "https://www.jointcommerce.com/brands/710-labs${p}/michigan"; done
python3 - <<'PY'
import re,glob,subprocess,concurrent.futures as cf
h=open('jc/mi.html').read()
for c in sorted(set(re.findall(r'href="/brands/710-labs/michigan/([^"]+)"',h))):
    subprocess.run(['curl','-sL','-m','30','-A','Mozilla/5.0','-o',f'jc/city_{c}.html',f'https://www.jointcommerce.com/brands/710-labs/michigan/{c}'])
s=set()
for f in glob.glob('jc/*.html'): s|=set(re.findall(r'"url":"https://www\.jointcommerce\.com/dispensaries/([a-z0-9\-]+)"',open(f).read()))
open('jcslugs.txt','w').write('\n'.join(sorted(s)))
def g(s): subprocess.run(['curl','-sL','-m','45','-A','Mozilla/5.0','-o',f'jcs/{s}.html',f'https://www.jointcommerce.com/dispensaries/{s}/menu?brand=710-labs'])
with cf.ThreadPoolExecutor(8) as ex: list(ex.map(g,sorted(s)))
for f in glob.glob('jcs/*.html'):
    if '__p2' in f: continue
    t=open(f).read()
    if re.search(r'Showing 1 to 100 of',t):
        slug=f.split('/')[-1][:-5]
        subprocess.run(['curl','-sL','-m','45','-A','Mozilla/5.0','-o',f'jcs/{slug}__p2.html',f'https://www.jointcommerce.com/dispensaries/{slug}/menu?brand=710-labs&page=2'])
PY
python3 parse_jc.py && python3 norm.py >/dev/null && python3 build.py >/dev/null || exit 1
# 3) Page data: gen_ts.py writes data.ts (every row, no caps) + store_keys_710.json. Distances from downtown Monroe MI (shared OSRM cache in
#    /workspace/combined-mi/store_distances.json) are looked up for any store not cached yet, then data.ts is generated again so STORES carries them.
#    Never fatal: a store that cannot be located/routed stays at miles -1 and shows a dash. (The caller holds /workspace/combined-mi/.refresh.lock; do not flock here.)
python3 gen_ts.py || exit 1
python3 /workspace/combined-mi/update_distances.py --keys /workspace/710labs-mi/store_keys_710.json || echo "WARNING: update_distances.py failed; cached distances only"
python3 gen_ts.py && echo done
