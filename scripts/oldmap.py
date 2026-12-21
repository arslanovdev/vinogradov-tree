#!/usr/bin/env python3
"""Привязка скана старой карты к современным координатам и нарезка в XYZ-тайлы (WebP, 512 px).

Команды:
  crop   IMAGE X0 Y0 X1 Y1 SCALE OUT.png      — фрагмент скана с координатной сеткой (пиксели скана)
  sheet  IMAGE MAP.json OUT.png               — контактный лист: каждая опорная точка с перекрестием
  fit    MAP.json                             — остатки привязки (аффинная модель и сплайн, км)
  tiles  IMAGE MAP.json OUT_DIR [QUALITY]     — тайлы OUT_DIR/{z}/{x}/{y}.webp и строка для manifest
  locate MAP.json X Y [X Y …]                 — координаты (широта, долгота) точек скана

MAP.json: {"id","title","year","bbox":[west,south,east,north],"minzoom":6,"maxzoom":10,
           "tight":["имена точек, которые должны совпасть точно"],
           "gcps":[{"name","x","y","lat","lon"}]}
Модель — сглаживающий сплайн тонкой пластины (TPS) из координат Меркатора в пиксели скана.

Привязки подключённых листов лежат в scripts/oldmaps/*.json, тайлы — в public/maps/<id>/,
список слоёв для карты — OLD_MAPS в src/model/atlas.ts. Сами сканы в репозиторий не кладём.
Нужны numpy и Pillow.  Пример:
  python3 scripts/oldmap.py fit scripts/oldmaps/kanton1926.json
  python3 scripts/oldmap.py tiles СКАН.jpg scripts/oldmaps/kanton1926.json public/maps/kanton1926 55
"""
import sys, os, json, math
import numpy as np
from PIL import Image, ImageDraw
Image.MAX_IMAGE_PIXELS = None
R = 6378137.0
WORLD = 2 * math.pi * R
T = 512

def merc(lat, lon):
    return (R * math.radians(lon), R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))

class Model:
    def __init__(self, spec):
        g = spec['gcps']
        self.names = [p['name'] for p in g]
        self.px = np.array([[p['x'], p['y']] for p in g], float)
        mc = np.array([merc(p['lat'], p['lon']) for p in g])
        self.c0 = mc.mean(0)
        self.U = (mc - self.c0) / 1000.0
        self.k = math.cos(math.radians(float(np.mean([p['lat'] for p in g]))))
        tight = set(spec.get('tight', []))
        self.lam = np.array([60.0 if n in tight else float(spec.get('smooth', 1200.0)) for n in self.names])
        A = np.c_[self.U, np.ones(len(self.U))]
        self.aff = np.linalg.lstsq(A, self.px, rcond=None)[0]
        self.scale = math.sqrt(abs(np.linalg.det(self.aff[:2]))) / self.k  # пикселей на км
        self.W = self._solve(self.U, self.px, self.lam)

    @staticmethod
    def _kern(d):
        return np.where(d > 0, d ** 2 * np.log(d + 1e-12), 0.0)

    def _solve(self, U, px, lam):
        n = len(U)
        K = self._kern(np.linalg.norm(U[:, None] - U[None], axis=2)) + np.diag(lam)
        P = np.c_[np.ones(n), U]
        L = np.block([[K, P], [P.T, np.zeros((3, 3))]])
        return np.linalg.solve(L, np.r_[px, np.zeros((3, 2))])

    def _eval(self, W, U, Q):
        K = self._kern(np.linalg.norm(Q[:, None] - U[None], axis=2))
        return K @ W[:len(U)] + np.c_[np.ones(len(Q)), Q] @ W[len(U):]

    def to_px(self, merc_xy):
        return self._eval(self.W, self.U, (np.asarray(merc_xy, float) - self.c0) / 1000.0)

    def to_lonlat(self, px):
        """Обратная задача: пиксели скана → (долгота, широта). Грубый сплайн, затем уточнение по прямой модели."""
        px = np.atleast_2d(np.asarray(px, float))
        if not hasattr(self, 'Winv'):
            self.p0 = self.px.mean(0)
            self.P = (self.px - self.p0) / self.scale
            self.Winv = self._solve(self.P, self.U, self.lam)
        Q = self._eval(self.Winv, self.P, (px - self.p0) / self.scale)
        for _ in range(8):  # Ньютон с численным якобианом: сходится за 2–3 шага
            f = self._eval(self.W, self.U, Q) - px
            h = 0.05
            fx = (self._eval(self.W, self.U, Q + [h, 0]) - self._eval(self.W, self.U, Q)) / h
            fy = (self._eval(self.W, self.U, Q + [0, h]) - self._eval(self.W, self.U, Q)) / h
            det = fx[:, 0] * fy[:, 1] - fx[:, 1] * fy[:, 0]
            Q = Q - np.c_[(f[:, 0] * fy[:, 1] - f[:, 1] * fy[:, 0]) / det, (fx[:, 0] * f[:, 1] - fx[:, 1] * f[:, 0]) / det]
        xy = Q * 1000.0 + self.c0
        lon = np.degrees(xy[:, 0] / R)
        lat = np.degrees(2 * np.arctan(np.exp(xy[:, 1] / R)) - math.pi / 2)
        return np.c_[lon, lat]

    def report(self):
        res = (np.c_[self.U, np.ones(len(self.U))] @ self.aff - self.px) / self.scale
        print(f'масштаб скана: {1000 / self.scale:.1f} м/пиксель, точек: {len(self.U)}')
        print('аффинная модель, остатки (км) — крупные остатки = ошибка точки либо схематичность карты:')
        for n, r in sorted(zip(self.names, res), key=lambda t: -np.hypot(*t[1])):
            print(f'  {n:24s} {np.hypot(*r):5.1f}  dx={r[0]:+.1f} dy={r[1]:+.1f}')
        print(f'  RMS {math.sqrt((res ** 2).sum(1).mean()):.2f} км')
        fit = (self._eval(self.W, self.U, self.U) - self.px) / self.scale
        loo = []
        for i in range(len(self.U)):
            m = np.arange(len(self.U)) != i
            Wi = self._solve(self.U[m], self.px[m], self.lam[m])
            loo.append(float(np.hypot(*((self._eval(Wi, self.U[m], self.U[i:i + 1])[0] - self.px[i]) / self.scale))))
        print(f'сплайн: RMS в точках {math.sqrt((fit ** 2).sum(1).mean()):.2f} км; '
              f'перекрёстная проверка (без точки): RMS {math.sqrt(np.mean(np.square(loo))):.2f} км, '
              f'макс. {max(loo):.1f} км ({self.names[int(np.argmax(loo))]})')
        worst = sorted(zip(loo, self.names), reverse=True)[:6]
        print('  худшие при перекрёстной проверке: ' + ', '.join(f'{n} {v:.1f}' for v, n in worst))
        return math.sqrt(np.mean(np.square(loo)))

