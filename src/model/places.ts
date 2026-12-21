import type { Tree, GEvent, Indi } from '../gedcom/types';
import { fmtDate, isMil, nameParts, yr } from './derive';

export type PlaceKind = 'home' | 'home2' | 'origin' | 'war' | 'other';

export interface MapPlace {
  key: string;
  lat: number;
  lon: number;
  name: string;
  fullNames: string[];
  kind: PlaceKind;
  people: string[]; // ids
  events: PlaceEvent[];
  counts: Record<string, number>;
  /** Первый и последний датированный год семейных событий в этом месте. */
  years: [number, number] | null;
}

export interface PlaceEvent {
  personId: string;
  person: string;
  label: string;
  date: string | null;
  year: number | null;
  war: boolean;
}

/** На карте два смысловых цвета: семейные места и места военной судьбы. */
export const placeColor = (k: PlaceKind) => (k === 'war' ? '#a4553f' : '#a98a45');

function kindOf(s: string): PlaceKind {
  if (/Никольское|Молчаново|Камышлы|Пенз/i.test(s)) return 'origin';
  if (/Бузат|Талач[её]во|Кузьминовка/i.test(s)) return 'home2';
  if (/Ф[её]доровка|Верхнеяушево|Ивановка|Покровка|Алёшкино/i.test(s)) return 'home';
  return 'other';
}

const PLACE_NAME = /(?:^|[\s,(/])(?:с|д|г|пос|дер|село|сельцо|гор)\.?\s+([А-ЯЁ][А-Яа-яё-]+(?:\s[А-ЯЁ][а-яё-]+)?)/;

/** Короткое имя населённого пункта из строки PLAC: первое «с./д./г. Название», иначе первый сегмент. */
export function shortPlace(s: string): string {
  const first = s.split(',')[0].trim();
  const m = s.match(PLACE_NAME);
  if (!m) return first;
  // «кладбище №2, г. Салават» — отдельная точка: оставляем уточнение, чтобы не путать с самим городом
  if (/^кладбище\s*№/i.test(first)) return `${m[1]}, ${first}`;
  return m[1];
}

interface IndiEvent {
  event: GEvent;
  label: string;
  war: boolean;
  role: 'birt' | 'deat' | 'buri' | 'resi' | 'even';
}

const WAR_EVENT = /бой|боев|служб|ранен|плен|мобилизац|переправ|форсирован|пересыльн|госпитал|фронт/i;
const WAR_YEARS = (y: number | null) => y != null && y >= 1941 && y <= 1945;

const year = (e?: GEvent): number | null => { const y = yr(e?.date); return y ? +y : null; };

const indiEvents = (tree: Tree, id: string): IndiEvent[] => {
  const p = tree.indi[id];
  // гибель и первичное захоронение фронтовика — военные события, даже если записаны как DEAT/BURI
  const fallen = WAR_YEARS(year(p.deat)) && (!!p.deat?.type || isMil(p));
  const events: IndiEvent[] = [];
  if (p.birt) events.push({ event: p.birt, label: 'Рождение', war: false, role: 'birt' });
  if (p.deat) events.push({ event: p.deat, label: p.deat.type || 'Смерть', war: fallen, role: 'deat' });
  if (p.buri) events.push({ event: p.buri, label: 'Захоронение', war: fallen, role: 'buri' });
  if (p.resi) events.push({ event: p.resi, label: 'Жительство', war: false, role: 'resi' });
  for (const event of p.events) {
    events.push({ event, label: event.type || 'Событие', war: WAR_EVENT.test(event.type || ''), role: 'even' });
  }
  return events;
};

const placeKey = (e: GEvent): string | null =>
  e.lat == null || e.lon == null ? null : e.lat.toFixed(3) + ',' + e.lon.toFixed(3);

const fullName = (p: Indi): string => { const np = nameParts(p); return [np.main, np.sub].filter(Boolean).join(' '); };

function placeText(p: MapPlace): string {
  return [p.name, ...p.fullNames].join(' ');
}

function families(p: MapPlace): string[] {
  const counts: Record<string, number> = {};
  for (const e of p.events) {
    const surname = e.person.split(/\s+/)[0]?.replace(/[(),.]/g, '');
    if (!surname || surname.length < 3 || /^[А-ЯЁ][а-яё]+вич/.test(surname)) continue;
    counts[surname] = (counts[surname] || 0) + 1;
  }
  return Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 4).map(([name]) => name);
}

