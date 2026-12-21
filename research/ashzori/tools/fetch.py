import re, json, html, sys, os, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
D=sys.argv[1]
urls=[]
for f in ['matters.xml','matters2.xml','matters3.xml']:
    urls+=re.findall(r'<loc>([^<]*)</loc>',open(os.path.join(D,f)).read())
out=os.path.join(D,'articles.jsonl')
done=set()
if os.path.exists(out):
    for l in open(out):
        try: done.add(json.loads(l)['url'])
        except: pass
todo=[u for u in urls if u not in done]
print(len(urls),'total',len(todo),'todo',flush=True)
def get(u):
    for a in range(3):
        try:
            r=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=30)
            return r.read().decode('utf-8','replace')
        except Exception as e:
            err=str(e); time.sleep(2+a*3)
    return None
def parse(u,s):
    title=date=desc=''
    for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>',s,re.S):
        try:
            for d in json.loads(m) if m.strip().startswith('[') else [json.loads(m)]:
                if d.get('@type') in ('Article','NewsArticle'):
                    title=d.get('headline',''); date=d.get('datePublished',''); desc=d.get('description','')
        except: pass
    i=s.find('class="_block_'); j=s.find('_readus_',i)
    body=s[i:j] if i>0 else ''
    body=re.sub(r'<script.*?</script>|<style.*?</style>','',body,flags=re.S)
    body=re.sub(r'<br\s*/?>|</p>|</div>',"\n",body)
    body=html.unescape(re.sub(r'<[^>]+>','',body))
    body=re.sub(r'[ \t\xa0]+',' ',body); body=re.sub(r'\n\s*\n+','\n',body).strip()
    return {'url':u,'title':title,'date':date[:10],'desc':desc,'text':body}
def work(u):
    s=get(u)
    return parse(u,s) if s else {'url':u,'error':1}
with open(out,'a') as fo, ThreadPoolExecutor(6) as ex:
    n=0
    for r in ex.map(work,todo):
        fo.write(json.dumps(r,ensure_ascii=False)+"\n"); n+=1
        if n%1000==0: print(n,flush=True); fo.flush()
print('done')
