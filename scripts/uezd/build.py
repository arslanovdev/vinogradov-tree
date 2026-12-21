"""Сборка «своей» карты уезда (public/maps/uezd.json): подписи, прочитанные со старых листов, на современных координатах.

  python3 scripts/uezd/build.py [--show]

Входные данные лежат рядом:
  gazetteer.json — населённые пункты OpenStreetMap на территории уезда (номер, название, координаты);
  readings.json  — подписи, прочитанные с фрагментов трёх листов (1824, 1889, 1926): для листа 1926 — по меткам
                   современных сёл (markers) и отдельно пункты без пары (extra, пиксели скана); для 1824 и 1889 —
                   все пункты фрагмента (items: подпись, пиксели значка, номер современного села, если опознано);
  borders.json   — граница уезда, обведённая по листам 1824 и 1889 (borders.py).
Фрагменты для чтения нарезает crops.py (нужны сами сканы — в репозитории их нет); привязки листов — ../oldmaps/*.json.
Правила: село, опознанное на современной карте, ставится на современное место; неопознанное — по привязке листа
(приблизительно, k = 4); неуверенные прочтения помечаются в q и на карте не подписываются.
"""
import sys, json, glob, re, math, os
from difflib import SequenceMatcher
HERE = os.path.dirname(os.path.abspath(__file__)) + '/'
sys.path[:0] = [HERE, HERE + '..']
import numpy as np
from oldmap import Model, merc
from names import parts, sim, best_sim
R = HERE + '../oldmaps/'
OUT = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('--') else HERE + '../../public/maps/uezd.json'
gaz = {g['n']: g for g in json.load(open(HERE + 'gazetteer.json', encoding='utf-8'))}
READ = json.load(open(HERE + 'readings.json', encoding='utf-8'))
ERAS = [('1824', 's24', 'sterlitamak1824'), ('1889', 'u89', 'ufa1889'), ('1926', 'k26', 'kanton1926')]
def gnames(g): return [g['name']] + [v.strip() for v in re.split(r'[;,]', g['old']) if v.strip()]
def km(a, b): return math.hypot((a[0] - b[0]) * 111.32 * math.cos(math.radians((a[1] + b[1]) / 2)), (a[1] - b[1]) * 110.57)

