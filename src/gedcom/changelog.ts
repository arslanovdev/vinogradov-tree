// Человекочитаемый журнал изменений между двумя версиями GEDCOM.
// Сравнение структурное: записи по xref, внутри записи — факты первого уровня.

export interface GNode {
  tag: string;
  value: string;
  children: GNode[];
}

export interface GRecord extends GNode {
  xref: string;
}

const LINE = /^(\d+)\s+(?:(@[^@]+@)\s+)?(\S+)(?:\s(.*))?$/;

export function parseRecords(text: string): Map<string, GRecord> {
  const records = new Map<string, GRecord>();
  const stack: GNode[] = [];
  for (const raw of text.replace(/^﻿/, '').split(/\r?\n/)) {
    if (!raw.trim()) continue;
    const m = LINE.exec(raw);
    if (!m) continue;
    const level = Number(m[1]);
    const tag = m[3];
    const value = m[4] ?? '';
    if (level > 0 && (tag === 'CONC' || tag === 'CONT')) {
      const parent = stack[level - 1];
      if (parent) parent.value += (tag === 'CONT' ? '\n' : '') + value;
      continue;
    }
    const node: GNode = { tag, value, children: [] };
    stack.length = level;
    if (level === 0) {
      if (m[2]) records.set(m[2], { ...node, xref: m[2] } as GRecord);
      stack[0] = m[2] ? records.get(m[2])! : node;
    } else {
      stack[level - 1]?.children.push(node);
      stack[level] = node;
    }
  }
  return records;
}

function serialize(n: GNode): string {
  return `${n.tag} ${n.value}{${n.children.map(serialize).join('|')}}`;
}

const LABEL: Record<string, string> = {
  NAME: 'Имя', SEX: 'Пол', BIRT: 'Рождение', CHR: 'Крещение', BAPM: 'Крещение', DEAT: 'Смерть',
  BURI: 'Погребение', MARR: 'Брак', DIV: 'Развод', RESI: 'Проживание', OCCU: 'Занятие',
  EVEN: 'Событие', NOTE: 'Заметка', SOUR: 'Источник', OBJE: 'Медиа', FAMC: 'Родители',
  FAMS: 'Своя семья', HUSB: 'Муж', WIFE: 'Жена', CHIL: 'Ребёнок', _CONF: 'Уверенность',
  _TODO: 'Задача', TITL: 'Название', ABBR: 'Краткое название', ADDR: 'Адрес', RELI: 'Вероисповедание',
  EDUC: 'Образование', NATI: 'Национальность', TITL_I: 'Титул',
};

export interface Ctx {
  name(xref: string): string;
  source(xref: string): string;
}

function child(n: GNode, tag: string): GNode | undefined {
  return n.children.find((c) => c.tag === tag);
}

function clean(s: string): string {
  return s.replace(/\s+/g, ' ').trim();
}

function citation(n: GNode, ctx: Ctx): string {
  const page = child(n, 'PAGE')?.value;
  const src = /^@.+@$/.test(n.value) ? ctx.source(n.value) : clean(n.value);
  return page ? `${src}: ${clean(page)}` : src;
}

/** Факт одной строкой — то, что нужно перенести в другое древо. */
export function describe(n: GNode, ctx: Ctx): string {
  const label = n.tag === 'EVEN' && child(n, 'TYPE') ? child(n, 'TYPE')!.value : LABEL[n.tag] ?? n.tag;
  if (n.tag === 'SOUR') return `${label}: ${citation(n, ctx)}`;
  if (['FAMC', 'FAMS', 'HUSB', 'WIFE', 'CHIL'].includes(n.tag)) {
    const extra = child(n, 'PEDI') ? ` (${child(n, 'PEDI')!.value})` : '';
    return `${label}: ${ctx.name(n.value)}${extra}`;
  }
  if (n.tag === 'OBJE') {
    return `${label}: ${clean(child(n, 'TITL')?.value ?? '')} [${child(n, 'FILE')?.value ?? n.value}]`;
  }
  if (n.tag === 'NAME') {
    const type = child(n, 'TYPE') ?? child(n, '_TYPE');
    return `${label}: ${n.value.replace(/\//g, '').trim()}${type ? ` (${type.value})` : ''}`;
  }
  const parts: string[] = [];
  if (n.value) parts.push(clean(n.value));
  for (const c of n.children) {
    if (c.tag === 'TYPE' && n.tag === 'EVEN') continue;
    if (c.tag === 'DATE' || c.tag === 'PLAC' || c.tag === 'ADDR' || c.tag === 'AGE' || c.tag === 'CAUS') {
      parts.push(clean(c.value));
    } else if (c.tag === 'NOTE') {
      parts.push(`примечание: ${clean(c.value)}`);
    } else if (c.tag === 'SOUR') {
      parts.push(`источник — ${citation(c, ctx)}`);
    }
  }
  return `${label}: ${parts.join('; ') || '(без подробностей)'}`;
}

