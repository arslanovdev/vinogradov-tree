import { describe, expect, it } from 'vitest';
import { buildChangelog } from '../src/gedcom/changelog';

const base = `0 HEAD
0 @I1@ INDI
1 NAME Семён /Белов/
1 BIRT
2 DATE 1906
2 PLAC д. Базилево
1 NOTE Короткая
2 CONC  заметка.
0 @S1@ SOUR
1 ABBR Книга
0 TRLR`;

describe('buildChangelog', () => {
  it('нет изменений', () => {
    expect(buildChangelog(base, base, { baseLabel: 'a', headLabel: 'b' })).toContain('Изменений нет');
  });

  it('показывает изменённый факт, новую запись и склеивает CONC', () => {
    const next = base
      .replace('2 DATE 1906\n2 PLAC д. Базилево', '2 DATE 16 SEP 1906\n2 PLAC д. Петровка\n2 SOUR @S1@\n3 PAGE №16')
      .replace('0 TRLR', '0 @I2@ INDI\n1 NAME Назар /Белов/\n1 FAMS @F1@\n0 @F1@ FAM\n1 HUSB @I2@\n1 CHIL @I1@\n0 TRLR');
    const md = buildChangelog(base, next, { baseLabel: 'a', headLabel: 'b' });
    expect(md).toContain('~~1906; д. Базилево~~ **16 SEP 1906; д. Петровка; источник — Книга: №16**');
    expect(md).toContain('### Новая запись: Назар Белов [@I2@]');
    expect(md).toContain('- Ребёнок: Семён Белов (1906) [@I1@]');
    expect(md).not.toContain('Короткая заметка');
  });
});
