import re,subprocess,sys,json
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36'
SIG={'Dutchie':r'dutchie\.com|dutchie-|DutchieImage|dutchieProduct|plus\.dutchie|embedded-menu','Jane':r'iheartjane|jane\.com/embed|janeapp|jane-frame|api\.iheartjane','Algolia':r'algolia',
 'Leafly':r'leafly\.com','Weedmaps':r'weedmaps\.com/embed|wm-embed|weedmaps\.com/dispensaries','Blaze':r'blaze\.me|blazepay|blaze-ecom','Treez':r'treez\.io|treez',
 'Tymber':r'tymber','POSaBIT':r'posabit','Meadow':r'getmeadow','Sweed':r'sweedpos|sweed\.','JointCommerce':r'jointcommerce','Dispense':r'dispenseapp|dispense\.io','Flowhub':r'flowhub','Cova':r'covasoft|cova\.','Buddy/Cannavate':r'hellobuddy|cannavate'}
for u in sys.argv[1:]:
  f='raw/sites/'+re.sub(r'[^a-z0-9]+','_',u.lower())[:80]+'.html'
  r=subprocess.run(['curl','-sL','-m','25','-A',UA,'-o',f,'-w','%{http_code} %{url_effective} %{size_download}',u],capture_output=True,text=True)
  try: s=open(f,errors='ignore').read()
  except: s=''
  hits={k:len(re.findall(v,s,re.I)) for k,v in SIG.items()}
  print(u,'->',r.stdout,{k:v for k,v in hits.items() if v}, 'captcha' if re.search(r'cf-chl|captcha|Just a moment',s,re.I) else '')
