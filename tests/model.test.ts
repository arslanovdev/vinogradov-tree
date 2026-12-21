import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { parseGedcom, validate } from '../src/gedcom/parse';
import { buildLayout } from '../src/model/layout';
import { relAnc, nameParts, confOf, linkifySource, fmtDate } from '../src/model/derive';
import { existsSync } from 'node:fs';
import { FAR_KM, familyRoutes, mapPlaces, placeIntro, placesMissingCoords, shortPlace } from '../src/model/places';
import {
  OLD_MAPS, SCAN_MAPS, histBorder, histFeatures, histNear, histRings, insideOldMap, mergeHist, nearestArea, nearestOldMap, paperStyle, regionAt, type HistData,
} from '../src/model/atlas';
import { buildDetail } from '../src/model/detail';

const ged = readFileSync(fileURLToPath(new URL('../public/fedorovka_family.ged', import.meta.url)), 'utf-8');
const tree = parseGedcom(ged);

describe('parse', () => {
  it('reads all individuals and the proband', () => {
    expect(Object.keys(tree.indi).length).toBeGreaterThanOrEqual(80);
    expect(tree.indi['@I1@']).toBeTruthy();
    expect(tree.indi['@I1@'].photo).toBe('photos/nadezhda.jpg');
  });
  it('has no structural errors', () => {
    expect(validate(tree).filter((i) => i.level === 'error')).toHaveLength(0);
  });
  it('reads multiple GEDCOM events with map coordinates', () => {
    const parsed = parseGedcom([
      '0 @T1@ INDI',
      '1 NAME Тестов Тест',
      '1 EVEN',
      '2 TYPE Боевой эпизод',
      '2 DATE 17 JUL 1943',
      '2 PLAC с. Русское, Ростовская обл.',
      '3 MAP',
      '4 LATI N47.743889',
      '4 LONG E38.941389',
      '1 EVEN',
      '2 TYPE Ранение',
      '2 DATE 23 FEB 1944',
    ].join('\n'));

    expect(parsed.indi['@T1@'].events).toEqual([
      {
        type: 'Боевой эпизод',
        date: '17 JUL 1943',
        plac: 'с. Русское, Ростовская обл.',
        lat: 47.743889,
        lon: 38.941389,
      },
      { type: 'Ранение', date: '23 FEB 1944' },
    ]);
  });
});

describe('layout', () => {
  function sideSlots(layout: ReturnType<typeof buildLayout>, side: 'paternal' | 'maternal') {
    return Object.values(layout.nodeById)
      .filter((node) => layout.sideById[node.id] === side)
      .map((node) => node.slot);
  }

  it('builds a multi-generation pedigree', () => {
    const L = buildLayout(tree);
    expect(L.generations).toBeGreaterThanOrEqual(10);
    expect(Object.keys(L.nodeById).length).toBeGreaterThan(60);
    expect(L.sideById['@I1@']).toBe('self');
  });

  it('keeps added relatives inside their branch in the family GEDCOM', () => {
    const layout = buildLayout(tree);
    const paternal = sideSlots(layout, 'paternal');
    const maternal = sideSlots(layout, 'maternal');

    expect(layout.siblingIds.has('@I86@')).toBe(true);
    expect(layout.sideById['@I86@']).toBe('maternal');
    expect(Math.max(...paternal)).toBeLessThan(Math.min(...maternal));
  });
});

