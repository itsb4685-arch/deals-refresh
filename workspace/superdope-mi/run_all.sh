#!/bin/bash
# Refresh pipeline for Super Dope MI deals. Output: data.ts (paste into canvas) + final.json
# Brand slug: "super-dope" (JointCommerce + Weedmaps). Run: /workspace/superdope-mi/run_all.sh
set -e
cd /workspace/superdope-mi
mkdir -p jcs jc
rm -f jc/*.html jcs/*.html
# 1) JointCommerce: discover MI stores carrying the brand (brand page + category pages + city pages), fetch brand-filtered menus
for p in "" /flower /concentrates /vapes /pre-rolls /edibles; do n=$(echo "$p"|tr '/' '_'); curl -sL -m 40 -A "Mozilla/5.0" -o "jc/mi$n.html" "https://www.jointcommerce.com/brands/super-dope${p}/michigan" || true; done
python3 - <<'PY'
import re,glob,subprocess,concurrent.futures as cf
h=open('jc/mi.html').read()
for c in sorted(set(re.findall(r'href="/brands/super-dope/michigan/([^"]+)"',h))):
    subprocess.run(['curl','-sL','-m','30','-A','Mozilla/5.0','-o',f'jc/city_{c}.html',f'https://www.jointcommerce.com/brands/super-dope/michigan/{c}'])
s=set()
for f in glob.glob('jc/*.html'): s|=set(re.findall(r'"url":"https://www\.jointcommerce\.com/dispensaries/([a-z0-9\-]+)"',open(f).read()))
open('jcslugs.txt','w').write('\n'.join(sorted(s)))
def g(s): subprocess.run(['curl','-sL','-m','45','-A','Mozilla/5.0','-o',f'jcs/{s}.html',f'https://www.jointcommerce.com/dispensaries/{s}/menu?brand=super-dope'])
with cf.ThreadPoolExecutor(8) as ex: list(ex.map(g,sorted(s)))
for f in glob.glob('jcs/*.html'):
    if '__p2' in f: continue
    if re.search(r'Showing 1 to 100 of',open(f).read()):
        slug=f.split('/')[-1][:-5]
        subprocess.run(['curl','-sL','-m','45','-A','Mozilla/5.0','-o',f'jcs/{slug}__p2.html',f'https://www.jointcommerce.com/dispensaries/{slug}/menu?brand=super-dope&page=2'])
PY
python3 parse_jc.py
# 2) Weedmaps: MI storefront listings carrying the brand + their brand-filtered menus
python3 fetch_wm.py
# 3) Normalize, dedupe, build views, generate data.ts
python3 build.py >/dev/null
python3 gen_ts.py
echo done
