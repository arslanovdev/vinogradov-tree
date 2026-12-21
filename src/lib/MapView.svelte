<script lang="ts">
  import { onMount } from 'svelte';
  import maplibregl from 'maplibre-gl';
  import Supercluster from 'supercluster';
  import 'maplibre-gl/dist/maplibre-gl.css';
  import type { Tree } from '../gedcom/types';
  import type { Layout } from '../model/layout';
  import { familyRoutes, mapPlaces, placeColor, placeIntro, type FamilyRoute, type MapPlace } from '../model/places';
  import {
    BASE_VECTOR_LAYERS, HIST_LAYERS, MODERN_LAYERS, OLD_MAPS, REGIONS, SCAN_MAPS, histBorder, histFeatures, histNear, histRings, insideOldMap, mergeHist,
    nearestArea, nearestOldMap, oldMapLayer, paperStyle, regionAt,
    type HistData, type HistPlace, type OldMap, type RegionId,
  } from '../model/atlas';
  import { plural } from '../model/derive';
  import { relationFor } from '../model/detail';
  import { X, ChevronDown } from '@lucide/svelte';

  let { tree, layout, mobile = false, ongoto }:
    { tree: Tree; layout: Layout; mobile?: boolean; ongoto: (id: string) => void } = $props();

  const places = $derived(mapPlaces(tree));
  const byKey = $derived(new Map(places.map((p) => [p.key, p])));
  const routes = $derived(familyRoutes(tree, places));
  // оглавление: одна хронология — дальние переселения и фронтовые пути вперемежку, по годам
  const timeline = $derived(routes.filter((r) => r.far));
  const span = $derived.by(() => {
    const years = places.flatMap((p) => p.years ?? []);
    return years.length ? `${Math.min(...years)}–${Math.max(...years)}` : '';
  });

  let mapEl: HTMLDivElement;
  let map: maplibregl.Map | null = null;
  let ready = $state(false);
  let frame = $state(0);        // растёт на каждое движение карты — пересчёт экранных координат
  let zoomLevel = $state(3);    // целый зум: от него зависит объединение соседних мест
  let size = $state({ w: 0, h: 0 });
  let activeRoute = $state<string | null>(null);
  let place = $state<string | null>(null);
  let listOpen = $state(false);
  let oldId = $state<string | null>(null);
  let oldOpacity = $state(0.9);
  let showScan = $state(false);                    // сам лист поверх перерисованной карты
  let region = $state<RegionId>('sterlitamak');     // район, на который смотрит карта: от него зависят доступные эпохи
  let hist = $state<HistData | null>(null);        // «своя» карта уезда: названия со старых листов на точных местах
  let histPick = $state<HistPlace | null>(null);   // селение, по которому кликнули
  let vectorOk = $state(true);                     // жива ли векторная подложка
  let hover = $state<string | null>(null);         // точка семьи под курсором

  // Точки семьи нарисованы поверх карты, но мышь и пальцы не перехватывают: иначе прокрутка и щипок над точкой
  // достаются браузеру (масштабируется страница), а не карте. Попадание по точке или её подписи считает сама карта.
  function nodeAt(x: number, y: number): Node | null {
    for (let i = nodes.length - 1; i >= 0; i -= 1) {   // мелкие точки нарисованы поверх крупных
      const n = nodes[i];
      if (Math.hypot(n.x - x, n.y - y) <= n.r + 6) return n;
      if (n.box && x >= n.box.x0 && x <= n.box.x1 && y >= n.box.y0 && y <= n.box.y1) return n;
    }
    return null;
  }
  let showAll = $state(false);
  let fullIntro = $state(false);
  let drawn = $state(0);        // перезапуск анимации дуги при выборе пути

  const route = $derived(routes.find((r) => r.id === activeRoute) ?? null);
  const placeNode = $derived(place ? byKey.get(place) ?? null : null);
  const oldMap = $derived(OLD_MAPS.find((m) => m.id === oldId) ?? null);
  const era = $derived(oldMap?.label ?? null);
  const regionMaps = $derived(OLD_MAPS.filter((m) => m.region === region));
  const otherRegion = $derived<RegionId>(region === 'penza' ? 'sterlitamak' : 'penza');
  const eraCount = $derived(hist && era ? hist.places.filter((p) => p.n[era] != null).length : 0);
  const pickXY = $derived.by(() => {
    void frame;
    return histPick && map ? map.project(histPick.p) : null;
  });
  /** Семейное место → селение исторической карты (то же село под старым названием). */
  const famHist = $derived(new Map(places.flatMap((p) => { const h = histNear(hist, p.lon, p.lat); return h ? [[p.key, h] as const] : []; })));
  /** Как подписать семейное место: в исторической эпохе — так, как на листе. */
  const nameOf = (p: MapPlace) => {
    const h = era ? famHist.get(p.key) : null;
    return h && h.n[era!] != null && !h.q?.includes(era!) ? h.n[era!] : p.name;
  };
  /** Старые названия семейного места: год → подпись на листе. */
  const placeHist = $derived(placeNode ? histNear(hist, placeNode.lon, placeNode.lat) : null);

  // ── объединение соседних мест на мелком масштабе ──────────────────────────
  interface Group { id: string; members: MapPlace[]; anchor: MapPlace; ppl: number; }
  const index = $derived.by(() => {
    const idx = new Supercluster<{ key: string }>({ radius: 44, maxZoom: 9 });
    idx.load(places.map((p) => ({ type: 'Feature' as const, properties: { key: p.key }, geometry: { type: 'Point' as const, coordinates: [p.lon, p.lat] } })));
    return idx;
  });
  const groups = $derived.by((): Group[] =>
    index.getClusters([-180, -85, 180, 85], zoomLevel).map((feature) => {
      const props = feature.properties as { cluster?: boolean; cluster_id?: number; key?: string };
      const members = props.cluster
        ? index.getLeaves(props.cluster_id!, Infinity).map((leaf) => byKey.get(leaf.properties.key)!)
        : [byKey.get(props.key!)!];
      members.sort((a, b) => b.people.length - a.people.length);
      return { id: members.map((m) => m.key).join('|'), members, anchor: members[0], ppl: new Set(members.flatMap((m) => m.people)).size };
    }));

  // ── что сейчас в фокусе ────────────────────────────────────────────────────
  const placeRoutes = $derived(placeNode ? routes.filter((r) => r.stops.some((s) => s.key === placeNode.key)) : []);
  const shownRoutes = $derived(route ? [route] : placeNode ? placeRoutes : routes.filter((r) => r.far));
  const focus = $derived.by(() => {
    if (route) return new Set(route.stops.map((s) => s.key));
    if (placeNode) return new Set([placeNode.key, ...placeRoutes.flatMap((r) => r.stops.map((s) => s.key))]);
    return null;
  });

  // ── экранная раскладка: точки, подписи без наложений, дуги ────────────────
  const radius = (people: number) => Math.min(19, 5.5 + Math.sqrt(people) * 1.75);
  let measurer: CanvasRenderingContext2D | null = null;
  const widths = new Map<string, number>();
  function textWidth(text: string): number {
    let w = widths.get(text);
    if (w == null) {
      measurer ??= document.createElement('canvas').getContext('2d');
      if (measurer) measurer.font = '600 13px Spectral, serif';
      w = measurer ? measurer.measureText(text).width : text.length * 7;
      widths.set(text, w);
    }
    return w;
  }

  type Side = 'below' | 'right' | 'above' | 'left';
  interface Node extends Group { x: number; y: number; r: number; war: boolean; dim: boolean; picked: boolean; more: number; side: Side | null; box: Box | null; }
  interface Box { x0: number; y0: number; x1: number; y1: number; }
  const hit = (a: Box, b: Box) => a.x0 < b.x1 && a.x1 > b.x0 && a.y0 < b.y1 && a.y1 > b.y0;

  const nodes = $derived.by((): Node[] => {
    void frame;
    if (!ready || !map) return [];
    const projected = groups.map((group): Node => {
      // группу подписываем местом, о котором сейчас идёт речь, а не просто самым людным
      const lead = (placeNode && group.members.includes(placeNode) ? placeNode : null)
        ?? (focus ? group.members.find((m) => focus.has(m.key)) : null);
      const anchor = lead ?? group.anchor;
      const point = map!.project([anchor.lon, anchor.lat]);
      return {
        ...group, anchor, x: point.x, y: point.y, r: radius(group.ppl),
        war: anchor.kind === 'war', dim: !!focus && !lead, picked: !!placeNode && group.members.includes(placeNode),
        more: group.members.length - 1, side: null, box: null,
      };
    }).filter((n) => n.x > -80 && n.y > -80 && n.x < size.w + 80 && n.y < size.h + 80);

    // подписи: сначала выбранные и крупные; место подписи — первое свободное вокруг точки
    const taken: Box[] = projected.map((n) => ({ x0: n.x - n.r - 2, y0: n.y - n.r - 2, x1: n.x + n.r + 2, y1: n.y + n.r + 2 }));
    const order = [...projected].sort((a, b) => Number(a.dim) - Number(b.dim) || Number(b.picked) - Number(a.picked) || b.ppl - a.ppl);
    for (const node of order) {
      const w = textWidth(nameOf(node.anchor)) + (node.more ? textWidth(`+${node.more}`) + 5 : 0) + 12, h = 20;
      const options: [Side, Box][] = [
        ['below', { x0: node.x - w / 2, y0: node.y + node.r + 2, x1: node.x + w / 2, y1: node.y + node.r + 2 + h }],
        ['right', { x0: node.x + node.r + 3, y0: node.y - h / 2, x1: node.x + node.r + 3 + w, y1: node.y + h / 2 }],
        ['above', { x0: node.x - w / 2, y0: node.y - node.r - 2 - h, x1: node.x + w / 2, y1: node.y - node.r - 2 }],
        ['left', { x0: node.x - node.r - 3 - w, y0: node.y - h / 2, x1: node.x - node.r - 3, y1: node.y + h / 2 }],
      ];
      const self = taken[projected.indexOf(node)];
      const clear = ([, box]: [Side, Box]) => !taken.some((other) => other !== self && hit(box, other));
      const inside = ([, box]: [Side, Box]) => box.x0 >= 4 && box.x1 <= size.w - 4;
      const free = options.find((o) => inside(o) && clear(o)) ?? options.find(clear);
      const chosen = free ?? (node.picked || (focus && !node.dim) ? options[0] : null);
      if (chosen) { node.side = chosen[0]; node.box = chosen[1]; taken.push(chosen[1]); }
    }
    return projected.sort((a, b) => b.r - a.r);
  });

  interface Arc { id: string; d: string; war: boolean; strong: boolean; mx: number; my: number; label: string | null; }
  const arcs = $derived.by((): Arc[] => {
    void frame;
    if (!ready || !map) return [];
    // дуга приходит в точку, которая нарисована: место внутри группы — это точка группы
    const dot = new Map<string, Node>();
    for (const node of nodes) for (const member of node.members) dot.set(member.key, node);
    const spot = (p: MapPlace) => dot.get(p.key) ?? map!.project([p.lon, p.lat]);
    const out: Arc[] = [];
    for (const r of shownRoutes) {
      const strong = !!route || !!placeNode;
      r.stops.slice(1).forEach((to, i) => {
        const from = r.stops[i];
        const a = spot(from), b = spot(to);
        const dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy);
        const ra = (dot.get(from.key)?.r ?? 7) + 3, rb = (dot.get(to.key)?.r ?? 7) + 7;
        if (len < ra + rb + 14) return; // оба конца слились в одну точку — рисовать нечего
        // без выбранного пути показываем только дуги, которые целиком видны: линия из-за края экрана — шум
        const seen = (p: { x: number; y: number }) => p.x > -20 && p.y > -20 && p.x < size.w + 20 && p.y < size.h + 20;
        if (!strong && !(seen(a) && seen(b))) return;
        // дуга, а не прямая: настоящая дорога неизвестна; на восток выгибается вверх, на запад — вниз
        const bend = Math.min(len * 0.17, 110);
        const c = { x: (a.x + b.x) / 2 + (dy / len) * bend, y: (a.y + b.y) / 2 - (dx / len) * bend };
        const t0 = ra / len, t1 = 1 - rb / len;
        const at = (t: number) => ({ x: (1 - t) ** 2 * a.x + 2 * t * (1 - t) * c.x + t * t * b.x, y: (1 - t) ** 2 * a.y + 2 * t * (1 - t) * c.y + t * t * b.y });
        const p0 = at(t0), p2 = at(t1);
        const lerp = (p: { x: number; y: number }, q: { x: number; y: number }, t: number) => ({ x: p.x + (q.x - p.x) * t, y: p.y + (q.y - p.y) * t });
        const p1 = lerp(lerp(a, c, t0), lerp(c, b, t0), t1);
        const mid = at(0.5);
        out.push({
          id: `${r.id}:${i}`, war: r.kind === 'war', strong,
          d: `M${p0.x.toFixed(1)},${p0.y.toFixed(1)} Q${p1.x.toFixed(1)},${p1.y.toFixed(1)} ${p2.x.toFixed(1)},${p2.y.toFixed(1)}`,
          mx: mid.x, my: mid.y,
          label: route && r.stops.length === 2 && len > 150 ? `${Math.round(r.km)} км` : null,
        });
      });
    }
    return out;
  });

  // ── панель места ───────────────────────────────────────────────────────────
  const STAT: Record<string, string> = { 'Рождение': 'родились', 'Жительство': 'жили', 'Смерть': 'умерли', 'Захоронение': 'похоронены' };
  const placeStats = $derived.by(() => {
    if (!placeNode) return '';
    const sums: Record<string, number> = {};
    for (const [label, count] of Object.entries(placeNode.counts)) {
      const key = STAT[label] ?? 'другие события';
      sums[key] = (sums[key] || 0) + count;
    }
    return ['родились', 'жили', 'умерли', 'похоронены', 'другие события'].filter((k) => sums[k]).map((k) => `${k} — ${sums[k]}`).join(' · ');
  });
  const placePeople = $derived.by(() => {
    if (!placeNode) return { direct: [], others: [] };
    const rows = placeNode.people.map((id) => ({
      id,
      name: placeNode.events.find((e) => e.personId === id)?.person ?? id,
      rel: relationFor(tree, id, layout),
      depth: id === '@I1@' ? 0 : layout.rel[id]?.depth ?? null,
      events: placeNode.events.filter((e) => e.personId === id).map((e) => [e.label.toLowerCase(), e.date].filter(Boolean).join(' ')).join(' · '),
    }));
    const direct = rows.filter((r) => r.depth != null).sort((a, b) => a.depth! - b.depth!);
    const others = rows.filter((r) => r.depth == null);
    return direct.length ? { direct, others } : { direct: others, others: [] };
  });
  const placeOldMaps = $derived(placeNode ? OLD_MAPS.filter((m) => insideOldMap(m, placeNode.lon, placeNode.lat)) : []);
  const routeTitle = (r: FamilyRoute) => `${r.stops[0].name} → ${r.stops[r.stops.length - 1].name}`;
  const yearSpan = (p: MapPlace) => (!p.years ? '' : p.years[0] === p.years[1] ? `${p.years[0]}` : p.years.join('–'));
  const peopleCount = (n: number) => `${n} ${plural(n, ['человек', 'человека', 'человек'])}`;

  // ── управление картой ──────────────────────────────────────────────────────
  function padding() {
    if (oldId && !place && !activeRoute) return mobile ? { top: 80, bottom: 190, left: 24, right: 24 } : { top: 40, bottom: 150, left: 60, right: 130 };
    if (mobile) return { top: 96, bottom: place ? Math.round(size.h * 0.62) : 120, left: 60, right: 60 };
    return { top: 80, bottom: 120, left: listOpen ? 440 : 80, right: place ? 440 : 150 };
  }
  function fit(targets: { lon: number; lat: number }[], maxZoom = 10.5, duration = 900) {
    if (!map || !targets.length) return;
    const bounds = new maplibregl.LngLatBounds();
    targets.forEach((t) => bounds.extend([t.lon, t.lat]));
    try { map.fitBounds(bounds, { padding: padding(), maxZoom, duration, essential: true }); } catch { /* карта ещё меняет размер */ }
  }
  /** Кнопки масштаба живут в общем столбике управления приложения. */
  export function zoom(direction: 1 | -1) {
    if (direction > 0) map?.zoomIn(); else map?.zoomOut();
  }
  export function overview() {
    activeRoute = null;
    place = null;
    // раскладка под закрытую панель применится после перерисовки
    requestAnimationFrame(() => fit(places, 7));
  }
  function pickRoute(r: FamilyRoute) {
    if (activeRoute === r.id) { activeRoute = null; return; }
    activeRoute = r.id;
    place = null;
    drawn += 1;
    if (mobile) listOpen = false;
    fit(r.stops);
  }
  function pickNode(node: Node) {
    if (node.members.length > 1) {
      // группа мест: приближаемся, пока они не разойдутся
      fit(node.members, 11.5);
      return;
    }
    openPlace(node.anchor.key);
  }
  function openPlace(key: string) {
    place = key;
    activeRoute = null;
    showAll = false;
    fullIntro = false;
    if (mobile) listOpen = false;
  }
  function chooseOldMap(next: OldMap | null) {
    const wasOld = !!oldId;
    const prev = oldMap;
    oldId = next?.id ?? null;
    histPick = null;
    if (!next || !map) return;
    const center = map.getCenter();
    if (wasOld && map.getZoom() >= 6.5 && (insideOldMap(next, center.lng, center.lat) || (prev?.region === next.region && !!next.areas))) return; // листаем эпохи, не теряя места
    if (placeNode && insideOldMap(next, placeNode.lon, placeNode.lat)) {
      map.flyTo({ center: [placeNode.lon, placeNode.lat], zoom: 10, duration: 1100, essential: true });
      return;
    }
    // весь уезд (или прочитанный участок листа) и все семейные места на нём сразу
    if (!wasOld) listOpen = false;
    const corners = ([west, south, east, north]: number[]) => [{ lon: west, lat: south }, { lon: east, lat: north }];
    const area = regionAt(center.lng, center.lat) === next.region ? nearestArea(next, center.lng, center.lat) : null;
    const ring = histRings(hist, next.label).flat();
    fit(area ? corners(area.box) : ring.length ? ring.map(([lon, lat]) => ({ lon, lat })) : corners(next.bounds), area ? 10.5 : 9);
  }
  /** Следим, над каким районом карта: исторический режим переходит на ближайший по времени лист этого района. */
  function trackRegion() {
    if (!map) return;
    const at = map.getCenter();
    const next = regionAt(at.lng, at.lat);
    if (next === region) return;
    region = next;
    if (oldMap && oldMap.region !== next) { oldId = nearestOldMap(next, oldMap.year)?.id ?? null; histPick = null; }
  }

  $effect(() => {
    if (!ready || !map) return;
    for (const item of SCAN_MAPS) {
      const id = oldMapLayer(item.id);
      map.setLayoutProperty(id, 'visibility', item.id === oldId && showScan ? 'visible' : 'none');
      map.setPaintProperty(id, 'raster-opacity', oldOpacity);
    }
    // скан не резче своего исходника: не даём увеличивать его больше чем вдвое
    map.setMaxZoom(oldMap?.scan && showScan ? oldMap.maxzoom + 0.9 : 13);
    // историческая карта: современные дороги, границы и названия убираем, реки и леса остаются
    if (vectorOk) for (const id of MODERN_LAYERS) if (map.getLayer(id)) map.setLayoutProperty(id, 'visibility', oldId ? 'none' : 'visible');
    for (const id of HIST_LAYERS) map.setLayoutProperty(id, 'visibility', oldId ? 'visible' : 'none');
    (map.getSource('hist') as maplibregl.GeoJSONSource | undefined)?.setData(histFeatures(hist, era, new Set(famHist.values())));
    (map.getSource('hist-border') as maplibregl.GeoJSONSource | undefined)?.setData(histBorder(hist, era));
  });

  onMount(() => {
    listOpen = !mobile;
    const base = import.meta.env.BASE_URL;
    const instance = new maplibregl.Map({
      container: mapEl,
      style: paperStyle(base),
      attributionControl: { compact: true },
      center: [50, 54.5],
      zoom: 3.4,
      minZoom: 2,
      maxZoom: 13,
    });
    map = instance;
    instance.dragRotate.disable();
    instance.touchZoomRotate.disableRotation();
    instance.keyboard.disableRotation();

    const sync = () => {
      const canvas = instance.getCanvas();
      size = { w: canvas.clientWidth, h: canvas.clientHeight };
      zoomLevel = Math.max(0, Math.floor(instance.getZoom() + 0.15));
      frame += 1;
    };
    instance.on('move', sync);
    instance.on('moveend', trackRegion);
    instance.on('resize', sync);

    // Подложка: OpenFreeMap → (если не отвечает) растровый OpenStreetMap → просто бумага.
    // Точки, подписи и дуги семьи рисуются поверх и от подложки не зависят.
    let level: 'ofm' | 'osm' | 'paper' = 'ofm';
    const loaded = { ofm: false, osm: false };
    const degrade = () => {
      if (level === 'ofm') {
        level = 'osm';
        vectorOk = false;
        for (const id of BASE_VECTOR_LAYERS) if (instance.getLayer(id)) instance.setLayoutProperty(id, 'visibility', 'none');
        instance.setLayoutProperty('osm', 'visibility', 'visible');
      } else if (level === 'osm') {
        level = 'paper';
        instance.setLayoutProperty('osm', 'visibility', 'none');
      }
    };
    instance.on('data', (event) => {
      const e = event as { dataType?: string; sourceId?: string; tile?: unknown };
      if (e.dataType === 'source' && e.tile && (e.sourceId === 'ofm' || e.sourceId === 'osm')) loaded[e.sourceId] = true;
    });
    instance.on('error', (event) => {
      const e = event as { sourceId?: string; error?: { url?: string; message?: string } };
      const text = `${e.sourceId ?? ''} ${e.error?.url ?? ''} ${e.error?.message ?? ''}`;
      if (import.meta.env.DEV) console.warn('[карта]', text);
      if (level === 'ofm' && !loaded.ofm && /ofm|openfreemap/.test(text)) degrade();
      else if (level === 'osm' && !loaded.osm && /osm|openstreetmap/.test(text)) degrade();
    });
    const watchdog = window.setTimeout(() => { if (level === 'ofm' && !loaded.ofm) degrade(); }, 9000);

    instance.on('load', () => {
      instance.resize();
      ready = true;
      sync();
      fit(places, 7, 0);
    });
    // «своя» карта уезда — отдельный небольшой файл; без него остаются подложка и сканы
    const load = (file: string) => fetch(`${base}maps/${file}`).then((r) => (r.ok ? (r.json() as Promise<HistData>) : null)).catch(() => null);
    Promise.all([load('uezd.json'), load('penza.json')]).then((parts) => { hist = mergeHist(parts); });
    instance.on('click', (event) => {
      const node = nodeAt(event.point.x, event.point.y);
      if (node) { histPick = null; pickNode(node); return; }
      if (!instance.getLayer('hist-dot')) return;
      const box: [maplibregl.PointLike, maplibregl.PointLike] = [[event.point.x - 6, event.point.y - 6], [event.point.x + 6, event.point.y + 6]];
      const hit = instance.queryRenderedFeatures(box, { layers: ['hist-dot'] })[0];
      histPick = hit && hist ? hist.places[Number(hit.properties.i)] ?? null : null;
    });
    instance.on('mousemove', (event) => {
      const node = nodeAt(event.point.x, event.point.y);
      hover = node?.id ?? null;
      const dot = !node && instance.getLayer('hist-dot') && instance.queryRenderedFeatures(event.point, { layers: ['hist-dot'] }).length;
      instance.getCanvas().style.cursor = node || dot ? 'pointer' : '';
    });
    instance.on('mouseout', () => { hover = null; });
    const resizeTimer = window.setTimeout(() => instance.resize(), 120);
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      if (histPick) histPick = null;
      else if (place) place = null;
      else if (activeRoute) activeRoute = null;
    };
    window.addEventListener('keydown', onKey);
    // Щипок на тачпаде (браузер присылает его как wheel с ctrl) над панелями и кнопками, лежащими поверх карты,
    // иначе масштабирует всю страницу. На экране карты он всегда должен приближать карту.
    const onPinch = (event: WheelEvent) => {
      if (!event.ctrlKey || mapEl.contains(event.target as globalThis.Node)) return;
      event.preventDefault();
      const delta = event.deltaMode === 1 ? event.deltaY * 16 : event.deltaY;
      instance.zoomTo(instance.getZoom() - delta / 100, { duration: 0, around: instance.unproject([event.clientX, event.clientY]) });
    };
    const noGesture = (event: Event) => event.preventDefault();   // Safari: собственный щипок страницы
    window.addEventListener('wheel', onPinch, { passive: false, capture: true });
    window.addEventListener('gesturestart', noGesture);
    window.addEventListener('gesturechange', noGesture);
    return () => {
      window.removeEventListener('wheel', onPinch, { capture: true });
      window.removeEventListener('gesturestart', noGesture);
      window.removeEventListener('gesturechange', noGesture);
      window.clearTimeout(resizeTimer);
      window.clearTimeout(watchdog);
      window.removeEventListener('keydown', onKey);
      ready = false;
      map = null;
      instance.remove();
    };
  });
