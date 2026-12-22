import {choose, start, trial} from './run.mjs';
import {isDeepStrictEqual as same} from 'node:util';

const EPS = 1e-6;

function fail(msg) {
 throw new Error(msg);
}

function toJson(value) {
 return value === undefined ? undefined : JSON.parse(JSON.stringify(value));
}

function assertEq(actual, expected, msg) {
 if (!same(toJson(actual), toJson(expected))) fail(msg);
}

function independentBest(rows, filterFn, scoreFn) {
 const candidates = [];
 for (let i = 0; i < rows.length; i++) {
  const r = rows[i];
  if (r && r.ok === true && filterFn(r.option)) {
   candidates.push({idx: i, s: scoreFn(r), a: r.a, edits: r.edits});
  }
 }
 if (!candidates.length) fail('Нет допустимых строк для независимого выбора');
 candidates.sort((x, y) => {
  if (Math.abs(x.s - y.s) > EPS) return y.s - x.s;
  if (Math.abs(x.a - y.a) > EPS) return y.a - x.a;
  if (x.edits !== y.edits) return x.edits - y.edits;
  return x.idx - y.idx;
 });
 return candidates[0].idx;
}

function verifyIndependentSelection(id, doc) {
 const rows = doc.rows;
 const bestIdx = independentBest(rows, () => true, r => r.s);
 if (doc.picks?.best !== bestIdx) {
  fail(`${id}: независимая проверка picks.best не совпала (${doc.picks?.best} != ${bestIdx})`);
 }
 const wOpt = rows[independentBest(rows, o => !o.theme && !o.code, r => r.width)].option;
 const fOpt = rows[independentBest(rows, o => !o.cm && !o.code, r => r.finish)].option;
 const sOpt = rows[independentBest(rows, o => !o.cm && !o.theme, r => r.shutters)].option;
 const soloTarget = {
  cm: wOpt.cm,
  group: wOpt.group,
  theme: fOpt.theme,
  code: sOpt.code,
  scale: sOpt.scale,
  fold: sOpt.fold,
 };
 const soloIdx = rows.findIndex(r => same(toJson(r.option), toJson(soloTarget)));
 if (soloIdx < 0 || doc.attempts?.solo !== soloIdx) {
  fail(`${id}: независимая проверка attempts.solo не совпала (${doc.attempts?.solo} != ${soloIdx})`);
 }
}

export function auditHouse(item, doc, deps) {
 const id = item.id;
 if (!doc || doc.id !== id) fail(`${id}: несовпадение id документа`);
 if (doc.key !== item.key) fail(`${id}: несовпадение key дома`);

 const expectedMenu = deps.menu(item.project);
 if (!Array.isArray(doc.rows) || doc.rows.length !== expectedMenu.length) {
  fail(`${id}: несовпадение длины меню`);
 }
 for (let i = 0; i < expectedMenu.length; i++) {
  const row = doc.rows[i];
  assertEq(row?.option, expectedMenu[i], `${id}[${i}]: несовпадение пункта меню`);
  if (!row.ok) {
   if (typeof row.reason !== 'string' || !row.reason.trim()) {
    fail(`${id}[${i}]: пропущена причина отказа`);
   }
  }
 }

 const expected = deps.choose(doc.rows);
 assertEq(doc.attempts, expected.attempts, `${id}: несовпадение attempts (solo/first)`);
 assertEq(doc.picks, expected.picks, `${id}: несовпадение picks`);
 verifyIndependentSelection(id, doc);

 const state = deps.start(item);
 const baseRow = doc.rows[doc.picks.base];
 if (baseRow.hash !== state.ctx.base.hash) fail(`${id}: несовпадение hash базы`);
 if (baseRow.a !== state.base.a) fail(`${id}: несовпадение a базы`);

 const unique = [...new Set([doc.picks.base, doc.picks.first, doc.picks.solo, doc.picks.best])];
 for (const idx of unique) {
  const row = doc.rows[idx];
  if (!row || row.ok !== true) fail(`${id}[${idx}]: выбранный вариант не ok`);
  const replayed = deps.trial(state, row.option);
  assertEq(replayed.row, row, `${id}[${idx}]: несовпадение результата повторного прогона`);
  assertEq(replayed.project?.yard, item.project?.yard, `${id}[${idx}]: изменился yard`);
  if (idx === doc.picks.best) {
   assertEq(replayed.project, doc.project, `${id}[${idx}]: несовпадение project победителя`);
  }
 }

 return {id, selected: 4, replayed: unique.length, ok: true};
}

async function runCli() {
 const {existsSync, readFileSync} = await import('node:fs');
 const {resolve} = await import('node:path');
 const {panel} = await import('../gf821/run.mjs');
 const {menu} = await import('./menu.mjs');

 const [partArg = '0', totalArg = '1'] = process.argv.slice(2);
 const part = Number(partArg);
 const total = Number(totalArg);
 if (!Number.isInteger(part) || !Number.isInteger(total) || total < 1 || part < 0 || part >= total) {
  throw new TypeError('Usage: node tools/hybrid/gf822/audit.mjs [part=0] [total=1]');
 }

 const rowsDir = process.env.GF822_ROWS || 'outputs/gf822/rows';
 const deps = {menu, choose, start, trial};
 const items = panel();
 for (let i = 0; i < items.length; i++) {
  if (i % total !== part) continue;
  const item = items[i];
  const file = resolve(rowsDir, `${item.id}.json`);
  if (!existsSync(file)) fail(`${item.id}: пропущен файл ${file}`);
  const doc = JSON.parse(readFileSync(file, 'utf8'));
  const out = auditHouse(item, doc, deps);
  process.stdout.write(`${JSON.stringify(out)}\n`);
 }
}

if (process.argv[1] && process.argv[1].endsWith('/audit.mjs')) {
 const {resolve} = await import('node:path');
 const {fileURLToPath} = await import('node:url');
 if (resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runCli().catch(err => {
   process.stderr.write(`${err?.stack ?? err}\n`);
   process.exit(1);
  });
 }
}