function wordDiff(a: string, b: string): string {
  const x = clean(a).split(' ');
  const y = clean(b).split(' ');
  let p = 0;
  while (p < x.length && p < y.length && x[p] === y[p]) p++;
  let s = 0;
  while (s < x.length - p && s < y.length - p && x[x.length - 1 - s] === y[y.length - 1 - s]) s++;
  const ctxWords = 6;
  const pre = x.slice(Math.max(0, p - ctxWords), p).join(' ');
  const post = x.slice(x.length - s, Math.min(x.length, x.length - s + ctxWords)).join(' ');
  const removed = x.slice(p, x.length - s).join(' ');
  const added = y.slice(p, y.length - s).join(' ');
  const lead = p > ctxWords ? '… ' : '';
  const tail = s > ctxWords ? ' …' : '';
  const del = removed ? `~~${removed}~~ ` : '';
  const ins = added ? `**${added}**` : '';
  return `${lead}${pre} ${del}${ins} ${post}${tail}`.replace(/\s+/g, ' ').trim();
}

export type Change =
  | { kind: 'added'; text: string }
  | { kind: 'removed'; text: string }
  | { kind: 'changed'; text: string };

function pairKey(n: GNode): string {
  if (['FAMC', 'FAMS', 'HUSB', 'WIFE', 'CHIL', 'SOUR'].includes(n.tag)) return `${n.tag} ${n.value}`;
  if (n.tag === 'EVEN') return `EVEN ${child(n, 'TYPE')?.value ?? ''}`;
  if (n.tag === 'OBJE') return `OBJE ${child(n, 'FILE')?.value ?? n.value}`;
  return n.tag;
}

export function diffRecord(before: GNode, after: GNode, ctx: Ctx): Change[] {
  const left = before.children.map((n) => ({ n, s: serialize(n) }));
  const right = after.children.map((n) => ({ n, s: serialize(n) }));
  const unmatchedLeft = [...left];
  const unmatchedRight: typeof right = [];
  for (const r of right) {
    const i = unmatchedLeft.findIndex((l) => l.s === r.s);
    if (i >= 0) unmatchedLeft.splice(i, 1);
    else unmatchedRight.push(r);
  }
  const changes: Change[] = [];
  for (const r of unmatchedRight) {
    const i = unmatchedLeft.findIndex((l) => pairKey(l.n) === pairKey(r.n));
    if (i < 0) {
      changes.push({ kind: 'added', text: describe(r.n, ctx) });
      continue;
    }
    const l = unmatchedLeft.splice(i, 1)[0];
    const a = describe(l.n, ctx);
    const b = describe(r.n, ctx);
    changes.push({ kind: 'changed', text: a === b ? `${b} (изменены вложенные данные)` : wordDiff(a, b) });
  }
  for (const l of unmatchedLeft) changes.push({ kind: 'removed', text: describe(l.n, ctx) });
  return changes;
}