describe('derive', () => {
  it('compacts deep ancestor labels', () => {
    expect(relAnc(1, 'M', 'paternal')).toBe('Папа');
    expect(relAnc(5, 'M', 'paternal')).toBe('Прапрапрадед по папе');
    expect(relAnc(8, 'M', 'paternal')).toBe('Пра⁶-дед по папе');
  });
  it('does not use parentheses in fallback avatars', () => {
    const np = nameParts({
      id: '@TEST@',
      givn: 'Учка (Учай / Учан)',
      surn: 'Сидоров',
      notes: [],
      sources: [],
      todo: [],
      fams: [],
      famc: null,
      events: [],
      media: [],
      documents: [],
    });
    expect(np.mono).toBe('СУ');
    expect(np.mono).not.toContain('(');
  });
  it('ignores parenthetical aliases in retro-name avatars', () => {
    const np = nameParts({
      id: '@TEST_RETRO@',
      givn: 'Учка (Учай / Учан)',
      surn: 'Сидоров',
      notes: ['[ФАМИЛИЯ РЕТРО]'],
      sources: [],
      todo: [],
      fams: [],
      famc: null,
      events: [],
      media: [],
      documents: [],
    });
    expect(np.mono).toBe('У');
  });
  it('reads structured confidence', () => {
    expect(confOf(tree.indi['@I1@']).letter).toBe('A');
  });
  it('linkifies pamyat-naroda ids', () => {
    expect(linkifySource('person-hero122489359').url).toContain('/heroes/person-hero122489359/');
    expect(linkifySource('ЦАМО').url).toBeNull();
  });
  it('formats GEDCOM between ranges compactly', () => {
    expect(fmtDate('BET 1789 AND 1794')).toBe('1789\u20131794');
    expect(fmtDate('BEF 1695')).toBe('до 1695');
  });
});

describe('map coordinates', () => {
  it('parses MAP/LATI/LONG into events', () => {
    expect(tree.indi['@I1@'].birt?.lat).toBeCloseTo(53.179, 2);
    expect(tree.indi['@I1@'].birt?.lon).toBeCloseTo(55.186, 2);
  });
  it('builds map places from real coordinates', () => {
    const places = mapPlaces(tree);
    expect(places.length).toBeGreaterThan(3);
    expect(places.every((p) => Number.isFinite(p.lat) && Number.isFinite(p.lon) && p.people.length > 0)).toBe(true);
  });
  it('describes the documented origins of Talachevo', () => {
    const talachevo = mapPlaces(tree).find((place) => /Талач/i.test([place.name, ...place.fullNames].join(' ')));
    expect(talachevo).toBeDefined();
    expect(placeIntro(talachevo!)).toContain('Талас и Супай Мирясевы');
    expect(placeIntro(talachevo!)).toContain('1669 году');
    expect(placeIntro(talachevo!)).toContain('4 куницы и одному батману мёда');
    expect(placeIntro(talachevo!)).toContain('61 башкира-вотчинника');
    expect(placeIntro(talachevo!)).toContain('274 двора и 1491 жителя');
  });
  it('describes Studeny Klyuch and Bogorodskoe', () => {
    const places = mapPlaces(tree);
    const stk = places.find((place) => /Студ[её]н/i.test([place.name, ...place.fullNames].join(' ')));
    const bog = places.find((place) => /Богородск/i.test([place.name, ...place.fullNames].join(' ')));
    expect(placeIntro(stk!)).toContain('Дарья Константиновна');
    expect(placeIntro(bog!)).toContain('Любовь Карловна');
  });
  it('maps a located military event as a war place', () => {
    const parsed = parseGedcom([
      '0 @I1@ INDI',
      '1 NAME Камышлов Тимофей Романович',
      '1 EVEN',
      '2 TYPE Бой на Миус-фронте',
      '2 DATE 17 JUL 1943',
      '2 PLAC с. Русское, Куйбышевский р-н, Ростовская обл.',
      '3 MAP',
      '4 LATI N47.743889',
      '4 LONG E38.941389',
    ].join('\n'));
    const ruskoe = mapPlaces(parsed).find((p) => p.name === 'Русское');
    expect(ruskoe?.kind).toBe('war');
    expect(ruskoe?.events).toEqual(expect.arrayContaining([
      expect.objectContaining({
        personId: '@I1@',
        label: 'Бой на Миус-фронте',
        date: '17 июля 1943',
      }),
    ]));
  });
  it('reports an event place that has no coordinates', () => {
    const parsed = parseGedcom([
      '0 @I1@ INDI',
      '1 NAME Тестов Тест',
      '1 EVEN',
      '2 TYPE Ранение',
      '2 PLAC Неустановленный госпиталь',
    ].join('\n'));

    expect(placesMissingCoords(parsed)).toEqual([
      { name: 'Неустановленный госпиталь', people: 1 },
    ]);
  });
  it('does not silently omit named places from the real family map', () => {
    expect(placesMissingCoords(tree)).toEqual([]);
  });
  it('names a place by its settlement, not by the first words of PLAC', () => {
    expect(shortPlace('Беларусь, Витебская обл., Городокский р-н, г. Городок, западнее 2 км')).toBe('Городок');
    expect(shortPlace('Смоленская обл., Сычёвский р-н, д. Нетертовка')).toBe('Нетертовка');
    expect(shortPlace('кладбище с. Фёдоровка, Фёдоровский р-н, Башкортостан')).toBe('Фёдоровка');
    expect(shortPlace('д. Кальдяево (Кольдеево; ныне с. Изяк-Никитино), Шарлыкский р-н')).toBe('Кальдяево');
    expect(shortPlace('д. Студеный Ключ, Дедовская вол.')).toBe('Студеный Ключ');
    expect(shortPlace('кладбище №2, г. Салават, Башкортостан')).toBe('Салават, кладбище №2');
    expect(shortPlace('Фёдоровский р-н, Башкортостан')).toBe('Фёдоровский р-н');
  });
  it('dates every place and separates war places by their events', () => {
    const places = mapPlaces(tree);
    const fedorovka = places.find((p) => p.name === 'Фёдоровка')!;
    expect(fedorovka.kind).not.toBe('war');
    expect(fedorovka.years![0]).toBeLessThan(1800);
    expect(fedorovka.years![1]).toBeGreaterThan(1990);
    const gorodok = places.find((p) => p.name === 'Городок')!;
    expect(gorodok.kind).toBe('war');
    expect(gorodok.events.every((e) => e.war)).toBe(true);
  });
});

