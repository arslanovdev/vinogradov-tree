import re, pymorphy3
M=pymorphy3.MorphAnalyzer()
INIT=re.compile(r'^([А-ЯЁ])\.(?:\s*([А-ЯЁ])\.)?$')
STOP={'героя','герой','герою','героем','генерал','генерала','капитан','полковник','майор','лейтенант','сержант','рядовой','святой','святого','святителя','улица','улицы','имени','им.','директор','глава','главы','учитель','врач','господин','товарищ','тов.','мама','папа','бабушка','дедушка','сын','дочь'}
def cap(w): return '-'.join(p[:1].upper()+p[1:].lower() for p in w.split('-'))
_PC={}
def parses(w):
    if w not in _PC:
        ps=M.parse(w); sg=[q for q in ps if 'plur' not in q.tag and 'voct' not in q.tag]
        _PC[w]=sg
    return _PC[w]
def indict(q): return type(q.methods_stack[0][0]).__name__=='DictionaryAnalyzer'
def kind(w):
    ps=parses(w)
    if re.search(r'(ов|ев|ёв)(а|у|ым|ой|е|ою)?$',w.lower()) and len(w)>4:
        if not any('Patr' in q.tag for q in ps):
            sp=[q for q in ps if 'Surn' in q.tag]
            return 'surn',(sp[0] if sp else (ps[0] if ps else None))
    if not ps: return 'unk',None
    for p in ps:
        if 'Patr' in p.tag: return 'patr',p
    for p in ps:
        if 'Name' in p.tag: return 'name',p
    for p in ps:
        if 'Surn' in p.tag: return 'surn',p
    return 'unk',ps[0]
def gender_of(w,k,p):
    lw=w.lower()
    if k=='patr':
        if re.search(r'(вн|чн|ичн)[аыеуой]{0,2}$|овны|евны|ична',lw): return 'femn'
        return 'masc'
    if p is not None and 'femn' in p.tag: return 'femn'
    if p is not None and 'masc' in p.tag: return 'masc'
    return None
def to_nom(w,k,p,g):
    lw=w.lower()
    if k=='name' and g=='femn' and lw.endswith('ии'): return cap(lw[:-1]+'я')
    if any('nomn' in q.tag and 'sing' in q.tag and (g is None or g in q.tag) and ('Name' in q.tag or 'Patr' in q.tag) and ('Fixd' not in q.tag or not re.search(r'[иыеой]$',lw)) for q in parses(w)): return cap(w)
    if k=='name' and g=='femn' and re.search(r'[^и]и$',lw) and not any('Name' in q.tag and 'Fixd' not in q.tag for q in parses(w)): return cap(lw[:-1]+'я')
    if k in ('name','patr','surn'):
        cands=[q for q in parses(w) if ({'Name':'name','Patr':'patr','Surn':'surn'}.get(next((t for t in ('Patr','Name','Surn') if t in q.tag),''),'')==k)]
        for q in cands or ([p] if p is not None else []):
            f=q.inflect({'nomn',g} if g else {'nomn'}) or q.inflect({'nomn'})
            if f:
                r=f.word
                if g=='femn' and k=='name' and not r.endswith(('а','я','ь')):
                    lw=w.lower()
                    if lw.endswith('у'): r=lw[:-1]+'а'
                    elif lw.endswith('ю'): r=lw[:-1]+'я'
                    elif lw.endswith(('ой','ей')): r=lw[:-2]+('я' if lw.endswith('ей') else 'а')
                    elif lw.endswith(('ы','е')) : r=lw[:-1]+'а'
                return cap(re.sub(r'иа$','ия',r))
    if k=='name' and g=='femn':
        for a,b in (('ией','ия'),('ие','ия'),('ию','ия'),('ой','а'),('ей','я'),('у','а'),('ю','я'),('ы','а'),('е','а')):
            if lw.endswith(a) and len(lw)>3: return cap(lw[:-len(a)]+b)
    if k=='patr' and g=='femn':
        for a,b in (('ной','на'),('ну','на'),('ны','на'),('не','на')):
            if lw.endswith(a): return cap(lw[:-len(a)]+b)
    return cap(w)