records = {}      # n → {'names': {era: (label, sure)}}
loose = []        # {'lonlat', 'names': {era: (label, sure)}}
stats = {}
for era, pre, spec in ERAS:
    files = sorted(k for k in READ if k.startswith(pre + '_'))
    m = Model(json.load(open(R + spec + '.json', encoding='utf-8')))
    gpx = dict(zip(gaz, m.to_px(np.array([merc(g['lat'], g['lon']) for g in gaz.values()]))))
    scale = m.scale  # px/км
    matched, free = {}, []   # n → (label, sure, dist); free: (label, x, y, sure)
    bad = 0
    for f in files:
        d = READ[f]
        for mk in d.get('markers', []):
            if mk.get('label') and mk.get('n') in gaz:
                cur = matched.get(mk['n'])
                lab = mk['label'].strip(); cut = '…' in lab or '...' in lab
                if not cur or ('…' in cur[0] and not cut) or (mk.get('sure', True) and not cur[1] and not cut): matched[mk['n']] = (lab, bool(mk.get('sure', True)), 0.0)
        for it in d.get('extra', []) + d.get('items', []):
            lab = re.sub(r'ъ(?![а-яё])', '', (it.get('label') or '').strip())
            if len(lab) < 3 or it.get('x') is None or it.get('y') is None: continue
            if not parts(lab)[0]: continue                      # «м-ца», «х.» без имени
            x, y, sure, n = float(it['x']), float(it['y']), bool(it.get('sure', True)), it.get('n')
            if n in gaz:
                dist = float(np.hypot(*(gpx[n] - (x, y)))) / scale
                ok = dist <= (8.0 if era == '1926' else 13.0) and best_sim(lab, gnames(gaz[n])) >= 0.55
                if ok:
                    cur = matched.get(n)
                    if not cur or best_sim(lab, gnames(gaz[n])) > best_sim(cur[0], gnames(gaz[n])) + 0.05: 
                        if cur and cur[2] > 0: free.append((cur[0], *cur[3], cur[1]))
                        matched[n] = (lab, sure, dist, (x, y))
                    elif sim(lab, cur[0]) < 0.8: free.append((lab, x, y, sure))
                    continue
            free.append((lab, x, y, sure))
    # дубликаты на перекрытиях
    uniq = []
    for lab, x, y, sure in free:
        for u in uniq:
            if math.hypot(u[1] - x, u[2] - y) <= 2.2 * scale and sim(u[0], lab) >= 0.7: break
        else: uniq.append((lab, x, y, sure))
    # автопривязка свободных подписей к ещё не занятым сёлам рядом
    R_KM = {'1926': 2.0, '1889': 8.0, '1824': 12.0}[era]
    left = []
    for lab, x, y, sure in uniq:
        if any(sim(lab, v[0]) >= 0.8 and len(v) > 3 and math.hypot(v[3][0] - x, v[3][1] - y) <= 2.2 * scale for v in matched.values()): continue
        cands = [(best_sim(lab, gnames(g)), -float(np.hypot(*(gpx[n] - (x, y)))), n) for n, g in gaz.items()
                 if n not in matched and abs(gpx[n][0] - x) <= R_KM * scale and abs(gpx[n][1] - y) <= R_KM * scale]
        cands = [c for c in cands if c[0] >= (0.84 if era == '1926' else 0.88) and -c[1] <= R_KM * scale]
        if cands:
            s_, d_, n = max(cands); matched[n] = (lab, sure, -d_ / scale, (x, y))
        else: left.append((lab, x, y, sure))
    # сомнение помощника чаще про расстояние до значка, чем про чтение: совпало с современным названием — прочтение подтверждено
    for n, v in matched.items():
        s_ = best_sim(v[0], gnames(gaz[n]))
        if not v[1] and s_ < 0.5:
            # подпись стоит рядом с современным селом, но имя другое и привязка неуверенная: не объявляем их одним местом
            loose.append({'lonlat': (gaz[n]['lon'], gaz[n]['lat']), 'names': {era: (v[0], False)}, 'era': era}); continue
        records.setdefault(n, {'names': {}})['names'][era] = (v[0], v[1] or s_ >= 0.8)
    if left:
        ll = m.to_lonlat([(x, y) for _, x, y, _ in left])
        for (lab, x, y, sure), p in zip(left, ll): loose.append({'lonlat': (float(p[0]), float(p[1])), 'names': {era: (lab, sure)}, 'era': era})
    stats[era] = (len(files), len(matched), len(left), bad)

# свободные подписи: сначала к уже известным сёлам (совпало имя в другую эпоху), потом между собой
RANK = {'1926': 0, '1889': 1, '1824': 2}
rest = []
for L in sorted(loose, key=lambda l: RANK[l['era']]):
    era = L['era']; lab = L['names'][era][0]
    tol = 3.0 if era == '1926' else 8.0
    best = None
    for n, r in records.items():
        if era in r['names']: continue
        g = gaz[n]; d = km(L['lonlat'], (g['lon'], g['lat']))
        if d > tol: continue
        s = best_sim(lab, gnames(g) + [v[0] for v in r['names'].values()])
        if s >= 0.84 and (not best or (s, -d) > best[:2]): best = (s, -d, n)
    if best: records[best[2]]['names'][era] = L['names'][era]; continue
    for o in rest:
        if era in o['names']: continue
        if km(L['lonlat'], o['lonlat']) <= tol and max(sim(lab, v[0]) for v in o['names'].values()) >= 0.84:
            o['names'][era] = L['names'][era]; break
    else: rest.append({'lonlat': L['lonlat'], 'names': dict(L['names'])})

RK = {'city': 0, 'town': 0, 'village': 1, 'hamlet': 2, 'isolated_dwelling': 2, 'locality': 3}
places = []
for n, r in sorted(records.items()):
    g = gaz[n]
    e = {'p': [round(g['lon'], 5), round(g['lat'], 5)], 'm': g['name'], 'k': 3 if g['abandoned'] else RK[g['place']], 'n': {k: v[0] for k, v in r['names'].items()}}
    q = [k for k, v in r['names'].items() if not v[1]]
    if q: e['q'] = q
    places.append(e)
for o in rest:
    e = {'p': [round(o['lonlat'][0], 4), round(o['lonlat'][1], 4)], 'm': None, 'k': 4, 'n': {k: v[0] for k, v in o['names'].items()}}
    q = [k for k, v in o['names'].items() if not v[1]]
    if q: e['q'] = q
    places.append(e)