</script>

{#snippet routeRow(r: FamilyRoute)}
  <button class="route" class:war={r.kind === 'war'} class:on={activeRoute === r.id} aria-pressed={activeRoute === r.id} onclick={() => pickRoute(r)}>
    <span class="yr" title={r.year ? `В документах на новом месте с ${r.year} года` : r.after ? `Переезд после ${r.after} года, точная дата неизвестна` : 'Дата неизвестна'}>{r.year ?? (r.after ? `${r.after}+` : '—')}</span>
    <span class="rt">{routeTitle(r)}</span>
    <span class="who">{r.kind === 'mig' ? `${r.who} · ${Math.round(r.km)} км` : r.who}</span>
  </button>
{/snippet}

<div class="map" bind:this={mapEl}></div>

<div class="overlay" class:old={!!oldId} aria-hidden={!ready}>
  <svg class="arcs" width={size.w} height={size.h}>
    <defs>
      <marker id="head-mig" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto"><path d="M1,1.5 L8.5,5 L1,8.5 Z" fill="#8a6a3f" /></marker>
      <marker id="head-war" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto"><path d="M1,1.5 L8.5,5 L1,8.5 Z" fill="#a4553f" /></marker>
    </defs>
    {#each arcs as arc (arc.id + (arc.strong ? drawn : ''))}
      <path class="halo" d={arc.d} />
      <path class="arc" class:war={arc.war} class:strong={arc.strong} class:draw={!!route} d={arc.d} pathLength="1" marker-end={arc.war ? 'url(#head-war)' : 'url(#head-mig)'} />
    {/each}
  </svg>
  {#each arcs as arc (arc.id)}
    {#if arc.label}<span class="km" style="transform:translate({arc.mx}px,{arc.my}px) translate(-50%,-50%)">{arc.label}</span>{/if}
  {/each}

  {#each nodes as node (node.id)}
    <button
      class="node"
      class:war={node.war}
      class:dim={node.dim}
      class:picked={node.picked}
      class:group={node.more > 0}
      class:hover={hover === node.id}
      style="transform:translate({node.x}px,{node.y}px);--r:{node.r}px;--c:{placeColor(node.anchor.kind)}"
      aria-label={node.more ? `${node.anchor.name} и ещё ${node.more}: приблизить` : `${node.anchor.name}, ${peopleCount(node.ppl)}`}
      onclick={() => pickNode(node)}
    >
      <span class="dot"></span>
      {#if node.side}
        <span class="lbl {node.side}">{nameOf(node.anchor)}{#if node.more}<i>+{node.more}</i>{/if}</span>
      {/if}
      <span class="tip">
        {node.more
          ? `${node.more + 1} ${plural(node.more + 1, ['место', 'места', 'мест'])} рядом · ${peopleCount(node.ppl)}`
          : [peopleCount(node.ppl), yearSpan(node.anchor)].filter(Boolean).join(' · ')}
      </span>
    </button>
  {/each}
</div>

{#if histPick && pickXY && era}
  <div class="hcard" style="transform:translate({pickXY.x}px,{pickXY.y}px) translate(-50%,calc(-100% - 12px))">
    <b>{histPick.n[era] ?? histPick.m}{#if histPick.q?.includes(era)}<i> — прочитано неуверенно</i>{/if}</b>
    {#each hist?.eras ?? [] as year (year)}
      {#if histPick.n[year] != null}<span class:now={year === era}><em>{year}</em>{histPick.n[year]}{#if histPick.q?.includes(year)} ?{/if}</span>{/if}
    {/each}
    {#if histPick.d?.[era]}<span><em>дворов</em>{histPick.d[era]}</span>{/if}
    <span><em>сейчас</em>{histPick.m ?? 'на современной карте не найдено; место приблизительное'}</span>
  </div>
{/if}

<div class="atlas" class:closed={!listOpen}>
  <button class="head" onclick={() => (listOpen = !listOpen)} aria-expanded={listOpen}>
    <span>
      <span class="eyebrow">Семейный атлас</span>
      <span class="h">Путь семьи</span>
    </span>
    <span class="chev" class:open={listOpen}><ChevronDown size={18} strokeWidth={2} /></span>
  </button>
  {#if listOpen}
    <div class="cap">
      <span>{places.length} {plural(places.length, ['место', 'места', 'мест'])} · {span}</span>
      <span class="key"><i></i>переселение</span>
      <span class="key war"><i></i>война</span>
    </div>
    <div class="list">
      {#each timeline as r (r.id)}{@render routeRow(r)}{/each}
    </div>
  {/if}
</div>

<div class="era" class:mobile>
  <div>
    <div class="eralabel">Карта</div>
    <div class="seg" role="group" aria-label="Подложка карты">
      <button class:on={!oldId} aria-pressed={!oldId} onclick={() => chooseOldMap(null)}>Сейчас</button>
      {#each regionMaps as item (item.id)}
        <button class:on={oldId === item.id} aria-pressed={oldId === item.id} title={item.title} onclick={() => chooseOldMap(item)}>{item.label}</button>
      {/each}
    </div>
  </div>
  {#if oldMap}
    <div class="eranote">
      <b>{oldMap.caption}</b>
      {#if eraCount}
        <span>{eraCount} {plural(eraCount, ['селение', 'селения', 'селений'])} с листа «{oldMap.title}» — названия как на листе, места современные и точные.</span>
        <span class="lg">
          <span><i class="f"></i>есть и сегодня</span>
          <span><i class="o"></i>место приблизительное</span>
          {#if hist?.borders[oldMap.label]}<span><i class="b"></i>{oldMap.outline}</span>{/if}
        </span>
      {:else}
        <span>{oldMap.title}</span>
      {/if}
      {#if oldMap.scan}
        <label class="sw"><input type="checkbox" bind:checked={showScan} />Показать сам лист</label>
        {#if showScan}
          <span>{oldMap.note}</span>
          <label>Прозрачность<input type="range" min="0.25" max="1" step="0.05" bind:value={oldOpacity} aria-label="Непрозрачность старой карты" /></label>
        {/if}
      {:else}
        <span>{oldMap.note}</span>
        <span class="src">Сам лист:
          {#each oldMap.areas ?? [] as area (area.name)}<a href={area.url} target="_blank" rel="noopener noreferrer">{area.name} — {area.sheet}</a>{/each}
        </span>
      {/if}
      <button class="jump" onclick={() => chooseOldMap(nearestOldMap(otherRegion, oldMap.year))}>{REGIONS[otherRegion].jump} →</button>
    </div>
  {/if}
</div>


{#if placeNode}
  <div class="panel" class:mobile>
    <button class="close" onclick={() => (place = null)} aria-label="Закрыть"><X size={16} strokeWidth={2} /></button>
    <div class="pname">{placeNode.name}</div>
    <div class="psub">{[peopleCount(placeNode.people.length), yearSpan(placeNode)].filter(Boolean).join(' · ')}</div>
    <div class="pbio" class:clamp={!fullIntro}>{placeIntro(placeNode)}</div>
    {#if !fullIntro && placeIntro(placeNode).length > 330}
      <button class="more" onclick={() => (fullIntro = true)}>Читать дальше</button>
    {/if}
    {#if placeStats}<div class="pstats">{placeStats}</div>{/if}

    {#if placeOldMaps.length}
      <div class="ph">На старых картах</div>
      <div class="chips">
        {#each placeOldMaps as item (item.id)}
          <button class:on={oldId === item.id} onclick={() => chooseOldMap(oldId === item.id ? null : item)}>
            {item.label}{#if placeHist?.n[item.label] && !placeHist.q?.includes(item.label)}<span>«{placeHist.n[item.label]}»</span>{/if}
          </button>
        {/each}
      </div>
    {/if}

    {#if placeRoutes.length}
      <div class="ph">Пути через это место</div>
      <div class="proutes">{#each placeRoutes as r (r.id)}{@render routeRow(r)}{/each}</div>
    {/if}

    <div class="ph">Люди</div>
    {#each placePeople.direct as r (r.id)}
      <button class="prow" onclick={() => ongoto(r.id)}>
        <span class="rmain"><span class="rn">{r.name}</span>{#if r.events}<span class="re">{r.events}</span>{/if}</span><span class="rr">{r.rel}</span>
      </button>
    {/each}
    {#if placePeople.others.length}
      {#if showAll}
        {#each placePeople.others as r (r.id)}
          <button class="prow" onclick={() => ongoto(r.id)}>
            <span class="rmain"><span class="rn">{r.name}</span>{#if r.events}<span class="re">{r.events}</span>{/if}</span><span class="rr">{r.rel}</span>
          </button>
        {/each}
      {:else}
        <button class="more" onclick={() => (showAll = true)}>Ещё {placePeople.others.length}: братья, сёстры и другие родственники</button>
      {/if}
    {/if}
  </div>
{/if}

<style>
  .map { position: fixed; inset: 0; background: #f2ede4; z-index: 30; }
  .map :global(.maplibregl-ctrl-attrib) { font-family: Manrope, sans-serif; font-size: 10.5px; }

  /* слой семьи поверх карты */
  .atlas, .era, .panel, .hcard { touch-action: pan-x pan-y; }
  .overlay { position: fixed; inset: 0; z-index: 31; pointer-events: none; overflow: hidden; font-family: Manrope, sans-serif; -webkit-font-smoothing: antialiased; }
  .arcs { position: absolute; left: 0; top: 0; }
  .halo { fill: none; stroke: rgba(242,237,228,.75); stroke-width: 5; stroke-linecap: round; }
  .arc { fill: none; stroke: #8a6a3f; stroke-width: 2; stroke-linecap: round; opacity: .62; }
  .arc.war { stroke: #a4553f; stroke-width: 1.4; opacity: .6; }
  .arc.strong { opacity: 1; stroke-width: 2.4; }
  .arc.war.strong { stroke-width: 2; }
  .arc.draw { stroke-dasharray: 1; animation: draw .9s cubic-bezier(.3,.7,.2,1) both; }
  .km { position: absolute; left: 0; top: 0; padding: 2px 7px; border-radius: 999px; background: #fffdf9; border: 1px solid #e6dccb; color: #6f6250; font-size: 10.5px; font-weight: 700; font-variant-numeric: tabular-nums; white-space: nowrap; box-shadow: 0 2px 8px rgba(60,48,34,.1); }

  .node { position: absolute; left: 0; top: 0; width: 0; height: 0; padding: 0; border: 0; background: none; pointer-events: none; font-family: inherit; transition: opacity .25s ease; animation: pop .22s ease both; }
  .node.dim { opacity: .28; }
  .dot { position: absolute; left: calc(var(--r) * -1); top: calc(var(--r) * -1); width: calc(var(--r) * 2); height: calc(var(--r) * 2); box-sizing: border-box; border-radius: 50%; background: var(--c); border: 2px solid #fffdf9; box-shadow: 0 2px 7px rgba(60,48,34,.28); transition: box-shadow .18s ease; }
  /* прозрачная зона нажатия не меньше 40 px */
  .dot::after { content: ''; position: absolute; left: 50%; top: 50%; width: max(100%, 40px); height: max(100%, 40px); transform: translate(-50%, -50%); border-radius: 50%; }
  .node.group .dot { box-shadow: 0 0 0 5px color-mix(in srgb, var(--c) 22%, transparent), 0 2px 7px rgba(60,48,34,.28); }
  .node.hover .dot, .node:focus-visible .dot { box-shadow: 0 0 0 4px color-mix(in srgb, var(--c) 30%, transparent), 0 3px 10px rgba(60,48,34,.3); }
  .node.picked .dot { box-shadow: 0 0 0 3px #fffdf9, 0 0 0 5.5px var(--c), 0 3px 10px rgba(60,48,34,.3); }
  .node:focus-visible { outline: none; }
  .lbl { position: absolute; white-space: nowrap; font: 600 13px/20px Spectral, serif; color: #2f2a22; padding: 0 6px; border-radius: 6px; text-shadow: 0 0 3px #f2ede4, 0 0 3px #f2ede4, 0 0 6px #f2ede4, 0 0 6px #f2ede4; }
  .lbl i { font: 700 10.5px/20px Manrope, sans-serif; color: #8d8478; margin-left: 5px; font-style: normal; }
  .lbl.below { left: 0; top: calc(var(--r) + 2px); transform: translateX(-50%); }
  .lbl.above { left: 0; bottom: calc(var(--r) + 2px); transform: translateX(-50%); }
  .lbl.right { left: calc(var(--r) + 3px); top: -10px; }
  .lbl.left { right: calc(var(--r) + 3px); top: -10px; }
  .overlay.old .lbl { background: rgba(255,253,249,.92); text-shadow: none; box-shadow: 0 1px 5px rgba(60,48,34,.18); }
  .tip { position: absolute; left: 0; bottom: calc(var(--r) + 8px); transform: translateX(-50%); padding: 4px 9px; border-radius: 8px; background: #3a342b; color: #fffdf9; font-size: 11px; font-weight: 600; white-space: nowrap; opacity: 0; pointer-events: none; transition: opacity .12s ease; z-index: 2; }
  .node.hover, .node:focus-visible { z-index: 3; }
  .node.hover .tip, .node:focus-visible .tip { opacity: 1; }
  @media (hover: none) { .tip { display: none; } }

  .route:focus-visible, .head:focus-visible, .seg button:focus-visible, .chips button:focus-visible, .more:focus-visible, .prow:focus-visible, .close:focus-visible { outline: 2px solid #9a7550; outline-offset: 1px; }
  .node:focus-visible .dot { outline: 2px solid #3a342b; outline-offset: 2px; }

  /* оглавление путей */
  .atlas { position: fixed; left: 26px; top: 22px; z-index: 32; width: 344px; max-width: calc(100vw - 52px); max-height: calc(100vh - 150px); display: flex; flex-direction: column; box-sizing: border-box; border: 1px solid rgba(232,223,210,.9); border-radius: 18px; background: rgba(255,253,249,.94); box-shadow: 0 14px 38px rgba(67,53,38,.13); backdrop-filter: blur(14px); font-family: Manrope, sans-serif; -webkit-font-smoothing: antialiased; }
  .atlas.closed { width: auto; }
  .head { display: flex; align-items: center; justify-content: space-between; gap: 18px; width: 100%; padding: 15px 16px 12px 18px; border: 0; background: none; cursor: pointer; font-family: inherit; text-align: left; }
  .atlas.closed .head { padding: 11px 12px 11px 16px; }
  .eyebrow { display: block; font-size: 10px; font-weight: 700; letter-spacing: 0.22em; text-transform: uppercase; color: #a08f5f; }
  .atlas.closed .eyebrow { display: none; }
  .h { display: block; font-family: Spectral, serif; font-size: 23px; font-weight: 600; color: #322c24; margin-top: 2px; line-height: 1.1; }
  .atlas.closed .h { font-size: 18px; margin: 0; }
  .chev { display: flex; align-items: center; justify-content: center; width: 30px; height: 30px; border-radius: 50%; color: #8d8478; transition: transform .2s ease, background-color .15s ease; }
  .head:hover .chev { background: #f3eee5; }
  .chev.open { transform: rotate(180deg); }
  .cap { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 12px; padding: 0 18px 11px; font-size: 11.5px; color: #756c60; font-variant-numeric: tabular-nums; }
  .key { display: inline-flex; align-items: center; gap: 5px; color: #8d8478; }
  .key i { width: 14px; height: 2.5px; border-radius: 2px; background: #8a6a3f; }
  .key.war i { background: #a4553f; }
  .list { overflow-y: auto; padding: 6px 8px 8px; border-top: 1px solid #f0eadf; }
  .route { display: grid; grid-template-columns: 42px minmax(0, 1fr); column-gap: 6px; width: 100%; padding: 6px 10px; border: 0; border-radius: 10px; background: none; cursor: pointer; font-family: inherit; text-align: left; transition: background-color .15s ease; }
  .route:hover { background: #f5f0e7; }
  .route.on { background: #f1ead9; }
  .route.war.on { background: #f5e6df; }
  .yr { grid-row: span 2; padding-top: 1px; font-size: 11.5px; font-weight: 700; color: #8a6a3f; font-variant-numeric: tabular-nums; }
  .route.war .yr { color: #a4553f; }
  .rt { font-size: 13px; font-weight: 600; color: #352f28; line-height: 1.3; }
  .who { font-size: 11px; color: #8d8478; line-height: 1.35; margin-top: 1px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

  /* переключатель эпохи карты */
  .era { position: fixed; left: 26px; bottom: 26px; z-index: 32; display: flex; align-items: flex-end; gap: 10px; max-width: calc(100vw - 150px); font-family: Manrope, sans-serif; -webkit-font-smoothing: antialiased; }
  .eralabel { margin: 0 0 5px 4px; font-size: 9.5px; font-weight: 700; letter-spacing: 0.14em; text-transform: uppercase; color: #8d8478; text-shadow: 0 0 4px #f2ede4, 0 0 4px #f2ede4; }
  .seg { display: flex; padding: 3px; border-radius: 13px; border: 1px solid #ece5da; background: rgba(255,253,249,.95); box-shadow: 0 6px 18px rgba(70,55,40,.1); backdrop-filter: blur(8px); }
  .seg button { min-width: 52px; height: 34px; padding: 0 12px; border: 0; border-radius: 10px; background: none; color: #756c60; font: 600 12.5px Manrope, sans-serif; font-variant-numeric: tabular-nums; cursor: pointer; transition: background-color .15s ease, color .15s ease; }
  .seg button:hover { background: #f3eee5; }
  .seg button.on { background: #3a342b; color: #fffdf9; }
  .eranote { display: flex; flex-direction: column; gap: 2px; width: 330px; min-width: 0; padding: 8px 12px 7px; border-radius: 13px; border: 1px solid #ece5da; background: rgba(255,253,249,.95); box-shadow: 0 6px 18px rgba(70,55,40,.1); font-size: 11px; line-height: 1.4; color: #756c60; }
  .eranote b { font-size: 12px; color: #352f28; font-weight: 700; }
  .eranote label { display: flex; align-items: center; gap: 10px; margin-top: 4px; font-size: 10.5px; color: #8d8478; }
  .eranote input { flex: 1; accent-color: #9a7550; }
  .eranote .sw { gap: 7px; margin-top: 5px; font-size: 11.5px; font-weight: 600; color: #5b5347; cursor: pointer; }
  .eranote .sw input { flex: none; width: 14px; height: 14px; margin: 0; }
  .eranote .lg { display: flex; flex-wrap: wrap; gap: 2px 12px; margin-top: 2px; font-size: 10.5px; color: #8d8478; }
  .eranote .lg span { display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }
  .eranote .lg i { display: inline-block; width: 7px; height: 7px; border-radius: 50%; box-sizing: border-box; }
  .eranote .lg .f { background: #5b4a36; }
  .eranote .lg .o { border: 1px solid #5b4a36; }
  .eranote .src { display: flex; flex-wrap: wrap; gap: 0 10px; margin-top: 3px; font-size: 10.5px; color: #8d8478; }
  .eranote .src a { color: #8a5a3c; text-decoration: underline; text-decoration-color: rgba(138,90,60,.35); text-underline-offset: 2px; }
  .eranote .jump { align-self: flex-start; margin-top: 5px; padding: 0; border: 0; background: none; font: inherit; font-size: 11px; font-weight: 600; color: #8a5a3c; cursor: pointer; }
  .eranote .jump:hover { text-decoration: underline; }
  .eranote .lg .b { width: 14px; height: 0; border-radius: 0; border-top: 2px dashed rgba(164,85,63,.7); }

  /* карточка селения исторической карты */
  .hcard { position: fixed; left: 0; top: 0; z-index: 33; display: flex; flex-direction: column; gap: 2px; max-width: 250px; padding: 9px 12px 10px; border-radius: 12px; border: 1px solid #e6dccb; background: #fffdf9; box-shadow: 0 8px 24px rgba(60,48,34,.18); font-family: Manrope, sans-serif; font-size: 11.5px; line-height: 1.4; color: #6f6250; pointer-events: none; -webkit-font-smoothing: antialiased; }
  .hcard b { margin-bottom: 3px; font: 600 15px/1.2 Spectral, serif; color: #2f2a22; }
  .hcard b i { font: 500 10.5px Manrope, sans-serif; color: #a4553f; }
  .hcard span { display: grid; grid-template-columns: 46px 1fr; column-gap: 6px; }
  .hcard span.now { color: #2f2a22; font-weight: 600; }
  .hcard em { font-style: normal; font-variant-numeric: tabular-nums; color: #a1978a; }

  /* карточка места */
  .panel { position: fixed; top: 0; right: 0; height: 100%; width: 360px; max-width: 92vw; box-sizing: border-box; background: #fffdf9; border-left: 1px solid #ece5da; box-shadow: -20px 0 50px rgba(60,48,34,0.14); padding: 24px; overflow-y: auto; overflow-x: hidden; z-index: 60; font-family: Manrope, sans-serif; -webkit-font-smoothing: antialiased; animation: din 0.4s cubic-bezier(0.2,0.7,0.2,1) both; }
  .panel.mobile { top: auto; bottom: 0; left: 0; right: 0; width: 100%; max-width: none; height: 60%; border-left: none; border-top: 1px solid #ece5da; border-radius: 22px 22px 0 0; padding-bottom: max(24px, env(safe-area-inset-bottom)); animation-name: up; }
  .close { position: absolute; right: 16px; top: 16px; width: 40px; height: 40px; border-radius: 50%; border: 1px solid #ece5da; background: #fff; color: #8d8478; cursor: pointer; display: flex; align-items: center; justify-content: center; }
  .close:hover { background: #f5efe6; color: #554c42; }
  .pname { font-family: Spectral, serif; font-size: 24px; font-weight: 600; color: #2f2a22; line-height: 1.15; padding-right: 44px; text-wrap: balance; }
  .psub { margin-top: 3px; font-size: 12.5px; color: #8d8478; font-variant-numeric: tabular-nums; }
  .pbio { margin-top: 14px; font-size: 13.5px; line-height: 1.62; color: #4a443b; text-wrap: pretty; }
  .pbio.clamp { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 6; line-clamp: 6; overflow: hidden; }
  .more { display: inline-block; margin-top: 6px; padding: 4px 0; border: 0; background: none; color: #9a7550; font: 600 12px Manrope, sans-serif; cursor: pointer; text-align: left; }
  .more:hover { color: #6f5235; }
  .pstats { margin-top: 12px; font-size: 11.5px; color: #8d8478; line-height: 1.5; }
  .ph { margin: 20px 0 6px; font-size: 9.5px; font-weight: 700; letter-spacing: 0.14em; text-transform: uppercase; color: #a59a8c; }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; }
  .chips button span { margin-left: 6px; font-weight: 500; color: #8a7f6f; }
  .chips button.on span { color: inherit; opacity: .8; }
  .chips button { height: 32px; padding: 0 13px; border-radius: 999px; border: 1px solid #e6dccb; background: #fffdf9; color: #5b5347; font: 600 12px Manrope, sans-serif; font-variant-numeric: tabular-nums; cursor: pointer; }
  .chips button:hover { background: #f5f0e7; }
  .chips button.on { background: #3a342b; border-color: #3a342b; color: #fffdf9; }
  .proutes { margin: 0 -10px; }
  .prow { display: flex; width: 100%; text-align: left; gap: 10px; align-items: baseline; background: none; border: none; border-bottom: 1px solid #f1ece3; padding: 9px 2px; cursor: pointer; font-family: inherit; }
  .prow:hover .rn { color: #9a7550; }
  .rmain { display: flex; flex-direction: column; gap: 2px; min-width: 0; flex: 1; }
  .rn { font-size: 14px; color: #352f28; transition: color .15s ease; }
  .re { font-size: 11px; color: #8d8478; line-height: 1.35; }
  .rr { flex: none; max-width: 42%; font-size: 11px; color: #a08f5f; text-align: right; }

  @media (max-width: 640px) {
    .atlas { left: 12px; top: 12px; width: calc(100vw - 24px); max-width: none; max-height: 62vh; border-radius: 16px; }
    .atlas.closed { width: auto; }
    .era { left: 12px; bottom: 74px; flex-direction: column-reverse; align-items: flex-start; max-width: calc(100vw - 84px); }
    .eranote { width: auto; }
  }
  @media (prefers-reduced-motion: reduce) {
    .arc.draw, .node, .panel { animation: none; }
  }
  @keyframes draw { from { stroke-dashoffset: 1; } to { stroke-dashoffset: 0; } }
  @keyframes pop { from { opacity: 0; } }
  @keyframes din { from { transform: translateX(46px); opacity: 0; } to { transform: none; opacity: 1; } }
  @keyframes up { from { transform: translateY(46px); opacity: 0; } to { transform: none; opacity: 1; } }
</style>