function familyLine(p: MapPlace): string {
  const names = families(p);
  return names.length ? `В дереве с этим местом связаны ${names.join(', ')}.` : '';
}

function knownPlaceIntro(p: MapPlace): string | null {
  const text = placeText(p);
  if (/Ф[её]доровк|Нижн[иі]е?\s+Балыкл/i.test(text)) {
    return 'Фёдоровка, в документах также Нижняя Балыкла, — главный семейный узел этого древа. Село складывалось из нескольких переселенческих потоков: из Армиёва, Стерли и Мукатаева, через Изяк-Никитино, а в 1812 году — из Алмантаева, Камышлы тож. Соглашение 1812 года перечисляет переселенцев поимённо; среди мордвы назван Андрей Иванов, будущий родоначальник фёдоровских Камышловых по наиболее сильной документальной версии. Здесь сошлись Камышловы, Ларины, Пашины, Бекины и Беловы.';
  }
  if (/Камышл|Алмантаев|Камышлыкулев/i.test(text)) {
    return 'Камышлы — прежнее Алмантаево, встречающееся также как Камышлыкулево, — уфимский исток Камышловых. Поселенцы получили эту землю от башкир Минской волости в 1779 году на шестьдесят лет. В ревизии 1795 года здесь жил шестнадцатилетний Андрей, сын Ивана Моисеева. В январе 1812 года жители Камышлы заключили соглашение перед уходом на земли Стерлитамакского уезда; среди переселенцев назван Андрей Иванов, а одним из пунктов назначения стала Фёдоровка, Нижняя Балыкла тож.';
  }
  if (/Молчанов/i.test(text)) {
    return 'Молчаново, оно же Тумалей Молчаново тож в старых описаниях, — мокшанский пензенский исток Антошкиных. Здесь жили Макей (Макейка Учкин), Антон Макеевич и его сыновья Иван, Кузьма и Илья; РС 1811 фиксирует этот двор ещё до переселения. Место важно не только как точка рождения рода: рядом с Мокшей были корабельные леса, пристани и лашманная повинность, а около Каменного Брода существовала пристань, куда вывозили дубняк для флота. Из этого мира казённых повинностей семьи сыновей Антона в 1816 году переходят в оренбургскую Кузьминовку.';
  }
  if (/Кузьминовк|Татлыбай|Балыклы/i.test(text)) {
    return 'Кузьминовка в ревизиях называется Татлыбай Балыклы / Балаклы, Кузьминовка тож. Это мокшанское село переселенцев из Пензенской губернии и главный оренбургский узел Антошкиных: в 1816 году сюда по указу Оренбургской казённой палаты пришли семьи Ивана, Кузьмы и Ильи, сыновей Антона Макеевича из Молчанова. Сам указ не найден, но контекст указывает на казённый перевод ясашных/государственных крестьян, связанных с рекрутской и лашманной повинностью, адмиралтейскими работами и заготовкой строевого леса. Здесь фамилия Антошкин закрепляется документально, здесь в ревизиях и метриках видны большие семьи Ивана, Кузьмы и Ильи, а позднее через Варвару Филипповну Антошкину эта ветвь соединяется с Лариными и фёдоровским кругом.';
  }
  // «Никольское тож» — церковное имя и у Семилея: к нему рассказ о Тоябах не относится
  if (!/Семилей/i.test(text) && /Никольск|Тояб|Таяб|Самар|Ставропольск/i.test(text)) {
    return 'Никольское, Тоябы тож — вероятный ранний исток Камышловых до Камышлы. Сейчас сильнее всего выглядит локализация как Новая Таяба в Челно-Вершинском районе Самарской области: у неё фиксируется позднее название Никольское, переселенческая связь с Большой/Старой Таябой и подселение мордвы в XVIII веке. Поэтому путь семьи читается как Тоябинский куст Среднего Поволжья → Камышлы → Фёдоровка.';
  }
  if (/Студ[её]н|Базел|Базил/i.test(text)) {
    return 'Студёный Ключ и Базелево (в старых документах — сельцо Базилевка, Студёный Ключ тож) — соседние селения одного помещичьего имения, сейчас деревня Базелево Фёдоровского района рядом с Дедовом. В 1810–1830-х годах эти земли с выселками Константиновкой, Прасковьиным, Дедовом и Васильевкой принадлежали помещице Прасковье Ивановне — вдове поручика Куроедова, во втором браке титулярной советнице Эннатской. Её крестьян собирали отовсюду: в 1830–1832 годах в Константиновку переводили семьи из куроедовских вотчин Симбирской и Саратовской губерний, а Петра Корниловича купили в 1820 году в Бузулукском уезде. В 1842 году крестьян поделили наследники поручика Константина Фёдоровича Куроедова, а в ревизии 1850 года прежние семьи Константиновки — Мирона Федотова, Андрея Дорофеева, Полиектовых, Алексея Матвеева, Петра Корниловича — записаны уже в сельце Базилевке: выселок получил имя новых владельцев. Новое имя селение получило по Базилевым: дочь Куроедова Дарья Константиновна вышла замуж за Ивана Васильевича Базилева, директора Оренбургской гимназии в Уфе. В 1861 году в имении Базилева было 32 двора, 223 крестьянина, 19 дворовых и 1500 десятин земли. После отмены крепостного права крестьяне записались в мещане, а землю выкупили лишь в 1903 году — 228 десятин на Базилевское товарищество. Отсюда идёт линия Логиновых.';
  }
  if (/Богородск|Булгаков/i.test(text)) {
    return 'Богородское, Булгаково тож, — село Бузулукского уезда при речке Нечайке, сейчас Булгаково Бузулукского района Оренбургской области. Здесь, у помещиков Булгаковых, жили крепостные предки Логиновых: Михаил Савельевич, его сын Корнилий с женой Василисой Романовной и внук Пётр. В 1795 году селом владел Николай Михайлович Булгаков — уфимский чиновник, бузулукский окружной, а затем губернский предводитель дворянства. После него в документах появляется вдова его сына, гвардии прапорщика Алексея Николаевича, — Любовь Карловна, урождённая Нейминова (1778–1848): в 1820 году она продала Петра Корниловича помещице Куроедовой в Стерлитамакский уезд. Ревизская сказка 1782 года по Бузулукскому уезду не сохранилась, поэтому ранние поколения известны лишь с 1790-х годов.';
  }
  if (/Талач|Мокшин/i.test(text)) {
    return 'Талачёво, историческое Талачево-Мокшино, — родное место материнской линии Рахматуллиных. Название деревни связывают с именем Таласа Мирясева: в 1669 году башкиры Мукшинской волости Талас и Супай Мирясевы были припущены вотчинниками Яик-Суби-Минской волости на земли по реке Асаф с ежегодной платой по 4 куницы и одному батману мёда. К началу XIX века в 22 дворах жили 70 башкир и 75 тептярей; X ревизия учла 61 башкира-вотчинника, 218 безземельных башкир и тептярей из татар. В 1875 году селение составляло Талач-Мокшинское общество Верхне-Усинской волости, позднее вошло в Бегеняш-Абукановскую волость Стерлитамакского уезда; рождения жителей записывали в мусульманские метрические книги Стерлитамака. В 1914 году здесь насчитывалось 239 дворов и 1374 жителя, а перепись 1920 года — 274 двора и 1491 жителя, то есть округлённо около 275 дворов и полутора тысяч человек. В годы Великой Отечественной войны из деревни ушли на фронт более 200 человек. Отсюда в XX веке Закарьян Файзуллович переехал в Фёдоровку.';
  }
  if (/Ивановк/i.test(text)) {
    return 'Ивановка — фёдоровская Ивановка, важная для линии Сидоровых. В данных это место специально отделено от одноимённых Ивановок губернии: наша привязка идет к Фёдоровской волости и переписи 1917 года.';
  }
  if (/Кандалакш/i.test(text)) {
    return 'Кандалакша — северная точка линии Виноградовых. Отсюда пришлая для Фёдоровки ветвь Валентина Фёдоровича Виноградова; дальше корни, вероятно, надо искать в севернорусском направлении, возможно в Вологодской области.';
  }
  if (/Покровк/i.test(text)) {
    return 'Покровка — соседнее фёдоровское место в семейной памяти и документах. Для дерева это не отдельный древний исток, а локальная точка внутри того же сельского круга Фёдоровского района.';
  }
  if (/Верхнеяушев|Яушев/i.test(text)) {
    return 'Яушево/Верхнеяушево появляется в военных документах рядом с Фёдоровкой. Для Камышловых это, вероятно, административная или учетная путаница: основная родина ветви по метрикам и книгам памяти — Фёдоровка.';
  }
  if (/Городок/i.test(text)) {
    return 'Городок в Витебской области — место захоронения Егора Назаровича Белова из Фёдоровки. Он погиб 28 ноября 1943 года, когда 32-я Смоленская кавалерийская дивизия вела тяжелые бои на ближних подступах к Городку, еще до большой декабрьской Городокской операции. Точную точку гибели донесение не называет; надежно известно место первичного захоронения: в 2 км западнее г. Городок.';
  }
  if (/Сыч[её]в|Нетертовк|Смоленск/i.test(text)) {
    return 'Нетертовка в Сычёвском районе Смоленской области — место гибели Николая Романовича Камышлова. В Книге памяти и карточке «Памяти народа» он указан как телефонист, младший сержант, погибший 12 марта 1943 года и похороненный у деревни Нетертовка. В донесении ближайшим родственником названа жена Нина Андреевна, поэтому это место подтверждает его военную судьбу, но не само родство с Романом.';
  }
  if (/Беларус/i.test(text)) {
    return 'Беларусское направление в дереве относится к боям 1943 года. Для Егора Назаровича Белова это путь от фёдоровского призыва к 121-му кавалерийскому полку 32-й Смоленской кавдивизии и гибели на подступах к Городку.';
  }
  return null;
}

