import type { LayerSpecification, StyleSpecification } from 'maplibre-gl';

/** Район, для которого есть старые карты: переключатель эпох показывает листы того района, на который смотрит карта. */
export type RegionId = 'sterlitamak' | 'penza';
export const REGIONS: Record<RegionId, { title: string; jump: string }> = {
  sterlitamak: { title: 'Стерлитамакский уезд', jump: 'Стерлитамакский уезд' },
  penza: { title: 'Пензенская губерния', jump: 'Молчаново и Семилей' },
};
/** Район по центру карты: над Мордовией — листы мест исхода, во всех остальных случаях (и на общем виде) — уезд. */
export const regionAt = (lon: number, lat: number): RegionId => (lon > 42.3 && lon < 46.7 && lat > 53.2 && lat < 55.3 ? 'penza' : 'sterlitamak');

/** Участок листа, прочитанный для «своей» карты, и ссылка на оригинал. */
export interface OldMapArea {
  name: string;
  /** [запад, юг, восток, север] */
  box: [number, number, number, number];
  /** Какие листы прочитаны. */
  sheet: string;
  url: string;
}

/** Старая карта: лист, привязанный к современным координатам (scripts/oldmap.py), и/или прочитанные с него названия. */
export interface OldMap {
  id: string;
  region: RegionId;
  year: number;
  /** Подпись на переключателе. */
  label: string;
  title: string;
  /** Заголовок заметки об эпохе. */
  caption: string;
  /** Что означает пунктир на карте этой эпохи. */
  outline: string;
  /** Нарезан ли сам лист в тайлы (public/maps/<id>/); без него показывается только перерисованная карта. */
  scan: boolean;
  /** Честная оговорка о точности — показывается, пока слой включён. */
  note: string;
  /** [запад, юг, восток, север] */
  bounds: [number, number, number, number];
  minzoom: number;
  maxzoom: number;
  /** Если прочитан не весь лист, а отдельные участки. */
  areas?: OldMapArea[];
}

// Участки вокруг мест исхода, прочитанные с пензенских листов (scripts/uezd/penza.py пишет те же рамки в penza.json).
const PENZA_AREAS = {
  molch: { name: 'Молчаново', box: [43.41, 54.42, 43.89, 54.71] as [number, number, number, number] },
  semil: { name: 'Семилей', box: [45.10, 53.83, 45.57, 54.06] as [number, number, number, number] },
};