borders = json.load(open(HERE + 'borders.json')) if os.path.exists(HERE + 'borders.json') else {}

def outline(points, cell=2.0, grow=5, shrink=3):
    """Контур области, занятой точками (км-сетка: нарастить, сжать, обвести). Для листа без обведённой границы."""
    lon0, lat0 = np.mean([p[0] for p in points]), np.mean([p[1] for p in points])
    kx, ky = 111.32 * math.cos(math.radians(lat0)), 110.57
    xy = np.array([((p[0] - lon0) * kx, (p[1] - lat0) * ky) for p in points])
    pad = grow + 3
    ij = np.floor(xy / cell).astype(int); mn = ij.min(0) - pad; ij -= mn
    W, H = ij.max(0) + pad + 1
    g = np.zeros((W, H), bool); g[ij[:, 0], ij[:, 1]] = True
    def morph(a, r, f):
        out = a.copy()
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                if dx * dx + dy * dy > r * r: continue
                sh = np.roll(np.roll(a, dx, 0), dy, 1)
                out = f(out, sh)
        return out
    g = morph(g, grow, np.logical_or); g = morph(g, shrink, np.logical_and)
    # самая большая связная область
    lab = np.zeros(g.shape, int); best, cur = (0, 0), 0
    for i, j in zip(*np.nonzero(g)):
        if lab[i, j]: continue
        cur += 1; stack = [(i, j)]; lab[i, j] = cur; cnt = 0
        while stack:
            a, b = stack.pop(); cnt += 1
            for da, db in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                c, d = a + da, b + db
                if 0 <= c < W and 0 <= d < H and g[c, d] and not lab[c, d]: lab[c, d] = cur; stack.append((c, d))
        best = max(best, (cnt, cur))
    g = lab == best[1]
    nxt = {}
    for i, j in zip(*np.nonzero(g)):
        if not g[i, j - 1]: nxt[(i + 1, j)] = (i, j)
        if not g[i + 1, j]: nxt[(i + 1, j + 1)] = (i + 1, j)
        if not g[i, j + 1]: nxt[(i, j + 1)] = (i + 1, j + 1)
        if not g[i - 1, j]: nxt[(i, j)] = (i, j + 1)
    loops, seen = [], set()
    for start in nxt:
        if start in seen: continue
        loop, p = [], start
        while p not in seen and p in nxt: seen.add(p); loop.append(p); p = nxt[p]
        loops.append(loop)
    loop = max(loops, key=len)
    pts = np.array(loop, float)
    for _ in range(3):                                   # сглаживание ступенек сетки
        pts = (np.roll(pts, 1, 0) + 2 * pts + np.roll(pts, -1, 0)) / 4
    pts = pts[::3]
    ring = [[round(float((x + mn[0]) * cell / kx + lon0), 4), round(float((y + mn[1]) * cell / ky + lat0), 4)] for x, y in pts]
    return ring + [ring[0]]
p26 = [p['p'] for p in places if '1926' in p['n']]
if len(p26) > 200 and '1926' not in borders: borders['1926'] = outline(p26)
json.dump({'eras': [e[0] for e in ERAS], 'borders': borders, 'places': places}, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
for era, (nf, nm, nl, bad) in stats.items(): print(f'{era}: файлов {nf} (битых {bad}), привязано к сёлам {nm}, без пары {nl}')
print('всего мест:', len(places), '| с современным селом:', len(records), '| без пары:', len(rest), '| размер', os.path.getsize(OUT) // 1024, 'КБ')
for era, _, _ in ERAS: print(era, 'подписей:', sum(1 for p in places if era in p['n']))
both = sum(1 for p in places if len(p['n']) >= 2); print('есть в двух и более эпохах:', both, '| во всех трёх:', sum(1 for p in places if len(p['n']) == 3))
if '--show' in sys.argv:
    for nm in ('Фёдоровка', 'Алёшкино', 'Кузьминовка', 'Дедово', 'Базелево', 'Верхнеяушево', 'Стерлитамак', 'Талачево', 'Сергеевка', 'Ивановка', 'Николаевка', 'Мелеуз', 'Петровка'):
        for p in places:
            if p['m'] == nm and 54.8 < p['p'][0] < 56.2 and 52.9 < p['p'][1] < 53.9: print(' ', nm, p['p'], p['n'], p.get('q', ''))