def surname_nom(w,g,case=None):
    lw=w.lower()
    m=re.match(r'^(.+(?:ов|ев|ёв|ин|ын))(ых|ы|ыми|ым)$',lw)
    if m and len(m.group(1))>3: return cap(m.group(1)+('а' if g=='femn' else ''))
    if re.search(r'(ого|его)$',lw) and len(lw)>5:
        for q in parses(w):
            if 'ADJF' in q.tag or 'Surn' in q.tag:
                f=q.inflect({'nomn','masc','sing'})
                if f: return cap(f.word)
    if g=='masc' and case in ('gent','accs','datv','ablt','loct'):
        for suf in {'gent':('а','я'),'accs':('а','я'),'datv':('у','ю'),'ablt':('ом','ем','ым'),'loct':('е',)}[case]:
            if lw.endswith(suf) and not re.search(r'(ов|ев|ин|ын)'+suf+'$',lw) and len(lw)>len(suf)+2:
                base=lw[:-len(suf)]
                if suf in ('я','ю','ем') and not base.endswith(('и','й')): base+='ь'
                if re.search(r'[бвгджзклмнпрстфхцчшщь]$',base): return cap(base)
    ps=[q for q in parses(w) if 'Surn' in q.tag]
    for q in ps:
        f=q.inflect({'nomn',g}) if g else q.inflect({'nomn'})
        if f: return cap(re.sub(r'(ов|ев|ин)ый$',r'\1',f.word))
    # heuristic for -ов/-ев/-ин surnames
    for suf,m,fm in [('овой','ов','ова'),('евой','ев','ева'),('иной','ин','ина'),('ыной','ын','ына'),('ова','ов','ова'),('ева','ев','ева'),('ина','ин','ина'),('ову','ов','ова'),('еву','ев','ева'),('ину','ин','ина'),('овым','ов','ов'),('евым','ев','ев'),('иным','ин','ин'),('ове','ов','ов'),('ине','ин','ин'),('ым','',''),('ой','ая','ая'),('ую','ая','ая')]:
        if lw.endswith(suf) and len(lw)>len(suf)+2:
            base=lw[:-len(suf)]
            if suf in ('ова','ева','ина') and g!='femn': return cap(base+m)
            return cap(base+(fm if g=='femn' else m))
    return cap(w)
def E(w): return w.lower().replace('ё','е')
import json as _j, os as _o
_PL=set()
try:
    for w in _j.load(open(_o.path.join(_o.path.dirname(__file__),'..','ashzori','places.json'))):
        if any('Name' in q.tag for q in M.parse(w)) or len(w)<4: continue
        if any(('Surn' in q.tag) and indict(q) for q in M.parse(w)): continue
        e=E(w); _PL.add(e)
        st=re.sub(r'(ский|ская|ское|ского|ской|ка|ки|ке|ку|о|а|ы|и|е)$','',e)
        if len(st)>=5 and not re.search(r'(ов|ев|ин|ын)$',st): _PL.add(st)
except FileNotFoundError: pass
def is_place(t):
    k=E(t)
    if k in _PL: return True
    if SURN_RX.search(k): return False
    for part in k.split('-'):
        for n in range(max(5,len(part)-3),len(part)+1):
            if part[:n] in _PL: return True
    return False
