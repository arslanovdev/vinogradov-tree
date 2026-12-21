import json, csv, re, sys, collections, os
sys.path.insert(0, os.path.dirname(__file__))
from fio import norm
D, OUT = sys.argv[1], sys.argv[2]
def stem(f): return re.sub(r'(а|ая|ий|ой)$','',f.lower().replace('ё','е'))
LOCAL=re.compile(r'Ф[её]доров(?:к|ск)|Бала-?\s?Четырман|Гончаровк|Денискин|Кирюшкин|Новос[её]лк|Каралачик|Юрматы|Батыров|Дедов|Юлдашев|Покровк|Кузьминовк|Верхнеяушев|Новояушев|Балыкл|Ижбуляк|Теняев|Гавриловк|Саитов|Акбулатов|Атяшев|Михайловк|Ключ[её]вк|Златоустовк|Зубов|Новософиевк|Ал[её]шкин|Вес[её]ловк|Мишкин|Разинк|Ермолаев|Орловк|Юрковк|Талачев|Базилев|Базелев|Ивановк|Петровк|Николаевк|Сергеевк|Ашкадар')
PUBLIC={'радий фаритович','владимир владимирович','рустэм закиевич','муртаза губайдуллович','путин','хабиров','медведев','мишустин','песков','шойгу','лавров','мурашко','володин','матвиенко','рахимов','хамитов','зеленский','байден','трамп','лукашенко','голикова','собянин','кадыров','назаров андрей','назаров андрей геннадьевич','попова анна','захарова мария','кириенко','белоусов','силуанов','набиуллина','шмыгаль','макрон','навальный'}
def is_public(fio):
    k=fio.lower().replace('ё','е')
    k=' '.join([re.sub(r'(ова|ева|ина)$',lambda m:m.group(1)[:-1],k.split()[0])]+k.split()[1:]) if k else k
    return k.split()[0] in PUBLIC or k in PUBLIC or ' '.join(k.split()[:2]) in PUBLIC
local_url={}
for l in open(D+'/articles.jsonl'):
    try: a=json.loads(l)
    except: continue
    if a.get('error'): continue
    rub=a['url'].split('/')[4] if a['url'].count('/')>4 else ''
    local_url[a['url']]=bool(LOCAL.search(a['title'])) or rub in ('novosti-rayona','localnews','o-tekh-kto-ryadom') or len(LOCAL.findall(a.get('text','')))>=2
rows=[]; agg={}
for l in open(D+'/ner.jsonl'):
    try: a=json.loads(l)
    except: continue
    ents=[]
    for p in a['pers']:
        if re.search(r'[A-Za-z0-9«»"]',p['raw']): continue
        try: r=norm(p['raw'])
        except Exception: r=None
        if not r: continue
        ents.append((r,p))
    full=[r for r,p in ents if r[2] and not r[2].endswith('.')]
    seen=set()
    for r,p in ents:
        fio,fam,im,ot=r
        if im.endswith('.') and fam:   # инициалы: ищем полное имя в той же статье
            ini=im.replace(' ','')
            for F in full:
                if F[1] and stem(F[1])==stem(fam) and (F[2][0]+'.'+(F[3][0]+'.' if F[3] else ''))[:len(ini)]==ini[:len(F[2][0]+'.'+(F[3][0]+'.' if F[3] else ''))]:
                    fio,fam,im,ot=F; break
        key=fio.lower().replace('ё','е')
        if key in seen: continue
        seen.add(key)
        ctx=re.sub(r'\s+',' ',p['ctx'])
        rows.append([fam,im,ot,fio,p['raw'],a['date'],a['title'],a['url'],ctx])
        g=agg.setdefault(key,{'fam':fam,'im':im,'ot':ot,'fio':fio,'urls':[],'dates':[]})
        g['urls'].append(a['url']); g['dates'].append(a['date'])
def links(u):
    if len(u)<=250: return ' | '.join(u)
    return ' | '.join(u[:250])+f' | … ещё {len(u)-250} (см. ashzori_persons_mentions.csv)'
for g in agg.values():
    g['local']=sum(1 for u in g['urls'] if local_url.get(u))
    g['public']=is_public(g['fio']) or g['local']==0
pubkeys={k for k,g in agg.items() if g['public']}
def sk(f,i,o): return (f=='' , f.lower().replace('ё','е'), i.lower().replace('ё','е'), o.lower().replace('ё','е'))
rows.sort(key=lambda r: sk(r[0],r[1],r[2])+(r[5],))
pubrows=[r for r in rows if r[3].lower().replace('ё','е') in pubkeys]
rows=[r for r in rows if r[3].lower().replace('ё','е') not in pubkeys]
H=['Фамилия','Имя (или инициалы)','Отчество','ФИО (нормализовано)']
with open(OUT+'/ashzori_persons_mentions.csv','w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f); w.writerow(H+['Как в тексте','Дата публикации','Заголовок','Ссылка','Контекст']); w.writerows(rows)
for fn,pub in (('ashzori_persons_index.csv',False),('ashzori_other_persons_index.csv',True)):
  with open(OUT+'/'+fn,'w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f); w.writerow(H+['Число статей','Из них о Фёдоровском районе','Первое упоминание','Последнее упоминание','Ссылки'])
    for g in sorted(agg.values(), key=lambda g: sk(g['fam'],g['im'],g['ot'])):
        if g['public']!=pub: continue
        w.writerow([g['fam'],g['im'],g['ot'],g['fio'],len(g['urls']),g['local'],min(g['dates']),max(g['dates']),links(g['urls'])])
with open(OUT+'/ashzori_other_persons_mentions.csv','w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f); w.writerow(H+['Как в тексте','Дата публикации','Заголовок','Ссылка','Контекст']); w.writerows(pubrows)
print(len(rows),'local mentions',len(pubrows),'other mentions',len(agg)-len(pubkeys),'local persons',len(pubkeys),'other persons')
