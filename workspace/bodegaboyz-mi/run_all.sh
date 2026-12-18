#!/bin/bash
# Refresh pipeline: Bodega Boyz Michigan deals (JointCommerce). Output: data.ts + final.json
set -e
cd /workspace/bodegaboyz-mi
BRAND=bodega-boyz
rm -rf jc jcs; mkdir -p jc jcs
for p in "" /flower /concentrates /vapes /pre-rolls /edibles; do n=$(echo "$p"|tr '/' '_'); curl -sL -m 40 -A "Mozilla/5.0" -o "jc/mi$n.html" "https://www.jointcommerce.com/brands/$BRAND$p/michigan"; done
BRAND=$BRAND python3 - <<'PY'
import re,glob,subprocess,os,concurrent.futures as cf
B=os.environ['BRAND']
h=open('jc/mi.html').read()
for c in sorted(set(re.findall(r'href="/brands/%s/michigan/([^"]+)"'%B,h))):
    subprocess.run(['curl','-sL','-m','30','-A','Mozilla/5.0','-o',f'jc/city_{c}.html',f'https://www.jointcommerce.com/brands/{B}/michigan/{c}'])
s=set()
for f in glob.glob('jc/*.html'): s|=set(re.findall(r'"url":"https://www\.jointcommerce\.com/dispensaries/([a-z0-9\-]+)"',open(f).read()))
open('jcslugs.txt','w').write('\n'.join(sorted(s)))
def g(s):
    for i in range(3):
        r=subprocess.run(['curl','-sL','-m','45','-A','Mozilla/5.0','-o',f'jcs/{s}.html',f'https://www.jointcommerce.com/dispensaries/{s}/menu?brand={B}'])
        if r.returncode==0 and os.path.getsize(f'jcs/{s}.html')>5000: break
with cf.ThreadPoolExecutor(6) as ex: list(ex.map(g,sorted(s)))
for f in glob.glob('jcs/*.html'):
    t=open(f).read(); slug=f.split('/')[-1][:-5]
    if re.search(r'Showing 1 to 100 of',t):
        subprocess.run(['curl','-sL','-m','45','-A','Mozilla/5.0','-o',f'jcs/{slug}__p2.html',f'https://www.jointcommerce.com/dispensaries/{slug}/menu?brand={B}&page=2'])
PY
python3 parse_jc.py && python3 build.py && python3 gen_ts.py && echo done