SURN_RX=re.compile(r'(ов|ев|ёв|ин|ын|ский|цкий|ова|ева|ёва|ина|ына|ская|цкая|овой|евой|иной|ыной|ской|цкой|ову|еву|ину|ым|овым|евым|иным|ове|еве|ине|ых|ко|ук|юк|ич|дзе|швили|ян|уллин|уллина|уллиной|уллину)$')
FEM_SURN=re.compile(r'(овой|евой|ёвой|иной|ыной|ской|цкой|ая)$')
MASC_SURN=re.compile(r'(овым|евым|ёвым|иным|ыным|ским|цким|ий)$')
def norm(raw):
    s=re.sub(r'\s+',' ',raw.split('(')[0]).strip(' -–,.;:')
    s=re.sub(r'([А-ЯЁ])\.\s*',r'\1. ',s).strip()
    toks=[t for t in s.split(' ') if t and t.lower() not in STOP]
    inits=[];info=[]
    for t in toks:
        if re.fullmatch(r'[А-ЯЁ]\.',t): inits.append(t); continue
        if '\n' in raw: return None
        if not re.fullmatch(r'[А-ЯЁ][А-ЯЁа-яё-]+',t) or (t.isupper() and len(t)>1): return None
        k,p=kind(t); info.append([t,k,p])
    if len(info)+(1 if inits else 0)<2 or len(info)>3 or len(inits)>2: return None
    if inits and len(info)!=1: return None
    # unknown tokens: one looking like a surname becomes surname, another becomes name
    unk=[x for x in info if x[1] in ('surn','unk')]
    if len(unk)>=2:
        sur=[x for x in unk if re.search(r'(ов|ев|ин|ын)(а|у|ым|ой|е)?$',E(x[0]))] or [x for x in unk if x[1]=='surn' and any('Surn' in q.tag and indict(q) for q in parses(x[0]))] or [x for x in unk if SURN_RX.search(E(x[0]))]
        keep=sur[0] if sur else unk[-1]
        for x in unk:
            if x is not keep and not any(y[1]=='name' for y in info): x[1]='name'
    names=[x for x in info if x[1]=='name']; patrs=[x for x in info if x[1]=='patr']
    others=[x for x in info if x[1] in ('surn','unk')]
    if patrs and not names and len(others)==1 and not inits and not SURN_RX.search(E(others[0][0])):
        others[0][1]='name'; names=[others[0]]; others=[]
    if not others and len(names)>1:
        # e.g. "Ильина Петра": the one looking like a surname is surname
        sur=[x for x in names if SURN_RX.search(E(x[0]))]
        if not sur and patrs:
            pi=info.index(patrs[0]); sur=[x for x in names if info.index(x)!=pi-1]
        if not sur:
            nd=[x for x in names if not any('Name' in q.tag and indict(q) for q in parses(x[0]))]
            sur=nd or [names[-1]]
        if sur: sur[-1][1]='surn'
        names=[x for x in info if x[1]=='name']; others=[x for x in info if x[1]=='surn']
    if len(names)>1 or len(patrs)>1 or len(others)>1: return None
    if any(is_place(t) for t,k,p in info): return None
    for t,k,p in ([] if patrs else names):
        ps=parses(t)
        if not any('Name' in q.tag for q in ps) and any(indict(q) and ('NOUN' in q.tag or 'ADJF' in q.tag or 'VERB' in q.tag) for q in ps):
            if any(t2 in q.tag for q in ps for t2 in ('VERB','PRTF','PRTS','GRND','ADJF','INFN')) or re.search(r'(ость|ние|ство|ция)$',E(t)): return None
            if patrs or not (others and SURN_RX.search(E(others[0][0])) and not re.search(r'(ская|ский|ской|ское)$',E(others[0][0]))): return None
    for t,k,p in others:
        if re.search(r'(ская|ский|ское|ской|ских)$',E(t)) and '-' in t: return None
        ps=parses(t)
        if any(indict(q) and 'Geox' in q.tag for q in ps) and not any('Surn' in q.tag and indict(q) for q in ps): return None
        if re.search(r'(овка|евка|ёвка|ово|ево|ыково|ышево)$',E(t)) and not any('Surn' in q.tag and indict(q) for q in ps) and not patrs: return None
    if not inits and not patrs and not any(any('Name' in q.tag for q in parses(t)) for t,k,p in names): 
        if not (names and others and SURN_RX.search(E(others[0][0]))): return None
    if not inits and not patrs and others:
        t0=others[0][0]
        guessed_ok = len(t0)<=14 and not re.match(r'(Баш|Рос|Гос|Мин|Агро|Сель|Респ|Мед|Пед|Уфим|Стерл)',t0) and not any(indict(q) and 'NOUN' in q.tag and 'inan' in q.tag for q in parses(t0) if 'Surn' not in q.tag and 'Name' not in q.tag)
        if not (SURN_RX.search(E(t0)) or any('Surn' in q.tag and indict(q) for q in parses(t0)) or guessed_ok): return None
    g=None
    for t,k,p in patrs: g=gender_of(t,k,p)
    if not g:
        for t,k,p in others:
            if FEM_SURN.search(t.lower().replace('ё','е')): g='femn'
            elif MASC_SURN.search(t.lower().replace('ё','е')): g='masc'
    CASES=('nomn','gent','datv','accs','ablt','loct')
    if not g and names and others:
        cand=[]
        for gg in ('masc','femn'):
            nc={c for q in parses(names[0][0]) if 'Name' in q.tag and gg in q.tag for c in CASES if c in q.tag} or {c for q in parses(names[0][0]) if 'Name' in q.tag for c in CASES if c in q.tag}
            sc={c for q in parses(others[0][0]) if 'Surn' in q.tag and gg in q.tag for c in CASES if c in q.tag}
            if nc & sc: cand.append(gg)
        if len(cand)==1: g=cand[0]
        elif len(cand)==2:
            ps=[q for q in parses(names[0][0]) if 'Name' in q.tag]
            nom=[q for q in ps if 'nomn' in q.tag]
            if nom: g='femn' if 'femn' in nom[0].tag else 'masc'
            elif ps: g='femn' if 'femn' in ps[0].tag else 'masc'
    if not g:
        for t,k,p in names:
            ps=[q for q in parses(t) if 'Name' in q.tag]
            gs={('femn' if 'femn' in q.tag else 'masc') for q in ps}
            nomg={('femn' if 'femn' in q.tag else 'masc') for q in ps if 'nomn' in q.tag and 'Fixd' not in q.tag}
            known=any(indict(q) for q in ps)
            if t.lower().endswith('ии'): g='femn'
            elif not known and (re.search(r'[ая]$',t.lower()) or t.lower().startswith('гул')) and not re.search(r'(улла|муса|иса|ата)$',t.lower()): g='femn'
            elif len(gs)==1: g=gs.pop()
            elif len(nomg)==1: g=nomg.pop()
            else:
                lw=t.lower()
                g='femn' if re.search(r'(а|я|у|ю|ой|ей|и|е)$',lw) and not re.search(r'(ия|ий|ея)$',lw) else 'masc'
                # ambiguous (Алии = Алия/Алий): look at surname
                for tt,kk,pp in others:
                    if re.search(r'(ова|ева|ина|ову|еву|ину)$',tt.lower()) and re.search(r'(а|и|у|е|ю|ой|ей)$',lw): g='femn'
    if not g:
        for t,k,p in others:
            if re.search(r'(ова|ева|ина|ына)$',t.lower()): g='femn'
        g=g or 'masc'
    case=None
    for t,k,p in names+patrs:
        ps=[q for q in parses(t) if ('Name' in q.tag or 'Patr' in q.tag) and g in q.tag]
        if any('nomn' in q.tag for q in ps): case='nomn'; break
        for c in ('gent','datv','ablt','accs','loct'):
            if ps and c in ps[0].tag: case=c
        if case: break
    fam=' '.join(surname_nom(t,g,case) for t,k,p in others)
    im=' '.join(to_nom(t,k,p,g) for t,k,p in names)
    ot=' '.join(to_nom(t,k,p,g) for t,k,p in patrs)
    if inits:
        if not fam: return None
        return (fam+' '+' '.join(inits)), fam, ' '.join(inits), ''
    return ' '.join(x for x in (fam,im,ot) if x), fam, im, ot