export const OLD_MAPS: OldMap[] = [
  {
    id: 'sterlitamak1824',
    region: 'sterlitamak',
    year: 1824,
    label: '1824',
    title: 'Карта Стерлитамакского уезда Оренбургской губернии, 1824',
    caption: 'Уезд в 1824 году',
    outline: 'граница уезда, примерно',
    scan: true,
    note: 'Рукописная карта: сёла и реки нарисованы на глаз, расхождение с современным положением — 2–5 км.',
    bounds: [54.5, 52.8, 57.5, 54.75],
    minzoom: 6,
    maxzoom: 10,
  },
  {
    id: 'ufa1889',
    region: 'sterlitamak',
    year: 1889,
    label: '1889',
    title: 'Карта Уфимской губернии, 1889',
    caption: 'Уезд в 1889 году',
    outline: 'граница уезда, примерно',
    scan: true,
    note: 'Сёла на листе нанесены схематично: расхождение с современным положением — до 3–5 км.',
    bounds: [54.7, 52.8, 56.75, 54.86],
    minzoom: 6,
    maxzoom: 10,
  },
  {
    id: 'kanton1926',
    region: 'sterlitamak',
    year: 1926,
    label: '1926',
    title: 'Карта Стерлитамакского кантона АБССР, 1926',
    caption: 'Кантон в 1926 году',
    outline: 'пределы кантона по селениям',
    scan: true,
    note: 'Шесть вёрст в дюйме, с хуторами и волостями. Привязка точнее всего у Фёдоровки: 1–2 км.',
    bounds: [54.82631, 52.35315, 56.88394, 54.37207],
    minzoom: 6,
    maxzoom: 11,
  },
  // Места исхода семьи. Сами листы в приложение не включены — только прочитанные с них названия и ссылка на оригинал.
  {
    id: 'mende1865',
    region: 'penza',
    year: 1865,
    label: '1865',
    title: 'Межевая карта Пензенской губернии (съёмка Менде), около 1865',
    caption: 'Молчаново и Семилей около 1865 года',
    outline: 'пределы прочитанного',
    scan: false,
    note: 'Две версты в дюйме: каждая деревня, второе название и число дворов.',
    bounds: [PENZA_AREAS.molch.box[0], PENZA_AREAS.semil.box[1], PENZA_AREAS.semil.box[2], PENZA_AREAS.molch.box[3]],
    minzoom: 6,
    maxzoom: 12,
    areas: [
      { ...PENZA_AREAS.molch, sheet: 'ряды III–IV, листы 4–5', url: 'https://etomesto.com/karta7806/' },
      { ...PENZA_AREAS.semil, sheet: 'ряд VII, листы 9–10', url: 'https://etomesto.com/karta7806/' },
    ],
  },
  {
    id: 'penza1881',
    region: 'penza',
    year: 1881,
    label: '1881',
    title: 'Карты Краснослободского и Саранского уездов Пензенской губернии, 1881',
    caption: 'Молчаново и Семилей в 1881 году',
    outline: 'пределы прочитанного',
    scan: false,
    note: 'Пять вёрст в дюйме, рукописная литография: сёла, деревни и выселки.',
    bounds: [PENZA_AREAS.molch.box[0], PENZA_AREAS.semil.box[1], PENZA_AREAS.semil.box[2], PENZA_AREAS.molch.box[3]],
    minzoom: 6,
    maxzoom: 12,
    areas: [
      { ...PENZA_AREAS.molch, sheet: 'Краснослободский уезд', url: 'https://etomesto.com/map-mordoviya_krasnoslobodskiy-1881/?x=43.643104&y=54.564272' },
      { ...PENZA_AREAS.semil, sheet: 'Саранский уезд', url: 'https://etomesto.com/map-mordoviya_saranskiy-1881/?x=45.334722&y=53.943611' },
    ],
  },
];
/** Листы, нарезанные в тайлы. */
export const SCAN_MAPS = OLD_MAPS.filter((map) => map.scan);
/** Ближайший по времени лист района — чтобы исторический режим не выключался при переезде в другой район. */
export function nearestOldMap(region: RegionId, year: number): OldMap | null {
  return OLD_MAPS.filter((map) => map.region === region).sort((a, b) => Math.abs(a.year - year) - Math.abs(b.year - year))[0] ?? null;
}

export const oldMapLayer = (id: string) => `old-${id}`;

const inBox = ([west, south, east, north]: [number, number, number, number], lon: number, lat: number) =>
  lon >= west && lon <= east && lat >= south && lat <= north;
export function insideOldMap(map: OldMap, lon: number, lat: number): boolean {
  return map.areas ? map.areas.some((area) => inBox(area.box, lon, lat)) : inBox(map.bounds, lon, lat);
}
/** Участок листа, ближайший к точке (для листов, прочитанных участками). */
export function nearestArea(map: OldMap, lon: number, lat: number): OldMapArea | null {
  const d = (area: OldMapArea) => Math.hypot((area.box[0] + area.box[2]) / 2 - lon, (area.box[1] + area.box[3]) / 2 - lat);
  return map.areas ? [...map.areas].sort((a, b) => d(a) - d(b))[0] ?? null : null;
}

/**
 * Селение «своей» исторической карты (public/maps/uezd.json): название прочитано со старого листа,
 * а место взято современное и точное, если село существует и сегодня.
 */
export interface HistPlace {
  /** [долгота, широта] */
  p: [number, number];
  /** Современное название; null — на современной карте не найдено, место приблизительное. */
  m: string | null;
  /** 0 — город, 1 — село, 2 — деревня, 3 — урочище на месте села, 4 — не найдено. */
  k: number;
  /** Год листа → подпись на нём. */
  n: Record<string, string>;
  /** Годы, где подпись прочитана неуверенно. */
  q?: string[];
  /** Год листа → число дворов, если оно напечатано на листе. */
  d?: Record<string, number>;
}
type Ring = [number, number][];
export interface HistData {
  eras: string[];
  /** Год → граница уезда, обведённая по листу (приблизительно), либо рамки прочитанных участков. */
  borders: Record<string, Ring | Ring[]>;
  places: HistPlace[];
}
/** Данные разных районов (уезд, места исхода) — одной картой. */
export function mergeHist(parts: (HistData | null)[]): HistData | null {
  const ok = parts.filter((part): part is HistData => !!part);
  return ok.length ? { eras: ok.flatMap((part) => part.eras), borders: Object.assign({}, ...ok.map((part) => part.borders)), places: ok.flatMap((part) => part.places) } : null;
}
/** Контуры эпохи: один у уезда, несколько у листа, прочитанного участками. */
export function histRings(data: HistData | null, era: string | null): Ring[] {
  const b = data && era ? data.borders[era] : null;
  return !b?.length ? [] : typeof b[0][0] === 'number' ? [b as Ring] : (b as Ring[]);
}

