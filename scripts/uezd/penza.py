"""Карта мест исхода семьи в Пензенской губернии: окрестности Молчанова (Краснослободский у.) и Семилея (Саранский у.).

  python3 scripts/uezd/penza.py crops РАБОЧИЙ_КАТАЛОГ    — нарезать листы на фрагменты для чтения подписей
  python3 scripts/uezd/penza.py build [--show]            — собрать public/maps/penza.json

Листы: межевая карта Менде (1860-е, 2 версты в дюйме) и уездные карты 1881 г. (5 вёрст в дюйме); сканы — с etomesto.com,
в репозиторий не кладём. Рядом лежат penza_gazetteer.json (населённые пункты OpenStreetMap двух районов) и
penza_readings.json (подписи, прочитанные с фрагментов: название, второе название, число дворов, пиксели значка).
Привязка листов не вводится вручную: по совпавшим названиям подбирается сдвиг и масштаб листа (перебор пар), затем
аффинное преобразование. Село, найденное на современной карте, ставится на современное место; не найденное — по
привязке листа (k = 4, место приблизительное); неуверенные прочтения помечаются в q и на карте не подписываются.
"""
import sys, os, json, math, re, itertools
HERE = os.path.dirname(os.path.abspath(__file__)) + '/'
sys.path[:0] = [HERE]
import numpy as np
from names import parts, sim, best_sim

AREAS = {
    'molch': {'title': 'Молчаново', 'center': (43.643104, 54.564272), 'box': (54.36, 43.33, 54.76, 43.95)},
    'semil': {'title': 'Семилей', 'center': (45.334722, 53.943611), 'box': (53.78, 45.03, 54.10, 45.67)},
}
# лист → (эпоха, район, файл в рабочем каталоге, область листа в пикселях, масштаб фрагмента, примерно км на пиксель)
SHEETS = {
    'm_IV4':  ('1865', 'molch', 'mende/pg/s8-000.jpg',  (800, 100, 3351, 3300), 0.62, 0.00711),
    'm_IV5':  ('1865', 'molch', 'mende/pg/s9-000.jpg',  (0, 100, 2000, 3300), 0.62, 0.00711),
    'm_III4': ('1865', 'molch', 'mende/pg/s5-000.jpg',  (800, 1950, 3309, 3384), 0.62, 0.00711),
    'm_III5': ('1865', 'molch', 'mende/pg/s6-000.jpg',  (0, 1950, 2000, 3399), 0.62, 0.00711),
    'm_VII9': ('1865', 'semil', 'mende/pg/s40-000.jpg', (1360, 0, 3261, 3349), 0.62, 0.00711),
    'm_VII10': ('1865', 'semil', 'mende/pg/s41-000.jpg', (0, 0, 2610, 3380), 0.62, 0.00711),
    'u_kras': ('1881', 'molch', 'u1881/krasnoslobodskiy-1881.jpg', (780, 1640, 2660, 3520), 1.15, 0.016),
    'u_sar':  ('1881', 'semil', 'u1881/saranskiy-1881.jpg', (1880, 4120, 3760, 6000), 1.15, 0.016),
}
ERAS = ['1865', '1881']
MARGIN = 30

def tiles(box, tmax, overlap):
    x0, y0, x1, y1 = box
    def cuts(a, b):
        n = max(1, math.ceil((b - a - overlap) / (tmax - overlap)))
        size = (b - a + (n - 1) * overlap) / n
        return [(round(a + i * (size - overlap)), round(a + i * (size - overlap) + size)) for i in range(n)]
    return [(cx[0], cy[0], cx[1], cy[1]) for cy in cuts(y0, y1) for cx in cuts(x0, x1)]