export function placeIntro(p: MapPlace): string {
  const known = knownPlaceIntro(p);
  if (known) return known;
  const names = Object.entries(p.counts).sort((a, b) => b[1] - a[1]).map(([k]) => k.toLowerCase());
  const core = names.slice(0, 3).join(', ');
  const tail = familyLine(p);
  if (p.kind === 'origin') return `${p.name} — ранний исток ветви: ${core || 'связанные события'}. ${tail}`.trim();
  if (p.kind === 'home' || p.kind === 'home2') return `${p.name} — семейное место: ${core || 'жизнь нескольких поколений'}. ${tail}`.trim();
  if (p.kind === 'war') return `${p.name} — место фронтовой судьбы: ${core || 'военное событие'}. ${tail}`.trim();
  return `${p.name} — ${core || 'связанное место'} в дереве. ${tail}`.trim();
}

/** Места с координатами (агрегируем по округлённым координатам), + кто с ними связан. */
export function mapPlaces(tree: Tree): MapPlace[] {
  const by: Record<string, MapPlace> = {};
  const names: Record<string, Record<string, number>> = {};
  for (const id of Object.keys(tree.indi)) {
    const seen = new Set<string>();
    const personName = fullName(tree.indi[id]);
    for (const { event: e, label, war } of indiEvents(tree, id)) {
      const key = placeKey(e);
      if (!key) continue;
      const place = (by[key] ||= { key, lat: e.lat!, lon: e.lon!, name: '', fullNames: [], kind: 'other', people: [], events: [], counts: {}, years: null });
      if (e.plac) {
        if (!place.fullNames.includes(e.plac)) place.fullNames.push(e.plac);
        const short = shortPlace(e.plac);
        (names[key] ||= {})[short] = (names[key][short] || 0) + 1;
      }
      const y = year(e);
      if (y != null) place.years = place.years ? [Math.min(place.years[0], y), Math.max(place.years[1], y)] : [y, y];
      place.counts[label] = (place.counts[label] || 0) + 1;
      place.events.push({ personId: id, person: personName, label, date: fmtDate(e.date), year: y, war });
      if (!seen.has(key)) { seen.add(key); place.people.push(id); }
    }
  }
  for (const place of Object.values(by)) {
    // имя — самое частое короткое название среди записей этого места (при равенстве — первое встреченное)
    const ranked = Object.entries(names[place.key] || {}).sort((a, b) => b[1] - a[1]);
    place.name = ranked[0]?.[0] || '';
    // место военной судьбы — если с ним связаны только военные события
    place.kind = place.events.every((e) => e.war) ? 'war' : kindOf(place.fullNames.join(' '));
  }
  return Object.values(by).sort((a, b) => b.people.length - a.people.length);
}

