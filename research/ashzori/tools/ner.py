import json, sys, re
from natasha import Segmenter, MorphVocab, NewsEmbedding, NewsMorphTagger, NewsNERTagger, NamesExtractor, Doc
seg=Segmenter(); mv=MorphVocab(); emb=NewsEmbedding(); mt=NewsMorphTagger(emb); nt=NewsNERTagger(emb)
src, out = sys.argv[1], sys.argv[2]
done=set()
try:
    for l in open(out):
        try: done.add(json.loads(l)['url'])
        except Exception: pass
except FileNotFoundError: pass
with open(out,'a') as fo:
    for l in open(src):
        try: a=json.loads(l)
        except Exception: break
        if a.get('error') or a['url'] in done: continue
        t=re.sub(r'^class="_block_[^"]*">','',a['text'])
        text=a['title']+'.\n'+t
        d=Doc(text); d.segment(seg); d.tag_morph(mt); d.tag_ner(nt)
        pers=[]
        for s in d.spans:
            if s.type!='PER': continue
            s.normalize(mv)
            # context: sentence-ish window
            ctx=text[max(0,s.start-150):s.stop+150].replace('\n',' ')
            pers.append({'raw':s.text,'norm':s.normal,'ctx':ctx})
        fo.write(json.dumps({'url':a['url'],'date':a['date'],'title':a['title'],'pers':pers},ensure_ascii=False)+"\n")