def crops(work):
    from PIL import Image, ImageDraw
    Image.MAX_IMAGE_PIXELS = None
    out = work + '/penza/crops/'; os.makedirs(out, exist_ok=True)
    index = {}
    for sid, (era, area, path, box, scale, _) in SHEETS.items():
        im = Image.open(work + '/maps/penza/' + path).convert('RGB')
        tmax = 2000 if sid.startswith('m_') else 1150      # перекрытие — чтобы длинная подпись целиком попала хотя бы в один фрагмент
        for k, (x0, y0, x1, y1) in enumerate(tiles(box, tmax, 420 if sid.startswith('m_') else 300)):
            c = im.crop((x0, y0, x1, y1)); c = c.resize((round(c.width * scale), round(c.height * scale)), Image.LANCZOS)
            page = Image.new('RGB', (c.width + MARGIN, c.height + MARGIN), 'white'); page.paste(c, (MARGIN, MARGIN))
            d = ImageDraw.Draw(page, 'RGBA')
            for x in range(0, c.width, 100):                    # разметка в пикселях самого фрагмента
                d.line((x + MARGIN, MARGIN - (9 if x % 200 == 0 else 5), x + MARGIN, MARGIN), fill=(200, 0, 0, 255))
                if x % 200 == 0:
                    d.text((x + MARGIN + 2, 2), str(x), fill=(200, 0, 0, 255)); d.line((x + MARGIN, MARGIN, x + MARGIN, page.height), fill=(200, 0, 0, 38))
            for y in range(0, c.height, 100):
                d.line((MARGIN - (9 if y % 200 == 0 else 5), y + MARGIN, MARGIN, y + MARGIN), fill=(200, 0, 0, 255))
                if y % 200 == 0:
                    d.text((1, y + MARGIN + 2), str(y), fill=(200, 0, 0, 255)); d.line((MARGIN, y + MARGIN, page.width, y + MARGIN), fill=(200, 0, 0, 38))
            name = f'{sid}_{k + 1}'
            page.save(out + name + '.jpg', quality=88)
            index[name] = {'sheet': sid, 'era': era, 'area': area, 'x0': x0, 'y0': y0, 'scale': scale, 'w': c.width, 'h': c.height}
            print(name, page.size)
    json.dump(index, open(work + '/penza/crops/index.json', 'w'), indent=1)


# ── сборка ────────────────────────────────────────────────────────────────────
from difflib import SequenceMatcher
# рамки прочитанных участков [запад, юг, восток, север] — те же, что PENZA_AREAS в src/model/atlas.ts
BOX = {'molch': (43.41, 54.42, 43.89, 54.71), 'semil': (45.10, 53.83, 45.57, 54.06)}
KM_TOL = {'1865': 1.3, '1881': 3.2}        # насколько значок на листе может отстоять от современного села
# прочтения, исправленные после сверки с листом глазами: (эпоха, как прочитано) → как напечатано; None — убрать
FIX = {('1865', 'Семилей'): 'Семелей', ('1865', 'Новотяловка'): 'Новотяговка', ('1881', 'Повотяговка'): 'Новотяговка', ('1865', 'Молчанова'): 'Молчанова',
       ('1865', 'Карлина'): 'Карлина', ('1865', 'Дарьевка'): 'Дарьевка', ('1865', 'Чукалы'): 'Чукалы', ('1881', 'Ямская'): None,
       # вторая сверка: все спорные подписи просмотрены в полном разрешении
       ('1865', 'Ковылай'): 'Ковыляй', ('1865', 'Проказна'): 'Проказна', ('1865', 'Бурти'): 'Буртас', ('1865', 'Пильшки'): 'Пурдышки', ('1865', 'Вачына'): 'Вачеева',
       ('1865', 'Русские Малые Пошаты'): 'Русские Малые Пошаты', ('1865', 'Пелюшина'): 'Полочина', ('1865', 'Айкеева'): 'Адаева', ('1865', 'Аткина'): 'Адаево',
       ('1865', 'Дайкина'): 'Дашкина', ('1865', 'Гумасева'): 'Тумасова', ('1865', 'Гриньяка'): 'Гремячка', ('1865', 'Зиновканский'): 'Зиновканский',
       ('1865', 'Конзашева'): ('Кривашева', 'Починок'), ('1865', 'Маскинка'): 'Матвеевка', ('1865', 'Чекаева', 'Канавкин'): ('Чекашева', None), ('1865', 'Подгорный'): 'Подгорный',
       ('1865', 'Аракчеево'): 'Аракчеево', ('1865', 'Девичий Рукав'): 'Девичий Рукав', ('1865', 'Казачий'): 'Казачий', ('1865', 'Русская-Маскина'): 'Русская-Маскина',
       ('1865', 'Грачевки'): 'Грачовки', ('1865', 'Ст. Пичингуш'): 'Ст. Пичингуш', ('1865', 'Ермоловка'): 'Ермоловка', ('1865', 'Покровская'): 'Покровская',
       ('1865', 'Сергиевский выселок'): 'Сергиевский выселок', ('1865', 'Чубарова'): 'Чубарова',
       ('1881', 'Девичий Ружъ'): 'Девичий Рукав', ('1881', 'Еникова'): 'Еникова', ('1881', 'Карина'): 'Карина', ('1881', 'Проказна'): 'Проказна', ('1881', 'Созелянка'): 'Созелянка',
       ('1881', 'Турнаева'): 'Тумасова', ('1881', 'Усилова'): None, ('1881', 'Чекаеви'): 'Чекаевы', ('1881', 'Жмакино'): 'Жмакино', ('1881', 'Сергиева'): 'Сергиевский выселок',
       ('1881', 'Матв.'): 'Матв.', ('1881', 'Чикамева'): 'Чикашева'}