describe('family routes', () => {
  const places = mapPlaces(tree);
  const routes = familyRoutes(tree, places);
  const title = (r: (typeof routes)[number]) => r.stops.map((s) => s.name).join(' → ');
  const find = (from: RegExp, to: RegExp) => routes.find((r) => from.test(r.stops[0].name) && to.test(r.stops[r.stops.length - 1].name));

  it('derives the documented resettlements from GEDCOM events', () => {
    const antoshkiny = find(/Молчаново/, /Кузьминовка/)!;
    expect(antoshkiny.kind).toBe('mig');
    expect(antoshkiny.far).toBe(true);
    expect(antoshkiny.who).toContain('Антошкины');
    expect(antoshkiny.year).toBeLessThanOrEqual(1816);
    expect(find(/Камышлы/, /Ф[её]доровка/)?.year).toBeLessThanOrEqual(1817);
    expect(find(/Семилей/, /Ф[её]доровка/)?.who).toBe('Ларины');
  });
  it('never sends a family back to the village it came from before it arrived', () => {
    // у отца записано только позднее жительство, дети родились ещё на прежнем месте
    expect(find(/Ф[её]доровка/, /Семилей/)).toBeUndefined();
  });
  it('bridges generations that left no located records', () => {
    expect(find(/Богородское/, /Студ[её]ный Ключ/)).toBeDefined();
  });
  it('builds a front-line path from home through every located war event', () => {
    const war = routes.filter((r) => r.kind === 'war');
    expect(war.length).toBeGreaterThanOrEqual(4);
    expect(war.map(title)).toContain('Фёдоровка → Ростов-на-Дону → Русское');
    expect(war.every((r) => r.people.length === 1 && r.stops[r.stops.length - 1].kind === 'war')).toBe(true);
    // возвращение с фронта домой — не переселение
    expect(routes.filter((r) => r.kind === 'mig').every((r) => r.stops[0].kind !== 'war')).toBe(true);
  });
  it('keeps moves within one neighbourhood out of the resettlement list', () => {
    const near = find(/Кузьминовка/, /Ф[её]доровка/)!;
    expect(near.km).toBeLessThan(FAR_KM);
    expect(near.far).toBe(false);
  });
  it('treats a cemetery next to a town as the town itself', () => {
    expect(routes.every((r) => r.stops.every((s) => !/кладбище/.test(s.name)))).toBe(true);
  });
  it('infers a move when a child is born away from the parent\'s birthplace', () => {
    const parsed = parseGedcom([
      '0 @I1@ INDI', '1 NAME Иван /Тестов/', '2 GIVN Иван', '2 SURN Тестов', '1 SEX M', '1 BIRT', '2 DATE 1800', '2 PLAC с. Старое', '3 MAP', '4 LATI N54.0', '4 LONG E44.0', '1 FAMS @F1@',
      '0 @I2@ INDI', '1 NAME Пётр /Тестов/', '1 SEX M', '1 BIRT', '2 DATE 1830', '2 PLAC с. Новое', '3 MAP', '4 LATI N53.0', '4 LONG E55.0', '1 FAMC @F1@',
      '0 @F1@ FAM', '1 HUSB @I1@', '1 CHIL @I2@',
    ].join('\n'));
    const derived = familyRoutes(parsed, mapPlaces(parsed));
    expect(derived).toHaveLength(1);
    expect(derived[0]).toMatchObject({ kind: 'mig', far: true, year: 1830, people: ['@I1@'], who: 'Тестов Иван' });
    expect(derived[0].stops.map((s) => s.name)).toEqual(['Старое', 'Новое']);
  });
});