/** Места (по названию), у которых НИ В ОДНОЙ записи нет координат — их не видно на карте. */
export function placesMissingCoords(tree: Tree): { name: string; people: number }[] {
  const withCoord = new Set<string>();
  const located: string[] = [];
  const without: Record<string, { ids: Set<string>; full: Set<string> }> = {};
  for (const id of Object.keys(tree.indi)) {
    for (const { event: e } of indiEvents(tree, id)) {
      if (!e.plac) continue;
      const nm = shortPlace(e.plac);
      if (e.lat != null && e.lon != null) { withCoord.add(nm); located.push(e.plac); }
      else {
        const entry = (without[nm] ||= { ids: new Set(), full: new Set() });
        entry.ids.add(id);
        entry.full.add(e.plac);
      }
    }
  }
  // «Витебская обл., Городокский р-н» покрыто точкой «…Городокский р-н, г. Городок, западнее 2 км»
  const covered = (plac: string) => located.some((other) => other.startsWith(plac) || plac.startsWith(other));
  return Object.entries(without)
    .filter(([nm, entry]) => !withCoord.has(nm) && ![...entry.full].every(covered))
    .map(([name, entry]) => ({ name, people: entry.ids.size }))
    .sort((a, b) => b.people - a.people);
}

const R_EARTH = 6371;
export function distanceKm(a: { lat: number; lon: number }, b: { lat: number; lon: number }): number {
  const rad = Math.PI / 180;
  const h = Math.sin(((b.lat - a.lat) * rad) / 2) ** 2 +
    Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(((b.lon - a.lon) * rad) / 2) ** 2;
  return 2 * R_EARTH * Math.asin(Math.sqrt(h));
}