# то же селение под другим названием: старое название с листа → современные сёла (берётся ближайшее, если оно рядом со значком)
SAME = {'Черновской': ['Черновские Выселки'], 'Полянский': ['Русско-Полянские Выселки'], 'Зиновканский': ['Зиновские Выселки'], 'Подгорный': ['Беликовские Выселки'],
        'Парки': ['Русские Парки'], 'Тумасова': ['Тумсово'], 'Адаева': ['Татарское Адаево'], 'Адаево': ['Русское Адаево'], 'Пурдышки': ['Пурдошки'], 'Грачовки': ['Грачевник'], 'Кривашева': ['Кривошеево'], 'Матв.': ['Матвеево'], 'Девичий Рукав': ['Стародевичье'], 'Девичий Ружъ': ['Стародевичье'],
        'Русская-Маскина': ['Русское Маскино'], 'Морд. Маскина': ['Мордовское Маскино'], 'Ст. Пичингуш': ['Старые Пичингуши'], 'Горяши': ['Старые Горяши'], 'Вачына': ['Вачеевка'],
        'Пелюшина': ['Полочино'], 'Рус. Пошаты': ['Старые Русские Пошаты'], 'Морд. Пошаты': ['Большие Мордовские Пошаты'], 'Курдышки': ['Пурдошки'], 'Проказна': ['Рощино'],
        'Шурыгина': ['Шурбино'], 'Карина': ['Русское Корино'], 'Канарова': ['Комаровка'], 'Салиц': ['Селищи'], 'Усилова': ['Тустатово'], 'Еникова': ['Енаково'],
        'Конзашева': ['Кривошеево'], 'Созелятка': ['Сузелятка'], 'Созелянка': ['Сузелятка'], 'Хлыстовка': ['Краснополье'], 'Гриньяка': ['Гремячево'],
        'Никольское': ['Никольская Пестровка'], 'Знаменское': ['Знаменская Пестровка'], 'Турдаково': ['Новые Турдаки', 'Старые Турдаки'], 'Русский Умысь': ['Дворянский Умыс'], 'Русский Умыс': ['Дворянский Умыс']}
# прочтение расходится с известным названием селения — показываем точкой без подписи
DOUBT = {('1881', 'Курдышки'), ('1881', 'К. Кадыш'), ('1881', 'Потякина'), ('1881', 'Заберегова'), ('1881', 'Кривоша'), ('1881', 'Ликень')}
# число дворов показываем только там, где оно сверено с листом глазами
DVOR = {'Адаева': {71}, 'Тумасова': {14}, 'Дашкина': {25}, 'Зиновканский': {34}, 'Кривашева': {17}, 'Матвеевка': {30}, 'Грачовки': {25}, 'Покровская': {45}, 'Сергиевский выселок': {5},
        'Проказна': {49}, 'Ковыляй': {60}, 'Буртас': {20}, 'Гремячка': {21}, 'Русские Малые Пошаты': {58},
        'Семелей': {135}, 'Новотяговка': {37}, 'Турдаково': {127}, 'Абрамовка': {4}, 'Дарьевка': {50}, 'Карлина': {17}, 'Чекаева': {64}, 'Ямская Слобода': {46},
        'Созелятка': {40}, 'Булаево': {93}, 'Полянки': {2}, 'Черная': {19}, 'Чукалы': {38}, 'Горяшинский': {33}, 'Симбухино': {21}}