/** Точки одной эпохи для слоя карты: подписываются только уверенно прочитанные названия. */
export function histFeatures(data: HistData | null, era: string | null, family: Set<HistPlace> = new Set()) {
  const features = !data || !era ? [] : data.places.flatMap((place, index) => place.n[era] == null ? [] : [{
    type: 'Feature' as const,
    geometry: { type: 'Point' as const, coordinates: place.p },
    // семейные места подписывает сама карта семьи — вторая подпись рядом не нужна
    properties: { i: index, label: place.n[era], unsure: (place.q?.includes(era) ?? false) || family.has(place), k: place.k },
  }]);
  return { type: 'FeatureCollection' as const, features };
}
export function histBorder(data: HistData | null, era: string | null) {
  return { type: 'FeatureCollection' as const, features: histRings(data, era).map((ring) => ({ type: 'Feature' as const, geometry: { type: 'LineString' as const, coordinates: ring }, properties: {} })) };
}
/** Ближайшее селение исторической карты — чтобы показать у семейного места его старые названия. */
export function histNear(data: HistData | null, lon: number, lat: number, km = 1.5): HistPlace | null {
  if (!data) return null;
  let best: HistPlace | null = null, bestD = km;
  const kx = 111.32 * Math.cos((lat * Math.PI) / 180);
  for (const place of data.places) {
    const d = Math.hypot((place.p[0] - lon) * kx, (place.p[1] - lat) * 110.57);
    if (d < bestD) { best = place; bestD = d; }
  }
  return best;
}

const OFM = 'https://tiles.openfreemap.org';
const PAPER = '#f2ede4';
const NAME = ['coalesce', ['get', 'name:ru'], ['get', 'name']] as unknown as string;
const FONT = ['Noto Sans Regular'];
const HALO = { 'text-halo-color': 'rgba(242,237,228,0.92)', 'text-halo-width': 1.3 };

const place = (id: string, filter: unknown, minzoom: number, size: number, color: string, extra: Record<string, unknown> = {}): LayerSpecification => ({
  id,
  type: 'symbol',
  source: 'ofm',
  'source-layer': 'place',
  minzoom,
  filter: filter as never,
  layout: { 'text-field': NAME, 'text-font': FONT, 'text-size': size, 'text-max-width': 8, 'text-padding': 6, ...extra },
  paint: { 'text-color': color, ...HALO },
} as LayerSpecification);

/** Слои подписей подложки: приглушаются, когда поверх лежит старая карта. */
export const BASE_LABEL_LAYERS = [
  'river-name', 'water-name', 'country', 'state', 'city-major', 'city', 'town', 'village', 'hamlet',
];
/** Современные слои, которым не место на исторической карте: дороги, нынешние границы и названия. */
export const MODERN_LAYERS = [
  'boundary-region', 'boundary-country', 'road-major', 'road-mid', 'road-minor', 'country', 'state', 'city-major', 'city', 'town', 'village', 'hamlet',
];
/** Слои «своей» исторической карты. */
export const HIST_LAYERS = ['hist-border', 'hist-dot', 'hist-label'];
/** Векторные слои подложки: скрываются, если OpenFreeMap недоступен. */
export const BASE_VECTOR_LAYERS = [
  'wood', 'water', 'river', 'stream', 'boundary-region', 'boundary-country', 'road-major', 'road-mid', 'road-minor',
  ...BASE_LABEL_LAYERS,
];

/**
 * Спокойная «бумажная» подложка на векторных тайлах OpenFreeMap: без ключа и лимитов, подписи по-русски.
 * Оставлено только то, что помогает читать семейную географию: вода, границы, крупные дороги и названия.
 * Запасной слой — растровые тайлы OpenStreetMap (включается, если OpenFreeMap не отвечает).
 */