describe('atlas basemap', () => {
  const style = paperStyle('/');
  it('needs no API key and labels places in Russian', () => {
    const text = JSON.stringify(style);
    expect(text).not.toMatch(/cartocdn|api_key|apikey|access_token|[?&]key=/i);
    const labels = style.layers.filter((layer) => layer.type === 'symbol' && layer.source === 'ofm');
    expect(labels.length).toBeGreaterThan(5);
    expect(labels.every((layer) => JSON.stringify(layer.layout?.['text-field']).includes('name:ru'))).toBe(true);
  });
  it('ships tiles for every georeferenced old map', () => {
    expect(SCAN_MAPS.length).toBe(3);
    for (const map of SCAN_MAPS) {
      const [west, south, east, north] = map.bounds;
      expect(west).toBeLessThan(east);
      expect(south).toBeLessThan(north);
      expect(style.sources[`old-${map.id}`]).toMatchObject({ type: 'raster', bounds: map.bounds, minzoom: map.minzoom, maxzoom: map.maxzoom });
      for (const z of [map.minzoom, map.maxzoom]) {
        const n = 2 ** z;
        const x = Math.floor(((west + east) / 2 + 180) / 360 * n);
        const lat = ((south + north) / 2) * Math.PI / 180;
        const y = Math.floor((1 - Math.log(Math.tan(lat) + 1 / Math.cos(lat)) / Math.PI) / 2 * n);
        expect(existsSync(fileURLToPath(new URL(`../public/maps/${map.id}/${z}/${x}/${y}.webp`, import.meta.url))), `${map.id} ${z}/${x}/${y}`).toBe(true);
      }
    }
  });
});

describe('historical map of the uezd', () => {
  const data = JSON.parse(readFileSync(fileURLToPath(new URL('../public/maps/uezd.json', import.meta.url)), 'utf8')) as HistData;
  const eras = OLD_MAPS.filter((map) => map.region === 'sterlitamak').map((map) => map.label);

  it('covers every era of the switcher with named settlements at sane coordinates', () => {
    expect(data.eras).toEqual(eras);
    for (const era of eras) expect(histFeatures(data, era).features.length, era).toBeGreaterThan(200);
    for (const place of data.places) {
      expect(place.p[0]).toBeGreaterThan(54);
      expect(place.p[0]).toBeLessThan(58);
      expect(place.p[1]).toBeGreaterThan(52);
      expect(place.p[1]).toBeLessThan(55.2);
      expect(Object.keys(place.n).length).toBeGreaterThan(0);
      for (const era of Object.keys(place.n)) expect(eras).toContain(era);
      for (const era of place.q ?? []) expect(place.n[era]).toBeTruthy();
      // без современного села место приблизительное — это отдельный знак на карте
      expect(place.k === 4).toBe(place.m === null);
    }
  });

  it('keeps the family villages under the names of each sheet', () => {
    const fedorovka = histNear(data, 55.18648, 53.17719);
    expect(fedorovka?.m).toBe('Фёдоровка');
    expect(fedorovka?.n).toEqual({ '1824': 'Федорова', '1889': 'Федоровское', '1926': 'Федоровка 1, 2 и 3' });
    const aleshkino = histNear(data, 55.011898, 53.162884);
    expect(aleshkino?.n).toMatchObject({ '1824': 'Алешкина', '1889': 'Алешкина', '1926': 'Алешкино' });
    expect(histNear(data, 55.23815, 53.20496)?.n['1926']).toBe('Кузьминовка');
    expect(histNear(data, 40, 50)).toBeNull();
  });

  it('labels only confident readings and leaves family places to the family layer', () => {
    const fedorovka = histNear(data, 55.18648, 53.17719)!;
    const features = histFeatures(data, '1926', new Set([fedorovka])).features;
    const own = features.find((feature) => data.places[feature.properties.i] === fedorovka)!;
    expect(own.properties.unsure).toBe(true);
    const unsure = data.places.findIndex((place) => place.q?.includes('1926'));
    expect(features.find((feature) => feature.properties.i === unsure)?.properties.unsure).toBe(true);
    expect(features.filter((feature) => !feature.properties.unsure).length).toBeGreaterThan(500);
  });

  it('draws an era border as a closed ring and nothing without data', () => {
    for (const era of eras) {
      const ring = histBorder(data, era).features[0]?.geometry.coordinates;
      expect(ring?.length, era).toBeGreaterThan(30);
      expect(ring![0]).toEqual(ring![ring!.length - 1]);
    }
    expect(histBorder(null, '1889').features).toEqual([]);
    expect(histFeatures(data, null).features).toEqual([]);
  });
});