def cmd_crop(image, x0, y0, x1, y1, scale, out):
    x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1); scale = float(scale)
    im = Image.open(image).convert('RGB').crop((x0, y0, x1, y1))
    d = ImageDraw.Draw(im)
    span = max(x1 - x0, y1 - y0)
    grid = next(g for g in (50, 100, 250, 500, 1000, 2000) if span / g <= 8)
    fs = max(12, int(18 / scale))
    for gx in range((x0 // grid + 1) * grid, x1, grid):
        d.line([(gx - x0, 0), (gx - x0, y1 - y0)], fill=(0, 90, 255), width=max(1, int(1 / scale)))
        d.text((gx - x0 + 5, 5), str(gx), fill=(0, 40, 220), font_size=fs)
    for gy in range((y0 // grid + 1) * grid, y1, grid):
        d.line([(0, gy - y0), (x1 - x0, gy - y0)], fill=(0, 90, 255), width=max(1, int(1 / scale)))
        d.text((5, gy - y0 + 5), str(gy), fill=(0, 40, 220), font_size=fs)
    im.resize((max(1, int((x1 - x0) * scale)), max(1, int((y1 - y0) * scale))), Image.LANCZOS).save(out)
    print(f'{out}: область x {x0}..{x1}, y {y0}..{y1}, сетка {grid} px, масштаб {scale}')

def cmd_sheet(image, spec_path, out, size=320, cols=5):
    spec = json.load(open(spec_path, encoding='utf-8'))
    full = Image.open(image).convert('RGB')
    g = spec['gcps']; rows = (len(g) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * size, rows * size), 'white'); h = size // 2
    for i, p in enumerate(g):
        x, y = int(p['x']), int(p['y'])
        im = full.crop((x - h, y - h, x + h, y + h)); d = ImageDraw.Draw(im)
        for a, b in (((h - 14, h), (h - 4, h)), ((h + 4, h), (h + 14, h)), ((h, h - 14), (h, h - 4)), ((h, h + 4), (h, h + 14))):
            d.line([a, b], fill=(255, 0, 255), width=2)
        d.rectangle([0, size - 20, size, size], fill='white')
        d.text((4, size - 19), f"{i + 1}. {p['name']} ({x},{y})", fill=(190, 0, 0), font_size=14)
        d.rectangle([0, 0, size - 1, size - 1], outline='black')
        sheet.paste(im, ((i % cols) * size, (i // cols) * size))
    sheet.save(out); print(out, sheet.size)

def tile_xy(lon, lat, z):
    n = 2 ** z
    return ((lon + 180) / 360 * n,
            (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n)

def cmd_tiles(image, spec_path, out_dir, quality=62):
    spec = json.load(open(spec_path, encoding='utf-8')); quality = int(quality)
    m = Model(spec); m.report()
    west, south, east, north = spec['bbox']
    zmax, zmin = int(spec.get('maxzoom', 10)), int(spec.get('minzoom', 6))
    full = Image.open(image).convert('RGB')
    lo, hi = merc(south, west), merc(north, east)
    feather = 2.5 / m.k  # км Меркатора: мягкий край листа
    def rng(z):
        x0, y1 = tile_xy(west, south, z); x1, y0 = tile_xy(east, north, z)
        return int(x0), int(y0), int(x1), int(y1)
    def render(z, x, y, G=33):
        n = 2 ** z
        xs = (x + np.linspace(0, 1, G)) / n * WORLD - WORLD / 2
        ys = WORLD / 2 - (y + np.linspace(0, 1, G)) / n * WORLD
        XX, YY = np.meshgrid(xs, ys)
        S = m.to_px(np.c_[XX.ravel(), YY.ravel()]).reshape(G, G, 2)
        step = T // (G - 1); mesh = []
        for j in range(G - 1):
            for i in range(G - 1):
                a, b, c, d = S[j, i], S[j + 1, i], S[j + 1, i + 1], S[j, i + 1]
                mesh.append(((i * step, j * step, (i + 1) * step, (j + 1) * step),
                             (a[0], a[1], b[0], b[1], c[0], c[1], d[0], d[1])))
        im = full.transform((T, T), Image.MESH, mesh, resample=Image.BICUBIC)
        px = (x + (np.arange(T) + .5) / T) / n * WORLD - WORLD / 2
        py = WORLD / 2 - (y + (np.arange(T) + .5) / T) / n * WORLD
        ax = np.clip(np.minimum(px - lo[0], hi[0] - px) / 1000 / feather, 0, 1)
        ay = np.clip(np.minimum(py - lo[1], hi[1] - py) / 1000 / feather, 0, 1)
        # вне исходного скана — прозрачно
        cx = (x + (np.arange(0, T, 8) + 4) / T) / n * WORLD - WORLD / 2
        cy = WORLD / 2 - (y + (np.arange(0, T, 8) + 4) / T) / n * WORLD
        CX, CY = np.meshgrid(cx, cy)
        sp = m.to_px(np.c_[CX.ravel(), CY.ravel()]).reshape(len(cy), len(cx), 2)
        inside = ((sp[..., 0] >= 0) & (sp[..., 0] < full.size[0]) & (sp[..., 1] >= 0) & (sp[..., 1] < full.size[1]))
        inside = np.kron(inside, np.ones((8, 8))).astype(float)
        im.putalpha(Image.fromarray((np.outer(ay, ax) * inside * 255).astype(np.uint8)))
        return im
    cache, count, size = {}, 0, 0
    def save(im, z, x, y):
        nonlocal count, size
        p = f'{out_dir}/{z}/{x}'; os.makedirs(p, exist_ok=True); f = f'{p}/{y}.webp'
        im.save(f, 'WEBP', quality=quality, method=6, alpha_quality=80); count += 1; size += os.path.getsize(f)
    x0, y0, x1, y1 = rng(zmax)
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            cache[(zmax, x, y)] = render(zmax, x, y); save(cache[(zmax, x, y)], zmax, x, y)
    for z in range(zmax - 1, zmin - 1, -1):
        x0, y0, x1, y1 = rng(z)
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                big = Image.new('RGBA', (2 * T, 2 * T), (0, 0, 0, 0))
                for dx in (0, 1):
                    for dy in (0, 1):
                        ch = cache.get((z + 1, 2 * x + dx, 2 * y + dy))
                        if ch is not None: big.paste(ch, (dx * T, dy * T))
                cache[(z, x, y)] = big.resize((T, T), Image.LANCZOS); save(cache[(z, x, y)], z, x, y)
    print(f'тайлов: {count}, {size / 1e6:.2f} МБ, зумы {zmin}–{zmax}')
    print('manifest:', json.dumps({'id': spec['id'], 'year': spec['year'], 'title': spec['title'],
                                   'bounds': spec['bbox'], 'minzoom': zmin, 'maxzoom': zmax}, ensure_ascii=False))

if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'crop': cmd_crop(*sys.argv[2:9])
    elif cmd == 'sheet': cmd_sheet(*sys.argv[2:5])
    elif cmd == 'fit': Model(json.load(open(sys.argv[2], encoding='utf-8'))).report()
    elif cmd == 'tiles': cmd_tiles(*sys.argv[2:6])
    elif cmd == 'locate':
        nums = [float(v) for v in sys.argv[3:]]
        for (x, y), (lon, lat) in zip(zip(nums[::2], nums[1::2]), Model(json.load(open(sys.argv[2], encoding='utf-8'))).to_lonlat(list(zip(nums[::2], nums[1::2])))):
            print(f'{x:.0f},{y:.0f} → {lat:.5f}, {lon:.5f}')
    else: print(__doc__)
