// Журнал изменений GEDCOM относительно опубликованной версии.
// База: тег `ged-published`, если он есть (точка, до которой изменения уже перенесены),
// иначе origin/main (то, что сейчас на сайте). Другая база: `npm run changelog -- <ref>`.
// Флаг --staged сравнивает версию из индекса (для pre-commit).
import { execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { buildChangelog } from '../src/gedcom/changelog';

const root = resolve(fileURLToPath(new URL('..', import.meta.url)));
const GED = 'public/fedorovka_family.ged';
const OUT = join(root, 'docs/gedcom-changes.md');

const git = (...args: string[]) => execFileSync('git', args, { cwd: root, encoding: 'utf8', maxBuffer: 64 << 20 });
const exists = (ref: string) => {
  try { git('rev-parse', '--verify', '--quiet', `${ref}^{commit}`); return true; } catch { return false; }
};

const args = process.argv.slice(2);
const staged = args.includes('--staged');
const explicit = args.find((a) => !a.startsWith('--'));
const base = explicit ?? (exists('ged-published') ? 'ged-published' : 'origin/main');
if (!exists(base)) {
  console.error(`Нет базы для сравнения: ${base}`);
  process.exit(1);
}

const beforeText = git('show', `${base}:${GED}`);
const afterText = staged ? git('show', `:${GED}`) : readFileSync(join(root, GED), 'utf8');
const baseInfo = git('log', '-1', '--format=%h от %cd', '--date=format:%d.%m.%Y %H:%M', base).trim();
const commits = git('log', '--reverse', '--format=%h %s', `${base}..HEAD`, '--', GED).trim().split('\n').filter(Boolean);

const md = buildChangelog(beforeText, afterText, {
  baseLabel: `${base === 'origin/main' ? 'опубликовано на сайте' : base} (${baseInfo})`,
  headLabel: staged ? 'текущий коммит' : 'рабочая копия',
  commits,
});

let old = '';
try { old = readFileSync(OUT, 'utf8'); } catch { /* нет файла */ }
if (old !== md) writeFileSync(OUT, md);
console.log(`docs/gedcom-changes.md: база ${base} (${baseInfo})`);
