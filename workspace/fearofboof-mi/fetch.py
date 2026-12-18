import re,glob,os,subprocess,json,html,concurrent.futures as cf
B='fear-of-boof'
os.makedirs('jc',exist_ok=True);os.makedirs('jcs',exist_ok=True)
for f in glob.glob('jc/*')+glob.glob('jcs/*'): os.remove(f)
def curl(u,out,t=45):
    for _ in range(3):
        r=subprocess.run(['curl','-sL','-m',str(t),'-A','Mozilla/5.0','-o',out,'-w','%{http_code}',u],capture_output=True,text=True)
        if r.stdout.strip()=='200': return True
    return False
for p in ["","/flower","/concentrates","/vapes","/pre-rolls","/edibles"]:
    curl(f'https://www.jointcommerce.com/brands/{B}{p}/michigan',f'jc/mi{p.replace("/","_")}.html')
h=open('jc/mi.html').read()
cities=sorted(set(re.findall(rf'href="/brands/{B}/michigan/([^"]+)"',h)))
for c in cities: curl(f'https://www.jointcommerce.com/brands/{B}/michigan/{c}',f'jc/city_{c}.html',30)
s=set()
for f in glob.glob('jc/*.html'): s|=set(re.findall(r'"url":"https://www\.jointcommerce\.com/dispensaries/([a-z0-9\-]+)"',open(f).read()))
open('jcslugs.txt','w').write('\n'.join(sorted(s)))
def g(sl): curl(f'https://www.jointcommerce.com/dispensaries/{sl}/menu?brand={B}',f'jcs/{sl}.html')
with cf.ThreadPoolExecutor(8) as ex: list(ex.map(g,sorted(s)))
for f in glob.glob('jcs/*.html'):
    if '__p2' in f: continue
    if re.search(r'Showing 1 to 100 of',open(f).read()):
        sl=os.path.basename(f)[:-5]
        curl(f'https://www.jointcommerce.com/dispensaries/{sl}/menu?brand={B}&page=2',f'jcs/{sl}__p2.html')
print('slugs',len(s),'cities',len(cities))
