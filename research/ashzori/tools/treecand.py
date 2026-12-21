import json, csv, re, sys, os, collections
sys.path.insert(0, os.path.dirname(__file__))
D, OUT = sys.argv[1], sys.argv[2]
csv.field_size_limit(10**9)
E=lambda w: w.lower().replace('ё','е')
def stem(f): return re.sub(r'(а|ая|ий|ой)$','',E(f))
tree=json.load(open(D+'/tree_people.json'))
T=[]
for p in tree:
    parts=p['name'].split()
    if len(parts)<2: continue
    fam=parts[-1]; im=parts[0]; ot=parts[1] if len(parts)==3 else ''
    T.append(dict(id=p['id'],fam=fam,im=im,ot=ot,name=p['name'],birt=p['birt'],deat=p['deat']))
stems={stem(t['fam']) for t in T if re.fullmatch(r'[А-ЯЁ][а-яё]+',t['fam']) and not re.search(r'(вна|вич)$',t['fam'])}|{'логинов','бекин'}
HIST=re.compile(r'Велик\w+ Отечествен|войн[аеуы]|фронт|ветеран|погиб|пропал без вести|родил(?:ся|ась) в 19[0-5]\d|19[0-4]\d год|колхоз|раскулач|Книг\w+ памяти|бессмертн|участник|труженик тыла|воспомин|родословн|предк|прадед|прабабушк|дед\w* |бабушк\w* ',re.I)
LOCAL=re.compile(r'Ф[её]доров(?:к|ск)|Кузьминовк|Верхнеяушев|Ивановк|Ал[её]шкин|Талачев|Базилев|Базелев|Николаевк|Петровк|Покровк|Сергеевк|Яковлевк')
arts={}
for l in open(D+'/articles.jsonl'):
    a=json.loads(l)
    if a.get('error'): continue
    a['text']=re.sub(r'^class="_block_[^"]*">','',a['text']); arts[a['url']]=a
rows=[]
def add(u,fio,raw,ctx):
    a=arts[u]; full=a['title']+'\n'+a['text']
    f=fio.split()[0] if fio else raw.split()[-1]
    st=stem(f)
    match=[];score=0
    for t in T:
        if stem(t['fam'])!=st: continue
        rest=' '.join(fio.split()[1:])
        rt=E(rest).split()
        im_ok = bool(t['im']) and bool(rt) and rt[0]==E(t['im'])
        ot_ok = bool(t['ot']) and len(rt)>1 and rt[1]==E(t['ot'])
        ini = re.fullmatch(r'([А-ЯЁ])\. ?(?:([А-ЯЁ])\.)?',rest)
        if ini and t['im'] and E(ini.group(1))==E(t['im'][0]) and (not ini.group(2) or (t['ot'] and E(ini.group(2))==E(t['ot'][0]))):
            match.append(f"{t['id']} {t['name']} (по инициалам)"); score=max(score,2)
        elif im_ok and ot_ok: match.append(f"{t['id']} {t['name']}"); score=max(score,4)
        elif im_ok: match.append(f"{t['id']} {t['name']} (имя совпадает, отчества нет/иное)"); score=max(score,2)
    hist=bool(HIST.search(ctx)) ; loc=bool(LOCAL.search(full))
    score+= (2 if hist else 0) + (1 if loc else 0)
    rows.append([score,'; '.join(match),fio or raw,raw,a['date'],a['title'],u,'да' if loc else '','да' if hist else '',ctx])
# NER-based
seen=set()
for fn in ('ashzori_persons_mentions.csv','ashzori_other_persons_mentions.csv'):
    for r in list(csv.reader(open(OUT+'/'+fn,encoding='utf-8-sig')))[1:]:
        fam,im,ot,fio,raw,date,title,url,ctx=r
        if fam and stem(fam) in stems:
            seen.add((url,stem(fam))); add(url,fio,raw,ctx)
# regex fallback (surname mentioned without NER hit)
for st in sorted(stems):
    rx=re.compile(r'(?<![А-Яа-яЁё])'+st.capitalize().replace('е','[её]',1 if 'ё' in st else 0)+r'(?:а|у|ым|ой|е|ою|ых|ыми|ы|ом|ой|ую|ая)?(?![А-Яа-яЁё])')
    for u,a in arts.items():
        if (u,st) in seen: continue
        full=a['title']+'\n'+a['text']
        m=rx.search(full)
        if m:
            seen.add((u,st))
            add(u,'',m.group(0),full[max(0,m.start()-200):m.end()+200].replace('\n',' '))
rows.sort(key=lambda r:(-r[0], E(r[2]), r[4]))
with open(OUT+'/ashzori_tree_candidates.csv','w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f); w.writerow(['Балл','Совпадение с персоной древа','ФИО (нормализовано)','Как в тексте','Дата','Заголовок','Ссылка','Статья о районе/сёлах линии','Исторический контекст','Контекст'])
    w.writerows(rows)
print(len(rows)); 
c=collections.Counter(r[0] for r in rows); print(sorted(c.items()))