/** Переезд дальше этого расстояния считаем переселением, ближе — жизнью в одной округе. */
export const FAR_KM = 60;
/** Точки ближе этого расстояния (кладбище у города и т. п.) для путей считаются одним местом. */
const SAME_PLACE_KM = 3;

export interface FamilyRoute {
  id: string;
  kind: 'mig' | 'war';
  /** Точки пути по порядку: две для переселения, две и больше для фронтового пути. */
  stops: MapPlace[];
  km: number;
  far: boolean;
  /** Кто проделал путь (id персон). */
  people: string[];
  /** «Антошкины, Талаевы» либо полное имя, если человек один. */
  who: string;
  /** Первый год, когда документы застают семью в конце пути. */
  year: number | null;
  /** Последний год, когда семья ещё записана в начале пути (нижняя граница переезда). */
  after: number | null;
}

interface Stop { key: string; year: number | null; war: boolean; role: IndiEvent['role'] | 'child'; }

const RANK: Record<Stop['role'], number> = { birt: 0, resi: 1, even: 1, child: 1, deat: 2, buri: 3 };

function familyNames(tree: Tree, ids: string[]): string {
  if (ids.length === 1) return fullName(tree.indi[ids[0]]);
  const counts: Record<string, number> = {};
  for (const id of ids) {
    let s = (tree.indi[id].surn || '').trim();
    if (!s) continue;
    s = s.replace(/(ов|ев|ёв|ин|ын)а$/, '$1').replace(/(ск|цк)ая$/, '$1ий');
    const plural = /(ов|ев|ёв|ин|ын)$/.test(s) ? s + 'ы' : /(ск|цк)ий$/.test(s) ? s.replace(/ий$/, 'ие') : s;
    counts[plural] = (counts[plural] || 0) + 1;
  }
  const names = Object.entries(counts).sort((a, b) => b[1] - a[1]).map(([name]) => name);
  if (!names.length) return ids.slice(0, 2).map((id) => fullName(tree.indi[id])).join(', ');
  return names.slice(0, 3).join(', ');
}