describe('historical map of the places of origin', () => {
  const read = (file: string) => JSON.parse(readFileSync(fileURLToPath(new URL(`../public/maps/${file}`, import.meta.url)), 'utf8')) as HistData;
  const data = read('penza.json');
  const maps = OLD_MAPS.filter((map) => map.region === 'penza');
  const molchanovo: [number, number] = [43.643104, 54.564272];
  const semiley: [number, number] = [45.334722, 53.943611];

  it('has its own eras without published scans, each with a link to the sheet', () => {
    expect(data.eras).toEqual(maps.map((map) => map.label));
    for (const map of maps) {
      expect(map.scan).toBe(false);
      expect(map.areas?.length).toBe(2);
      for (const area of map.areas!) expect(area.url).toMatch(/^https:\/\//);
      expect(insideOldMap(map, ...molchanovo)).toBe(true);
      expect(insideOldMap(map, ...semiley)).toBe(true);
      expect(insideOldMap(map, 44.5, 54.2)).toBe(false);   // между участками лист не читали
      expect(insideOldMap(map, 55.18648, 53.17719)).toBe(false);
      expect(nearestArea(map, 45.2, 54)?.name).toBe('Семилей');
      // пунктир на карте — ровно рамки прочитанных участков
      expect(histRings(data, map.label).map((ring) => [ring[0][0], ring[0][1], ring[2][0], ring[2][1]])).toEqual(map.areas!.map((area) => area.box));
    }
    expect(JSON.stringify(paperStyle(null))).not.toContain('maps/mende1865');
  });

  it('keeps every settlement inside the read areas and marks unmatched ones', () => {
    for (const era of data.eras) expect(histFeatures(data, era).features.length, era).toBeGreaterThan(60);
    for (const place of data.places) {
      expect(maps.some((map) => insideOldMap(map, place.p[0], place.p[1])), JSON.stringify(place.n)).toBe(true);
      expect(Object.keys(place.n).length).toBeGreaterThan(0);
      for (const era of Object.keys(place.n)) expect(data.eras).toContain(era);
      for (const era of place.q ?? []) expect(place.n[era]).toBeTruthy();
      for (const era of Object.keys(place.d ?? {})) expect(place.n[era]).toBeTruthy();
      expect(place.k === 4).toBe(place.m === null);
    }
  });

  it('names the family villages as the sheets do', () => {
    const m = histNear(data, ...molchanovo);
    expect(m?.m).toBe('Молчаново');
    expect(m?.n).toEqual({ '1865': 'Молчанова (Тумалей)', '1881': 'Молчанова' });
    const s = histNear(data, ...semiley);
    expect(s?.m).toBe('Семилей');
    expect(s?.n).toEqual({ '1865': 'Семелей (Никольское)', '1881': 'Семелей' });
    expect(s?.d).toEqual({ '1865': 135 });
    expect(s?.q).toBeUndefined();
    expect(data.places.find((place) => place.m === 'Новые Турдаки')?.n['1865']).toBe('Турдаково (Новое Рождественское)');
  });

  it('does not tell the story of another Nikolskoye in the Semiley panel', () => {
    const place = mapPlaces(tree).find((item) => /Семилей/.test(item.name))!;
    expect(place).toBeTruthy();
    expect(placeIntro(place)).not.toMatch(/Тояб/);
    expect(placeIntro(place)).toMatch(/^Семилей/);
  });

  it('joins both regions into one map and switches eras by region', () => {
    const uezd = read('uezd.json');
    const all = mergeHist([uezd, null, data])!;
    expect(all.eras).toEqual(OLD_MAPS.map((map) => map.label));
    expect(all.places.length).toBe(uezd.places.length + data.places.length);
    expect(histNear(all, ...semiley)?.m).toBe('Семилей');
    expect(histNear(all, 55.18648, 53.17719)?.m).toBe('Фёдоровка');
    expect(histBorder(all, '1865').features.length).toBe(2);
    expect(histBorder(all, '1889').features.length).toBe(1);
    expect(mergeHist([null, null])).toBeNull();
    expect(regionAt(...molchanovo)).toBe('penza');
    expect(regionAt(...semiley)).toBe('penza');
    expect(regionAt(55.18648, 53.17719)).toBe('sterlitamak');
    expect(regionAt(48.5, 54.2)).toBe('sterlitamak');   // общий вид на все места семьи
    expect(nearestOldMap('penza', 1889)?.label).toBe('1881');
    expect(nearestOldMap('penza', 1824)?.label).toBe('1865');
    expect(nearestOldMap('sterlitamak', 1865)?.label).toBe('1889');
  });
});

describe('person details', () => {
  it('keeps one SOUR with semicolons as one source card', () => {
    const parsed = parseGedcom([
      '0 @I1@ INDI',
      '1 NAME Тестов Тест',
      '1 SOUR Первый фрагмент; второй фрагмент; третий фрагмент',
    ].join('\n'));

    const detail = buildDetail(parsed, '@I1@', buildLayout(parsed));

    expect(detail?.sources).toHaveLength(1);
    expect(detail?.sources[0].title).toBe('Первый фрагмент');
    expect(detail?.sources[0].detail).toBe('; второй фрагмент; третий фрагмент');
  });

  it('opens a bundled PDF from a local source citation', () => {
    const parsed = parseGedcom([
      '0 @S1@ SOUR',
      '1 TITL «Они вернулись с Победой», т. 11',
      '0 @I1@ INDI',
      '1 NAME Белов Егор Назарович',
      '1 SOUR @S1@',
      '2 PAGE с. 513; /sources/oni-vernulis-s-pobedoy-t11.pdf#page=513',
    ].join('\n'));

    const detail = buildDetail(parsed, '@I1@', buildLayout(parsed));

    expect(detail?.sources[0].url).toBe('/sources/oni-vernulis-s-pobedoy-t11.pdf#page=513');
    expect(detail?.sources[0].detail).toContain('с. 513');
    expect(detail?.sources[0].detail).not.toContain('/sources/');
  });

  it('uses the canonical SOUR title instead of renaming the source after its citation', () => {
    const parsed = parseGedcom([
      '0 @S1@ SOUR',
      '1 TITL «Подвиг народа» — электронный банк наградных документов (podvignaroda.ru)',
      '0 @I1@ INDI',
      '1 NAME Камышлов Николай Романович',
      '1 SOUR @S1@',
      '2 PAGE запись о награждении 36095128; наградной лист к приказу №13/н; https://podvignaroda.ru/?#id=36095128',
    ].join('\n'));

    const detail = buildDetail(parsed, '@I1@', buildLayout(parsed));

    expect(detail?.sources[0]).toMatchObject({
      title: '«Подвиг народа»',
      description: 'электронный банк наградных документов (podvignaroda.ru)',
      citations: ['запись о награждении 36095128; наградной лист к приказу №13/н;'],
      repository: 'Память народа / ЦАМО',
      url: 'https://podvignaroda.ru/?#id=36095128',
    });
  });

  it('merges repeated citations to the same document without inventing event labels', () => {
    const parsed = parseGedcom([
      '0 @S1@ SOUR',
      '1 TITL «Они вернулись с Победой. Списки военнослужащих, вернувшихся живыми с ВОВ 1941–1945 гг.», т. 11 (Уфа: Китап, 2004)',
      '0 @I1@ INDI',
      '1 NAME Белов Николай Егорович',
      '1 BIRT',
      '2 SOUR @S1@',
      '3 PAGE с. 513: «БЕЛОВ Николай Егорович, 1925 г. р.»; /sources/oni-vernulis-s-pobedoy-t11.pdf#page=513',
      '1 EVEN',
      '2 TYPE Уволен из Красной армии',
      '2 SOUR @S1@',
      '3 PAGE с. 513: рядовой, уволен в 1944 г.; /sources/oni-vernulis-s-pobedoy-t11.pdf#page=513',
    ].join('\n'));

    const detail = buildDetail(parsed, '@I1@', buildLayout(parsed));

    expect(detail?.sources).toHaveLength(1);
    expect(detail?.sources[0]).toMatchObject({
      title: 'Книга «Они вернулись с Победой»',
      citations: [
        'с. 513: «БЕЛОВ Николай Егорович, 1925 г. р.»;',
        'с. 513: рядовой, уволен в 1944 г.;',
      ],
      url: '/sources/oni-vernulis-s-pobedoy-t11.pdf#page=513',
    });
    expect(detail?.sources[0].citations.join(' ')).not.toMatch(/рождение|демобилизация/i);
  });

  it('resolves SOUR XREF records with TITL and PAGE under the record and under BIRT', () => {
    const parsed = parseGedcom([
      '0 @S1@ SOUR',
      '1 TITL Метрическая книга прихода с. Фёдоровка, 1916–1919 — НА РБ, ф. И-294, оп. 7, д. 1522',
      '0 @I1@ INDI',
      '1 NAME Камышлов Василий Романович',
      '1 BIRT',
      '2 DATE 6 JAN 1916',
      '2 SOUR @S1@',
      '3 PAGE запись №3 мужского пола: Василий, рожд. 06.01.1916',
      '1 SOUR @S1@',
      '2 PAGE фотография листа из личного архива',
    ].join('\n'));

    const sources = parsed.indi['@I1@'].sources;
    expect(sources).toHaveLength(2);
    expect(sources[0]).toContain('Метрическая книга прихода с. Фёдоровка, 1916–1919');
    expect(sources[0]).toContain('запись №3 мужского пола: Василий, рожд. 06.01.1916');
    expect(sources[1]).toContain('Метрическая книга прихода с. Фёдоровка, 1916–1919');
    expect(sources[1]).toContain('фотография листа из личного архива');
  });

  it('keeps unknown SOUR XREF as-is when the record is missing', () => {
    const parsed = parseGedcom([
      '0 @I1@ INDI',
      '1 NAME Тестов Тест',
      '1 SOUR @S999@',
    ].join('\n'));
    expect(parsed.indi['@I1@'].sources).toEqual(['@S999@']);
  });

  it('renders clean card titles for structured citation records', () => {
    const parsed = parseGedcom([
      '0 @S1@ SOUR',
      '1 TITL «Память народа» — электронный банк документов (pamyat-naroda.ru)',
      '0 @S2@ SOUR',
      '1 TITL Рабочая индексация «МК Федоровки 1845-1857.xlsx»',
      '0 @S3@ SOUR',
      '1 TITL Базилевское товарищество Крестьянского поземельного банка, 1903 — НА РБ, ф. И-336, оп. 1, д. 1218',
      '0 @I1@ INDI',
      '1 NAME Тестов Тест',
      '1 SOUR @S1@',
      '2 PAGE запись 66068316; https://pamyat-naroda.ru/heroes/x',
      '1 SOUR @S2@',
      '2 PAGE вкладка «Рождение», строка 1465',
      '1 SOUR @S3@',
      '2 PAGE список Базилевского товарищества, 1903',
    ].join('\n'));

    const detail = buildDetail(parsed, '@I1@', buildLayout(parsed));
    expect(detail?.sources.map((s) => s.title)).toEqual([
      '«Память народа»',
      'Рабочая индексация МК Фёдоровки',
      'Базилевское товарищество КПБ, 1903',
    ]);
  });

  it('titles a SOUR record by its own heading and names the archive that holds it', () => {
    const parsed = parseGedcom([
      '0 @S1@ SOUR',
      '1 TITL Метрические книги и ревизские сказки д. Ключевка Оренбургского у. — ОГАОО: ф. 98, оп. 2, д. 34 (1816); ф. 36, оп. 1, д. 160 (1811–1850). Сканы — Яндекс Архив',
      '0 @S2@ SOUR',
      '1 TITL Ревизская сказка 1816: д. Тумалей (Молчаново) — ЦГАРМ, ф. 26, оп. 1, д. 33, кадры 183–192: https://yandex.ru/archive/catalog/x',
      '0 @I1@ INDI',
      '1 NAME Тестов Тест',
      '1 SOUR @S1@',
      '2 PAGE РС 1850, двор 12',
      '1 SOUR @S2@',
    ].join('\n'));

    const sources = buildDetail(parsed, '@I1@', buildLayout(parsed))?.sources ?? [];
    expect(sources.map((s) => [s.title, s.description, s.repository])).toEqual([
      ['Метрические книги и ревизские сказки д. Ключевка Оренбургского у.', 'ОГАОО: ф. 98, оп. 2, д. 34 (1816); ф. 36, оп. 1, д. 160 (1811–1850). Сканы — Яндекс Архив', 'ОГАОО'],
      ['Ревизская сказка 1816: д. Тумалей (Молчаново)', 'ЦГАРМ, ф. 26, оп. 1, д. 33, кадры 183–192', 'ЦГА Мордовии'],
    ]);
  });

  it('keeps Bekin scans as documents without listing the Red Book as a source', () => {
    const egor = buildDetail(tree, '@I17@', buildLayout(tree));

    expect(egor?.sources.some((source) => /красн.*книг|бекин/i.test(`${source.title} ${source.detail ?? ''}`))).toBe(false);
    expect(egor?.documents.map((document) => document.file)).toEqual(expect.arrayContaining([
      'photos/bekin_late_arrivals_list_p263.jpg',
      'photos/bekin_belov_family_p268.jpg',
    ]));
  });

  it('shows meaningful GEDCOM events and omits empty ones', () => {
    const parsed = parseGedcom([
      '0 @I1@ INDI',
      '1 NAME Камышлов Тимофей Романович',
      '2 SURN Камышлов',
      '2 GIVN Тимофей Романович',
      '1 EVEN',
      '2 TYPE Бой на Миус-фронте',
      '2 DATE 17 JUL 1943',
      '2 PLAC с. Русское, Куйбышевский р-н, Ростовская обл.',
      '1 EVEN',
      '2 TYPE Пустое событие',
    ].join('\n'));

    const detail = buildDetail(parsed, '@I1@', buildLayout(parsed));
    expect(detail?.timeline).toEqual(expect.arrayContaining([
      {
        label: 'Бой на Миус-фронте',
        date: '17 июля 1943',
        place: 'с. Русское, Куйбышевский р-н, Ростовская обл.',
        kind: 'military',
      },
    ]));
    expect(detail?.timeline.some((event) => event.label === 'Пустое событие')).toBe(false);
  });

  it('orders Valentin Vinogradov’s documented moves around his marriage', () => {
    const valentin = buildDetail(tree, '@I4@', buildLayout(tree));

    expect(valentin?.timeline.map((event) => event.label)).toEqual([
      'Рождение',
      'Переезд в Салават',
      'Брак',
      'Переезд в Фёдоровку',
      'Смерть',
      'Захоронение',
    ]);
  });
});

describe('clustering', async () => {
  const Supercluster = (await import('supercluster')).default;
  const places = mapPlaces(tree);
  const build = () => {
    const idx = new Supercluster({ radius: 56, maxZoom: 11 });
    idx.load(places.map((n) => ({ type: 'Feature' as const, properties: { key: n.key }, geometry: { type: 'Point' as const, coordinates: [n.lon, n.lat] } })));
    return idx;
  };
  it('merges nearby places when zoomed out, splits when zoomed in', () => {
    const idx = build();
    const world: [number, number, number, number] = [-180, -85, 180, 85];
    const zoomedOut = idx.getClusters(world, 3);
    const zoomedIn = idx.getClusters(world, 14);
    // при отдалении бабблов меньше, чем мест (есть кластеры); при приближении — все по отдельности
    expect(zoomedOut.length).toBeLessThan(places.length);
    expect(zoomedOut.some((f) => (f.properties as { cluster?: boolean }).cluster)).toBe(true);
    expect(zoomedIn.length).toBe(places.length);
  });
});
