"""Нарезка сканов на фрагменты для чтения подписей: python3 scripts/uezd/crops.py РАБОЧИЙ_КАТАЛОГ

В рабочем каталоге ожидаются сканы (пути — в MAPS ниже) и uezd/osm/places.json — выгрузка place=* из Overpass.
Результат: uezd/crops/NAME.jpg + NAME.txt (подсказки) и uezd/gazetteer.json. Для листа 1926 на фрагменты нанесены
метки современных сёл; для 1824 и 1889 подсказки даны только текстом (листы слишком схематичны)."""
import sys, os, json, math
HERE = os.path.dirname(os.path.abspath(__file__)) + '/'
sys.path.insert(0, HERE + '..')
import numpy as np
from PIL import Image, ImageDraw
Image.MAX_IMAGE_PIXELS = None
from oldmap import Model, merc
S = (sys.argv[1] if len(sys.argv) > 1 else '.').rstrip('/') + '/'
R = HERE + '../oldmaps/'
# карта: (скан, привязка, префикс, x0,x1,y0,y1 области, размер фрагмента, шаг, масштаб вывода, шаг сетки)
MAPS = {
 'kanton1926': (S + 'maps/kanton1926/src/src.jpg', R + 'kanton1926.json', 'k26', 500, 7900, 800, 11300, 1400, 1250, 1.0, 250),
 'ufa1889': (S + 'pdf/full.png', R + 'ufa1889.json', 'u89', 6400, 10900, 6400, 10400, 1000, 880, 1.5, 250),
 'sterlitamak1824': (S + 'maps/uezd1800/src/1824.jpg', R + 'sterlitamak1824.json', 's24', 500, 4000, 1850, 5550, 700, 600, 2.2, 100),
}
els = json.load(open(S + 'uezd/osm/places.json'))['elements']
els.sort(key=lambda e: e['id'])
gaz = []
for i, e in enumerate(els):
    t = e['tags']
    gaz.append({'n': i + 1, 'osm': e['id'], 'name': t.get('name:ru') or t['name'], 'lat': e['lat'], 'lon': e['lon'], 'place': t['place'],
                'old': '; '.join(v for v in (t.get('old_name'), t.get('alt_name')) if v), 'abandoned': 'abandoned:place' in t, 'pop': t.get('population')})
json.dump(gaz, open(S + 'uezd/gazetteer.json', 'w', encoding='utf-8'), ensure_ascii=False)
index = []
for mid, (img, spec, pre, X0, X1, Y0, Y1, size, step, k, grid) in MAPS.items():
    m = Model(json.load(open(spec, encoding='utf-8')))
    im = Image.open(img).convert('RGB'); W, H = im.size
    px = m.to_px(np.array([merc(g['lat'], g['lon']) for g in gaz]))
    gray = np.asarray(im.convert('L').resize((W // 4, H // 4)))
    r = 0; y = Y0
    while y < Y1 - size * 0.25:
        c = 0; x = X0
        while x < X1 - size * 0.25:
            x1, y1 = min(x + size, W), min(y + size, H)
            sub = gray[y // 4:y1 // 4, x // 4:x1 // 4]
            ink = float((sub < 90).mean())
            inside = [(g, p) for g, p in zip(gaz, px) if x + 8 <= p[0] < x1 - 8 and y + 8 <= p[1] < y1 - 8]
            name = f'{pre}_r{r}c{c}'
            cr = im.crop((x, y, x1, y1)).resize((int((x1 - x) * k), int((y1 - y) * k)), Image.LANCZOS)
            d = ImageDraw.Draw(cr)
            for gx in range((x // grid + 1) * grid, x1, grid):
                d.line([((gx - x) * k, 0), ((gx - x) * k, cr.size[1])], fill=(60, 130, 255), width=1)
                d.text(((gx - x) * k + 3, 2), str(gx), fill=(0, 40, 220), font_size=15, stroke_width=2, stroke_fill='white')
            for gy in range((y // grid + 1) * grid, y1, grid):
                d.line([(0, (gy - y) * k), (cr.size[0], (gy - y) * k)], fill=(60, 130, 255), width=1)
                d.text((3, (gy - y) * k + 2), str(gy), fill=(0, 40, 220), font_size=15, stroke_width=2, stroke_fill='white')
            lines = []
            for g, p in inside:
                cx, cy = (p[0] - x) * k, (p[1] - y) * k
                if pre == 'k26':
                    d.ellipse([cx - 9, cy - 9, cx + 9, cy + 9], outline=(230, 0, 200), width=2)
                    d.text((cx + 9, cy - 24), str(g['n']), fill=(200, 0, 170), font_size=17, stroke_width=3, stroke_fill='white')
                    lines.append(f"{g['n']}\t{g['name']}" + (f"\t(др. названия: {g['old']})" if g['old'] else ''))
                elif g['place'] != 'locality':
                    lines.append(f"{g['n']}\t{g['name']}\t≈({int(p[0])},{int(p[1])})" + (f"\t(др. названия: {g['old']})" if g['old'] else ''))
            cr.save(S + f'uezd/crops/{name}.jpg', quality=86)
            open(S + f'uezd/crops/{name}.txt', 'w', encoding='utf-8').write(
                f'Фрагмент {name}: карта {mid}, пиксели скана x {x}..{x1}, y {y}..{y1}; сетка каждые {grid} px, подписи сетки — координаты скана.\n' +
                ('Метки (номер, современное название):\n' if pre == 'k26' else 'Современные сёла этой местности (номер, название, расчётное место на скане — с ошибкой до 100 px):\n') + '\n'.join(lines) + '\n')
            index.append({'crop': name, 'map': mid, 'x0': x, 'y0': y, 'x1': x1, 'y1': y1, 'markers': len(inside), 'ink': round(ink, 4)})
            c += 1; x += step
        r += 1; y += step
json.dump(index, open(S + 'uezd/crops/index.json', 'w'), indent=0)
for mid in MAPS:
    rows = [i for i in index if i['map'] == mid]
    print(mid, len(rows)); print(' '.join(f"{i['crop'][4:]}:{i['markers']}/{i['ink']*100:.1f}" for i in rows))