export function paperStyle(base: string): StyleSpecification {
  const layers: LayerSpecification[] = [
    { id: 'paper', type: 'background', paint: { 'background-color': PAPER } },
    { id: 'osm', type: 'raster', source: 'osm', layout: { visibility: 'none' }, paint: { 'raster-saturation': -0.9, 'raster-opacity': 0.5, 'raster-contrast': -0.15 } },
    { id: 'wood', type: 'fill', source: 'ofm', 'source-layer': 'landcover', filter: ['==', ['get', 'class'], 'wood'], paint: { 'fill-color': '#e3e4d2', 'fill-opacity': ['interpolate', ['linear'], ['zoom'], 4, 0.25, 9, 0.6] } },
    { id: 'water', type: 'fill', source: 'ofm', 'source-layer': 'water', paint: { 'fill-color': '#cfdcdd' } },
    { id: 'river', type: 'line', source: 'ofm', 'source-layer': 'waterway', filter: ['match', ['get', 'class'], ['river', 'canal'], true, false], layout: { 'line-cap': 'round' }, paint: { 'line-color': '#bdd0d3', 'line-width': ['interpolate', ['linear'], ['zoom'], 5, 0.5, 10, 1.6, 13, 3] } },
    { id: 'stream', type: 'line', source: 'ofm', 'source-layer': 'waterway', minzoom: 10, filter: ['match', ['get', 'class'], ['river', 'canal'], false, true], paint: { 'line-color': '#c6d6d8', 'line-width': 0.7 } },
    { id: 'boundary-region', type: 'line', source: 'ofm', 'source-layer': 'boundary', minzoom: 4, filter: ['all', ['>=', ['get', 'admin_level'], 3], ['<=', ['get', 'admin_level'], 4], ['!=', ['get', 'maritime'], 1]], paint: { 'line-color': '#d3c8b5', 'line-width': 0.8, 'line-dasharray': [3, 2.5] } },
    { id: 'boundary-country', type: 'line', source: 'ofm', 'source-layer': 'boundary', filter: ['all', ['==', ['get', 'admin_level'], 2], ['!=', ['get', 'maritime'], 1]], paint: { 'line-color': '#bfb39d', 'line-width': ['interpolate', ['linear'], ['zoom'], 2, 0.6, 8, 1.4] } },
    { id: 'road-major', type: 'line', source: 'ofm', 'source-layer': 'transportation', minzoom: 6, filter: ['match', ['get', 'class'], ['motorway', 'trunk', 'primary'], true, false], layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': '#e0d5c2', 'line-width': ['interpolate', ['linear'], ['zoom'], 6, 0.4, 10, 1.3, 13, 2.4] } },
    { id: 'road-mid', type: 'line', source: 'ofm', 'source-layer': 'transportation', minzoom: 9, filter: ['match', ['get', 'class'], ['secondary', 'tertiary'], true, false], layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': '#e3dac9', 'line-width': ['interpolate', ['linear'], ['zoom'], 9, 0.4, 13, 1.6] } },
    { id: 'road-minor', type: 'line', source: 'ofm', 'source-layer': 'transportation', minzoom: 12, filter: ['==', ['get', 'class'], 'minor'], paint: { 'line-color': '#e6decf', 'line-width': 0.8 } },
    { id: 'river-name', type: 'symbol', source: 'ofm', 'source-layer': 'waterway', minzoom: 9, filter: ['==', ['get', 'class'], 'river'], layout: { 'symbol-placement': 'line', 'text-field': NAME, 'text-font': ['Noto Sans Italic'], 'text-size': 11, 'text-letter-spacing': 0.08, 'symbol-spacing': 420 }, paint: { 'text-color': '#7f9ba1', ...HALO } },
    { id: 'water-name', type: 'symbol', source: 'ofm', 'source-layer': 'water_name', minzoom: 3, filter: ['match', ['geometry-type'], ['Point', 'MultiPoint'], true, false], layout: { 'text-field': NAME, 'text-font': ['Noto Sans Italic'], 'text-size': 11, 'text-max-width': 6 }, paint: { 'text-color': '#8fa7ac', ...HALO } },
    { ...place('country', ['all', ['==', ['get', 'class'], 'country'], ['<=', ['get', 'rank'], 3]], 2, 11, '#aa9f8c', { 'text-transform': 'uppercase', 'text-letter-spacing': 0.14, 'symbol-sort-key': ['get', 'rank'] }), maxzoom: 6 },
    { ...place('state', ['==', ['get', 'class'], 'state'], 5, 10, '#b3a896', { 'text-transform': 'uppercase', 'text-letter-spacing': 0.1 }), maxzoom: 8 },
    place('city-major', ['all', ['==', ['get', 'class'], 'city'], ['<=', ['get', 'rank'], 3]], 3, 12, '#8a7f6f', { 'symbol-sort-key': ['get', 'rank'] }),
    place('city', ['all', ['==', ['get', 'class'], 'city'], ['>', ['get', 'rank'], 3]], 4, 11.5, '#8a7f6f', { 'symbol-sort-key': ['get', 'rank'] }),
    place('town', ['==', ['get', 'class'], 'town'], 7, 11, '#958a7a'),
    place('village', ['==', ['get', 'class'], 'village'], 10, 10.5, '#a1978a'),
    place('hamlet', ['match', ['get', 'class'], ['hamlet', 'isolated_dwelling'], true, false], 11.5, 10, '#aaa193'),
    ...SCAN_MAPS.map((map): LayerSpecification => ({
      id: oldMapLayer(map.id),
      type: 'raster',
      source: oldMapLayer(map.id),
      minzoom: map.minzoom,
      layout: { visibility: 'none' },
      paint: { 'raster-opacity': 0.9, 'raster-fade-duration': 200 },
    })),
    { id: 'hist-border', type: 'line', source: 'hist-border', layout: { visibility: 'none', 'line-join': 'round' }, paint: { 'line-color': '#a4553f', 'line-opacity': 0.55, 'line-width': ['interpolate', ['linear'], ['zoom'], 6, 1.2, 10, 2.4], 'line-dasharray': [4, 1.6, 0.8, 1.6] } },
    {
      // хутора и не найденные сегодня пункты появляются при приближении: на обзоре видна сеть сёл, а не шум
      id: 'hist-dot', type: 'circle', source: 'hist', minzoom: 5, filter: ['any', ['<=', ['get', 'k'], 2], ['>=', ['zoom'], 8.4]],
      layout: { visibility: 'none', 'circle-sort-key': ['-', 5, ['get', 'k']] },
      paint: {
        'circle-radius': ['interpolate', ['linear'], ['zoom'], 6, ['match', ['get', 'k'], 0, 2.6, 1, 1.5, 1.1], 9, ['match', ['get', 'k'], 0, 4.5, 1, 3, 2.4], 12, ['match', ['get', 'k'], 0, 7, 1, 5, 4]],
        'circle-color': ['case', ['==', ['get', 'k'], 4], PAPER, '#5b4a36'],
        'circle-stroke-color': '#5b4a36',
        'circle-stroke-width': ['case', ['==', ['get', 'k'], 4], 1, 0],
        'circle-opacity': ['case', ['get', 'unsure'], 0.45, 0.9],
        'circle-stroke-opacity': ['case', ['get', 'unsure'], 0.45, 0.9],
      },
    },
    {
      id: 'hist-label', type: 'symbol', source: 'hist', minzoom: 6, filter: ['all', ['!', ['get', 'unsure']], ['any', ['<=', ['get', 'k'], 2], ['>=', ['zoom'], 8.4]]],
      layout: {
        visibility: 'none', 'text-field': ['get', 'label'], 'text-font': ['case', ['==', ['get', 'k'], 4], ['literal', ['Noto Sans Italic']], ['literal', FONT]],
        'text-size': ['interpolate', ['linear'], ['zoom'], 6, ['match', ['get', 'k'], 0, 11.5, 9.5], 11, ['match', ['get', 'k'], 0, 14.5, 1, 12.5, 11.5]],
        'text-variable-anchor': ['left', 'right', 'top', 'bottom'], 'text-radial-offset': 0.55, 'text-justify': 'auto', 'text-max-width': 9, 'text-padding': 3,
        'symbol-sort-key': ['get', 'k'],
      },
      paint: { 'text-color': ['case', ['==', ['get', 'k'], 4], '#7a6a55', '#3f3529'], ...HALO },
    },
  ];
  return {
    version: 8,
    glyphs: `${OFM}/fonts/{fontstack}/{range}.pbf`,
    sources: {
      ofm: { type: 'vector', url: `${OFM}/planet` },
      hist: { type: 'geojson', data: histFeatures(null, null) },
      'hist-border': { type: 'geojson', data: histBorder(null, null) },
      osm: { type: 'raster', tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'], tileSize: 256, maxzoom: 19, attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a>' },
      ...Object.fromEntries(SCAN_MAPS.map((map) => [oldMapLayer(map.id), {
        type: 'raster' as const,
        tiles: [`${base}maps/${map.id}/{z}/{x}/{y}.webp`],
        tileSize: 512,
        bounds: map.bounds,
        minzoom: map.minzoom,
        maxzoom: map.maxzoom,
      }])),
    },
    layers,
  };
}
