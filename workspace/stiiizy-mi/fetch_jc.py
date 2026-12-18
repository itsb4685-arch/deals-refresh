"""Discover MI JointCommerce stores carrying STIIIZY and fetch brand-filtered menus."""
import re,glob,os,subprocess,concurrent.futures as cf
B='stiiizy'; os.chdir(os.path.dirname(os.path.abspath(__file__)))
for d in ('jc','jcs'):
    os.makedirs(d,exist_ok=True)
    for f in glob.glob(d+'/*.html'): os.remove(f)
def curl(url,out,t=45):
    for _ in range(3):
        r=subprocess.run(['curl','-sL','-m',str(t),'-A','Mozilla/5.0','-o',out,'-w','%{http_code}',url],capture_output=True,text=True)
        if r.stdout.strip() in('200','404'): return r.stdout.strip()
    return r.stdout.strip()
base=f'https://www.jointcommerce.com/brands/{B}'
jobs=[]
for p in ('','/flower','/concentrates','/vapes','/pre-rolls','/edibles','/gummies'):
    jobs.append((f'{base}{p}/michigan' if p else f'{base}/michigan','jc/mi'+p.replace('/','_')+'.html'))
curl(jobs[0][0],jobs[0][1])
# state city list (all MI cities with stores) -> brand+city pages
curl('https://www.jointcommerce.com/dispensaries/state/michigan','jc/_state.html',60)
st=open('jc/_state.html').read()
skip={'concentrates','edibles','flower','gummies','pre-rolls','vapes'}
cities=set(re.findall(r'href="/dispensaries/state/michigan/([^"]+)"',st))-skip
cities|=set(re.findall(rf'href="/brands/{B}/michigan/([^"]+)"',open(jobs[0][1]).read()))
for c in sorted(cities): jobs.append((f'{base}/michigan/{c}',f'jc/city_{c}.html'))
with cf.ThreadPoolExecutor(8) as ex: list(ex.map(lambda j:curl(*j),jobs[1:]))
slugs=set()
for f in glob.glob('jc/*.html'):
    if f.endswith('_state.html'): continue
    slugs|=set(re.findall(r'"url":"https://www\.jointcommerce\.com/dispensaries/([a-z0-9\-]+)"',open(f).read()))
# STIIIZY's own retail stores (Ferndale, Kalamazoo, Battle Creek) via state city pages
for c in ('ferndale','kalamazoo','battle-creek'):
    curl(f'https://www.jointcommerce.com/dispensaries/state/michigan/{c}',f'jc/own_{c}.html')
    slugs|={x for x in re.findall(r'"url":"https://www\.jointcommerce\.com/dispensaries/([a-z0-9\-]+)"',open(f'jc/own_{c}.html').read()) if x.startswith('stiiizy')}
open('jcslugs.txt','w').write('\n'.join(sorted(slugs)))
print('cities',len(cities),'stores',len(slugs))
def g(s): curl(f'https://www.jointcommerce.com/dispensaries/{s}/menu?brand={B}',f'jcs/{s}.html')
with cf.ThreadPoolExecutor(8) as ex: list(ex.map(g,sorted(slugs)))
for f in glob.glob('jcs/*.html'):
    if '__p' in f: continue
    t=open(f).read(); slug=os.path.basename(f)[:-5]
    m=re.search(r'Showing 1 to (\d+) of (\d+)',t)
    if m and int(m.group(2))>int(m.group(1)):
        n=-(-int(m.group(2))//int(m.group(1)))
        for p in range(2,n+1): curl(f'https://www.jointcommerce.com/dispensaries/{slug}/menu?brand={B}&page={p}',f'jcs/{slug}__p{p}.html')