if __name__=='__main__':
    for x in ['Хаматханова Вадима Фаатовича','Альфину Гизатулловну','Р.Р. Ханнанова (Юрматы','Михаил Анатольевич','Ксюше Камышловой','Г. М. Бакиевой','Иван Алексеевич Савкин','Белова Анна Денисовна','Леонтий Агапович','Юрий Пашин','Ольга Маганёва','Рашита Хайруллина','Анну Турбину','Любовь Шлентову','Марат Миниярович Масагутов','Н.Т. Антошкина','Героя Ильина Петра','Олег Белов','Гульрайхан Бакиевой','Алии Ибрагимовой','Алия Ибрагимова','Манзуров','Подписалась','Денискино Кантимиров Ильдус','Венеры Муниировны','Лилии Кантимеровой','Зили Файзуллиной','Алсу Тятигачёвой','Пётр Леонтьевич Иванов','Балыклы Шарипова Регина','Башгосфилармонии Ахметова Х.','Башгоспедуниверситета Салават','Халисы Багаевой','Халиса Багаева','Башгосуниверситет Акмулла','Балыклах','Гульрайхан Бакиева','Бала-Четырманская ветврачя','Райля Бакирова','Рамзили Бакиевой','Алексея Борисовича Бернгарда','Уильямом Бернсом','Ивана Бережного','Люк Бессон','Михаил Петров','Александр Фёдоров','Роза Батырова','Пётр Денискин','Балыклы Регина','Бала-Четырман Иван','Покровка Иван','Григорию Березкину','Аслана Бжания','Павла Бережанского','Андрея Ковальчука']:
        print(x,'->',norm(x))