def norm(t): return re.sub(r'[^а-я]', '', t.lower().replace('ё', 'е'))
def like(a, b):
    """Сходство названий: по основе (окончания и приставки не в счёт) или по буквам целиком — для описок первой буквы."""
    s = sim(a, b)
    (_, ma), (_, mb) = parts(a), parts(b)
    if not (ma and mb and not (ma & mb)):
        r = SequenceMatcher(None, norm(a), norm(b)).ratio()
        if r >= 0.84: s = max(s, r)
    return s
def names_of(it): return [it['label']] + ([it['alt']] if it.get('alt') else [])
def best_like(it, names): return max((like(a, n) for a in names_of(it) for n in names if n), default=0.0)

def build(show):
    gaz = json.load(open(HERE + 'penza_gazetteer.json', encoding='utf-8'))
    for g in gaz: g['names'] = [g['name']] + [v.strip() for v in re.split(r'[;,]', g['old']) if v.strip()]
    read = json.load(open(HERE + 'penza_readings.json', encoding='utf-8'))
    placed = []                                     # {'era','area','label','alt','kind','dvor','sure','lon','lat'}
    for sid, (era, area, _, _, _, nominal) in SHEETS.items():
        lon0, lat0 = AREAS[area]['center']; kx, ky = 111.32 * math.cos(math.radians(lat0)), 110.57
        G = [g for g in gaz if g['area'] == area]
        gq = np.array([((g['lon'] - lon0) * kx, (g['lat'] - lat0) * ky) for g in G])
        items = []
        for crop, c in read['crops'].items():
            if c['sheet'] != sid: continue
            for it in read['items'][crop]:
                lab = (it.get('label') or '').strip()
                key = (era, lab, it.get('alt')) if (era, lab, it.get('alt')) in FIX else (era, lab)
                if key in FIX:
                    if FIX[key] is None: continue
                    fix = FIX[key]
                    it = dict(it, sure=True, cut=bool(it.get('cut')) and era == '1881', **({'alt': fix[1]} if isinstance(fix, tuple) else {}))   # у обрезанной подписи 1881 года место значка ненадёжно
                    lab = fix[0] if isinstance(fix, tuple) else fix
                if it.get('x') is None or 'неразобр' in lab or '...' in lab or '…' in lab or len(parts(lab)[0]) < 3: continue
                if it.get('cut') and len(norm(lab)) < 5: continue
                items.append(dict(it, label=lab, px=c['x0'] + it['x'] / c['scale'], py=c['y0'] + it['y'] / c['scale']))
        # один пункт в нескольких перекрывающихся фрагментах: оставляем полную и уверенную запись
        uniq = []
        for it in sorted(items, key=lambda i: (bool(i.get('cut')), not i.get('sure', True), i.get('dvor') is None)):
            for u in uniq:
                if math.hypot(u['px'] - it['px'], u['py'] - it['py']) * nominal <= (1.2 if era == '1865' else 2.0) and (like(u['label'], it['label']) >= 0.75 or norm(u['label']).startswith(norm(it['label'])[:5])):
                    break
            else: uniq.append(it)
        items = uniq
        P = np.array([(it['px'], -it['py']) for it in items])
        pairs = [(i, j) for i, it in enumerate(items) for j, g in enumerate(G) if not it.get('cut') and (g['name'] in SAME.get(it['label'], ()) or best_like(it, g['names']) >= 0.86)]
        # привязка листа: перебор пар совпавших названий → сдвиг, масштаб и малый поворот; затем аффинная подгонка
        tol = 1.0 if era == '1865' else 2.4
        best = (0, None)
        for (i1, j1), (i2, j2) in itertools.combinations(pairs, 2):
            if i1 == i2 or j1 == j2: continue
            dp, dq = P[i2] - P[i1], gq[j2] - gq[j1]
            lp, lq = np.hypot(*dp), np.hypot(*dq)
            if lp * nominal < 4 or lq < 4: continue
            sc = lq / lp
            rot = math.atan2(dq[1], dq[0]) - math.atan2(dp[1], dp[0]); rot = (rot + math.pi) % (2 * math.pi) - math.pi
            if not (0.6 * nominal <= sc <= 1.6 * nominal) or abs(rot) > math.radians(15): continue
            c, s_ = sc * math.cos(rot), sc * math.sin(rot)
            M = np.array([[c, -s_], [s_, c]]); t = gq[j1] - M @ P[i1]
            res = {}
            for i, j in pairs:
                r = float(np.hypot(*(M @ P[i] + t - gq[j])))
                if r <= tol and r < res.get(i, (9, 0))[0]: res[i] = (r, j)
            if len(res) > best[0]: best = (len(res), (M, t, res))
        if not best[1]: print(f'!! {sid}: лист не привязан ({len(items)} подписей, {len(pairs)} совпадений)'); continue
        M, t, res = best[1]
        for _ in range(2):
            if len(res) < 4: break
            A = np.array([[*P[i], 1] for i in res]); B = np.array([gq[j] for _, j in res.values()])
            X, *_ = np.linalg.lstsq(A, B, rcond=None); M, t = X[:2].T, X[2]
            res = {}
            for i, j in pairs:
                r = float(np.hypot(*(M @ P[i] + t - gq[j])))
                if r <= tol and r < res.get(i, (9, 0))[0]: res[i] = (r, j)
        rms = math.sqrt(sum(r * r for r, _ in res.values()) / max(1, len(res)))
        print(f'{sid}: подписей {len(items)}, опорных {len(res)}, невязка {rms:.2f} км, масштаб {math.sqrt(abs(np.linalg.det(M))) * 1000:.1f} м/пикс')
        for it, p in zip(items, P):
            q = M @ p + t
            placed.append({'era': era, 'area': area, 'label': it['label'], 'alt': it.get('alt'), 'kind': (it.get('kind') or '').strip('. '), 'dvor': it.get('dvor'),
                           'sure': bool(it.get('sure', True)) and not it.get('cut'), 'cut': bool(it.get('cut')), 'lon': lon0 + q[0] / kx, 'lat': lat0 + q[1] / ky})
    def km(a, b): return math.hypot((a[0] - b[0]) * 111.32 * math.cos(math.radians((a[1] + b[1]) / 2)), (a[1] - b[1]) * 110.57)
    # к современным сёлам: ближайшее с похожим названием
    records, loose = {}, []
    for era in ERAS:
        cand = []
        for it in (p for p in placed if p['era'] == era):
            opts = [(1.0 if g['name'] in SAME.get(it['label'], ()) else best_like(it, g['names']), -km((it['lon'], it['lat']), (g['lon'], g['lat'])), g['n']) for g in gaz if g['area'] == it['area']]
            opts = [o for o in opts if o[0] >= 0.8 and -o[1] <= KM_TOL[era] * (1.4 if o[0] == 1.0 else 1)]
            cand.append((max(opts) if opts else None, it))
        taken = {}
        for o, it in sorted(cand, key=lambda c: (c[0] is None, tuple(-v for v in c[0][:2]) if c[0] else ())):
            if o and o[2] not in taken: taken[o[2]] = it; records.setdefault(o[2], {})[era] = it
            elif o and like(taken[o[2]]['label'], it['label']) >= 0.8: continue          # тот же пункт с соседнего листа
            else: loose.append(it)
    by_n = {g['n']: g for g in gaz}
    rest = []
    for it in sorted(loose, key=lambda i: (ERAS.index(i['era']), i['cut'])):
        pos = (it['lon'], it['lat'])
        # то же название у уже найденного села в другую эпоху
        hit = [(d, n, r) for n, r in records.items() if it['era'] not in r and (d := km(pos, (by_n[n]['lon'], by_n[n]['lat']))) <= 6
               and (s_ := max(best_like(it, names_of(v)) for v in r.values())) >= 0.8 and (d <= KM_TOL['1881'] or s_ >= 0.99)]   # значок мог быть приписан не той подписи
        if hit: min(hit, key=lambda h: h[0])[2][it['era']] = it; continue
        for o in rest:
            if it['era'] not in o and km(pos, o['pos']) <= KM_TOL['1881'] and max(best_like(it, names_of(v)) for k, v in o.items() if k != 'pos') >= 0.8:
                o[it['era']] = it; break
        else:
            dup = [o for o in rest if it['era'] in o and (s_ := like(o[it['era']]['label'], it['label'])) >= 0.8 and km(pos, o['pos']) <= (3.5 if s_ >= 0.99 else 1.2)]
            if not dup: rest.append({'pos': pos, it['era']: it})
    def entry(names, lon, lat, modern):
        box = BOX[next(iter(names.values()))['area']]
        if not (box[0] <= lon <= box[2] and box[1] <= lat <= box[3]): return None
        kinds = {v['kind'] for v in names.values()}
        def firm(era, v):       # спорное прочтение подтверждается современным названием или тем же названием на другом листе
            if (era, v['label']) in DOUBT: return False
            return v['sure'] or (modern is not None and like(v['label'], modern) >= 0.9) or any(like(v['label'], o['label']) >= 0.9 for k, o in names.items() if k != era)
        e = {'p': [round(float(lon), 5 if modern else 4), round(float(lat), 5 if modern else 4)], 'm': modern,
             'k': 4 if modern is None else 0 if 'г' in kinds else 1 if kinds & {'с', 'слоб'} else 3 if kinds <= {'выс', 'хут', 'мыза', 'отр'} else 2,
             'n': {era: v['label'] + (f" ({v['alt']})" if v.get('alt') and like(v['alt'], v['label']) < 0.8 else '') for era, v in names.items()}}
        q = [era for era, v in names.items() if not firm(era, v)]
        if modern is None and all(v['cut'] for v in names.values()): return None     # обрывок подписи на краю фрагмента
        if q: e['q'] = q
        d = {era: v['dvor'] for era, v in names.items() if v.get('dvor') in DVOR.get(v['label'], ())}
        if d: e['d'] = d
        return e
    places = [e for n, r in sorted(records.items()) if (e := entry(r, by_n[n]['lon'], by_n[n]['lat'], by_n[n]['name']))]
    places += [e for o in rest if (e := entry({k: v for k, v in o.items() if k != 'pos'}, *o['pos'], None))]
    ring = lambda b: [[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]], [b[0], b[1]]]
    out = HERE + '../../public/maps/penza.json'
    json.dump({'eras': ERAS, 'borders': {era: [ring(b) for b in BOX.values()] for era in ERAS}, 'places': places}, open(out, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('мест:', len(places), '| с современным селом:', sum(1 for p in places if p['m']), '| без пары:', sum(1 for p in places if not p['m']), '| на обоих листах:', sum(1 for p in places if len(p['n']) == 2), '|', os.path.getsize(out) // 1024, 'КБ')
    for era in ERAS: print(era, 'подписей:', sum(1 for p in places if era in p['n']), '| неуверенных:', sum(1 for p in places if era in p.get('q', [])))
    if show:
        for p in sorted(places, key=lambda p: (p['p'][0] > 44.5, p['m'] is None, p['m'] or '')):
            print(' ', (p['m'] or '—').ljust(26), p['k'], ' | '.join(f"{k}: {v}{'?' if k in p.get('q', []) else ''}" for k, v in p['n'].items()), p.get('d', ''), '' if p['m'] else p['p'])

if __name__ == '__main__':
    if sys.argv[1] == 'crops': crops(sys.argv[2].rstrip('/'))
    elif sys.argv[1] == 'build': build('--show' in sys.argv)
