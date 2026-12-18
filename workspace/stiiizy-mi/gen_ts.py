import json
d=json.load(open('final.json'))
e=lambda s:json.dumps(s,ensure_ascii=False)
n=lambda x:str(int(x)) if x==int(x) else str(x)
H="const DEALS: Deal[] = [\n"+"\n".join("["+",".join([e(x['t']),e(x['n']),e(x['sz']),e(x['th']),n(x['p']),n(x['w']),str(x['pc']),n(x['g']),e(x['s']),e(x['c']),e(x['u'])])+"]," for x in d['items'])+"\n];"
open('data.ts','w').write(H+"\n")
print(len(H))