/**
 * Пути семьи, выведенные из GEDCOM, а не заданные вручную:
 *  — человек родился в одном месте, а жил, растил детей, умер или похоронен в другом;
 *  — потомок появляется в месте, где предок по документам не бывал (переезд пришёлся на поколения без записей);
 *  — фронтовой путь: от дома к местам боёв, ранения, гибели.
 * Одинаковые переезды разных людей сливаются в один путь.
 */
export function familyRoutes(tree: Tree, places: MapPlace[]): FamilyRoute[] {
  // кладбище в двух километрах от города — для пути то же место, что и город
  const anchor = new Map<string, MapPlace>();
  for (const place of places) {
    const near = places.filter((other) => distanceKm(place, other) <= SAME_PLACE_KM);
    anchor.set(place.key, near.sort((a, b) => b.people.length - a.people.length)[0]);
  }
  const stopOf = (e: GEvent, war: boolean, role: Stop['role']): Stop | null => {
    const key = placeKey(e);
    const place = key ? anchor.get(key) : null;
    return place ? { key: place.key, year: year(e), war, role } : null;
  };

  /** Места жизни по порядку: рождение → жительство, события, рождения детей (по годам) → смерть → захоронение. */
  const paths = new Map<string, Stop[]>();
  const pathOf = (id: string): Stop[] => {
    const cached = paths.get(id);
    if (cached) return cached;
    const person = tree.indi[id];
    const stops = indiEvents(tree, id)
      .map(({ event, war, role }) => stopOf(event, war, role))
      .filter((s): s is Stop => s != null);
    // родитель был там, где родился ребёнок
    for (const famId of person.fams) {
      for (const childId of tree.fam[famId]?.chil || []) {
        const birth = tree.indi[childId]?.birt;
        const stop = birth && year(birth) != null ? stopOf(birth, false, 'child') : null;
        if (stop) stops.push(stop);
      }
    }
    // недатированное «жительство»: в уже известном месте ничего не добавляет, в новом — относим к концу жизни
    const known = stops.filter((s) => !(s.role === 'resi' && s.year == null && stops.some((o) => o !== s && o.key === s.key)));
    let carried = known.find((s) => s.role === 'birt')?.year ?? -Infinity;
    const path = known
      .map((stop, index) => {
        if (stop.year != null) carried = stop.year;
        const at = stop.year ?? (stop.role === 'resi' ? Infinity : carried);
        return { stop, index, at };
      })
      .sort((a, b) => RANK[a.stop.role] - RANK[b.stop.role] || (RANK[a.stop.role] === 1 ? a.at - b.at : 0) || a.index - b.index)
      .map((item) => item.stop);
    paths.set(id, path);
    return path;
  };

  const moves = new Map<string, { from: string; to: string; people: Set<string>; year: number | null; after: number | null }>();
  const addMove = (from: Stop, to: Stop, who: string) => {
    const id = `${from.key}>${to.key}`;
    const move = moves.get(id) || { from: from.key, to: to.key, people: new Set<string>(), year: null, after: null };
    move.people.add(who);
    if (to.year != null) move.year = move.year == null ? to.year : Math.min(move.year, to.year);
    if (from.year != null) move.after = move.after == null ? from.year : Math.max(move.after, from.year);
    moves.set(id, move);
  };
  const byKey = new Map(places.map((p) => [p.key, p]));
  const routes: FamilyRoute[] = [];
  const length = (stops: MapPlace[]) => stops.slice(1).reduce((sum, s, i) => sum + distanceKm(stops[i], s), 0);

  /** Ближайшие предки по каждой линии, у которых есть хоть одно мирное место. */
  const placedAncestors = (id: string, depth = 0): string[] => {
    const fam = tree.indi[id]?.famc ? tree.fam[tree.indi[id].famc!] : null;
    if (!fam || depth > 4) return [];
    return [fam.husb, fam.wife].flatMap((pid) => {
      if (!pid || !tree.indi[pid]) return [];
      return pathOf(pid).some((s) => !s.war) ? [pid] : placedAncestors(pid, depth + 1);
    });
  };

  for (const id of Object.keys(tree.indi)) {
    const path = pathOf(id);
    const peace = path.filter((s) => !s.war);

    for (let i = 1; i < peace.length; i++) {
      if (peace[i - 1].key !== peace[i].key && !path.slice(path.indexOf(peace[i - 1]), path.indexOf(peace[i])).some((s) => s.war)) {
        addMove(peace[i - 1], peace[i], id);
      }
    }

    const front = path.filter((s) => s.war);
    if (front.length) {
      const before = path.slice(0, path.indexOf(front[0])).filter((s) => !s.war);
      const home = before[before.length - 1] || peace[0];
      const keys = [home, ...front].filter(Boolean).map((s) => s.key).filter((key, i, all) => key !== all[i - 1]);
      if (keys.length > 1) {
        const stops = keys.map((key) => byKey.get(key)!);
        const dated = [...front].reverse().find((s) => s.year != null);
        routes.push({ id: `war:${id}`, kind: 'war', stops, km: length(stops), far: true, people: [id], who: fullName(tree.indi[id]), year: dated?.year ?? year(tree.indi[id].deat), after: home?.year ?? null });
      }
    }

    // потомок появляется там, где предок не бывал
    const first = peace[0];
    if (!first) continue;
    for (const ancestorId of placedAncestors(id)) {
      const own = pathOf(ancestorId).filter((s) => !s.war);
      const last = own[own.length - 1];
      if (own.some((s) => s.key === first.key)) continue;
      if (last.year != null && first.year != null && last.year > first.year) continue;
      addMove(last, first, id);
    }
  }

  for (const move of moves.values()) {
    const stops = [byKey.get(move.from)!, byKey.get(move.to)!];
    const km = length(stops);
    const people = [...move.people];
    routes.push({ id: `mig:${move.from}>${move.to}`, kind: 'mig', stops, km, far: km >= FAR_KM, people, who: familyNames(tree, people), year: move.year, after: move.year == null ? move.after : Math.min(move.after ?? move.year, move.year) });
  }
  return routes.sort((a, b) => (a.year ?? a.after ?? 9999) - (b.year ?? b.after ?? 9999) || b.km - a.km);
}