function personName(r: GRecord | undefined): string {
  if (!r) return '?';
  const name = child(r, 'NAME')?.value.replace(/\//g, '').replace(/\s+/g, ' ').trim() || '(без имени)';
  const birth = child(r, 'BIRT');
  const year = birth && /\d{4}/.exec(child(birth, 'DATE')?.value ?? '')?.[0];
  return year ? `${name} (${year})` : name;
}

export interface ChangelogOptions {
  baseLabel: string;
  headLabel: string;
  commits?: string[];
}

export function buildChangelog(beforeText: string, afterText: string, options: ChangelogOptions): string {
  const before = parseRecords(beforeText);
  const after = parseRecords(afterText);
  const lookup = (x: string) => after.get(x) ?? before.get(x);
  const familyName = (x: string): string => {
    const f = lookup(x);
    if (!f) return x;
    const spouses = f.children.filter((c) => c.tag === 'HUSB' || c.tag === 'WIFE').map((c) => personName(lookup(c.value)));
    return `${spouses.join(' + ') || 'семья'} [${x}]`;
  };
  const ctx: Ctx = {
    name: (x) => {
      const r = lookup(x);
      if (!r) return x;
      return r.tag === 'FAM' ? familyName(x) : `${personName(r)} [${x}]`;
    },
    source: (x) => {
      const r = lookup(x);
      return clean(r ? child(r, 'ABBR')?.value ?? child(r, 'TITL')?.value ?? x : x);
    },
  };

  const sections: Record<'INDI' | 'FAM' | 'SOUR' | 'OTHER', string[]> = { INDI: [], FAM: [], SOUR: [], OTHER: [] };
  const counts = { added: 0, removed: 0, changed: 0 };
  const ids = [...new Set([...before.keys(), ...after.keys()])];
  const order = (x: string) => {
    const m = /^@([A-Z_]+)(\d+)@$/.exec(x);
    return m ? [m[1], Number(m[2])] as const : [x, 0] as const;
  };
  ids.sort((a, b) => {
    const [pa, na] = order(a);
    const [pb, nb] = order(b);
    return pa === pb ? na - nb : pa < pb ? -1 : 1;
  });

  for (const id of ids) {
    const a = before.get(id);
    const b = after.get(id);
    const rec = (b ?? a)!;
    const kind = rec.tag === 'INDI' || rec.tag === 'FAM' || rec.tag === 'SOUR' ? rec.tag : 'OTHER';
    if (kind === 'OTHER' && rec.tag === 'SUBM') continue;
    const title = rec.tag === 'INDI' ? `${personName(rec)} [${id}]`
      : rec.tag === 'FAM' ? familyName(id)
      : rec.tag === 'SOUR' ? `${ctx.source(id)} [${id}]`
      : `${rec.tag} ${id}`;
    let block: string[];
    if (!a) {
      counts.added++;
      block = [`### Новая запись: ${title}`, ...b!.children.map((c) => `- ${describe(c, ctx)}`)];
    } else if (!b) {
      counts.removed++;
      block = [`### Удалена запись: ${title}`];
    } else {
      const changes = diffRecord(a, b, ctx);
      if (!changes.length) continue;
      counts.changed++;
      const mark = { added: '➕', removed: '➖', changed: '✏️' } as const;
      block = [`### ${title}`, ...changes.map((c) => `- ${mark[c.kind]} ${c.text}`)];
    }
    sections[kind].push(block.join('\n'));
  }

  const out: string[] = [
    '# Изменения GEDCOM с момента публикации',
    '',
    '<!-- Файл создаётся автоматически скриптом scripts/ged-changelog.ts (npm run changelog, git-хук pre-commit). Не править вручную. -->',
    '',
    `Сравнение: **${options.baseLabel}** → **${options.headLabel}**.`,
    '',
    `Записей: новых ${counts.added}, изменённых ${counts.changed}, удалённых ${counts.removed}.`,
    '',
    'Обозначения: ➕ добавлено, ➖ удалено, ✏️ изменено (~~было~~ **стало**).',
  ];
  if (options.commits?.length) {
    out.push('', '## Коммиты после публикации', '', ...options.commits.map((c) => `- ${c}`));
  }
  const heads = { INDI: 'Персоны', FAM: 'Семьи', SOUR: 'Источники', OTHER: 'Прочее' } as const;
  for (const k of ['INDI', 'FAM', 'SOUR', 'OTHER'] as const) {
    if (sections[k].length) out.push('', `## ${heads[k]}`, '', sections[k].join('\n\n'));
  }
  if (!counts.added && !counts.changed && !counts.removed) out.push('', 'Изменений нет — опубликованная версия совпадает с текущей.');
  return out.join('\n') + '\n';
}
