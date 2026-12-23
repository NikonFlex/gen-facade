import {isDeepStrictEqual as same} from 'node:util';

const EPS = 1e-6;
const STATUSES = new Set(['prior', 'gain', 'blocked']);

function fail(msg) {
 throw new Error(msg);
}

function toJson(value) {
 return value === undefined ? undefined : JSON.parse(JSON.stringify(value));
}

function assertEq(actual, expected, msg) {
 if (!same(toJson(actual), toJson(expected))) fail(msg);
}

function pickWinner(rows) {
 const usable = [];
 for (let i = 0; i < rows.length; i++) {
  const r = rows[i];
  if (r && r.ok === true) usable.push({idx: i, row: r});
 }
 if (!usable.length) return null;
 usable.sort((a, b) => {
  if (Math.abs(a.row.s - b.row.s) > EPS) return b.row.s - a.row.s;
  if (Math.abs(a.row.a - b.row.a) > EPS) return b.row.a - a.row.a;
  if ((a.row.extra ?? 0) !== (b.row.extra ?? 0)) return (a.row.extra ?? 0) - (b.row.extra ?? 0);
  return a.idx - b.idx;
 });
 return usable[0].row;
}

function verifyAllowedProjectChanges(id, prevProject, nextProject, changes) {
 const prevOuter = {...prevProject};
 const nextOuter = {...nextProject};
 delete prevOuter.input;
 delete nextOuter.input;
 assertEq(nextOuter, prevOuter, `${id}: изменено недопустимое поле вне input`);

 const prevInput = {...prevProject.input};
 const nextInput = {...nextProject.input};
 const prevFixed = prevInput.fixed;
 const nextFixed = nextInput.fixed;
 delete prevInput.fixed;
 delete nextInput.fixed;
 delete prevInput.gf824;
 delete nextInput.gf824;
 assertEq(nextInput, prevInput, `${id}: изменено недопустимое поле в input`);

 if (!Array.isArray(prevFixed) || !Array.isArray(nextFixed) || prevFixed.length !== nextFixed.length) {
  fail(`${id}: изменилось число стен в input.fixed`);
 }
 const changedSet = new Set(changes.map(([w, i]) => `${w}:${i}`));
 for (let w = 0; w < prevFixed.length; w++) {
  if (prevFixed[w].length !== nextFixed[w].length) {
   fail(`${id}: изменилось число проёмов на стене ${w + 1}`);
  }
  for (let i = 0; i < prevFixed[w].length; i++) {
   const oldO = prevFixed[w][i];
   const newO = nextFixed[w][i];
   if (changedSet.has(`${w}:${i}`)) {
    if (oldO.kind !== 'window' || newO.kind !== 'window') {
     fail(`${id}: изменение width разрешено только для окон`);
    }
    if (Math.abs(newO.width - oldO.width - 0.1) > EPS) {
     fail(`${id}: ширина окна [${w},${i}] изменена не на +0.1 м`);
    }
    assertEq({...newO, width: oldO.width}, oldO, `${id}: изменено поле проёма [${w},${i}] кроме width`);
   } else {
    assertEq(newO, oldO, `${id}: изменён неразрешённый проём [${w},${i}]`);
   }
  }
 }
}

export function auditHouse(item, doc, prev, deps) {
 const id = item.id;
 if (!doc || doc.id !== id) fail(`${id}: несовпадение id документа`);
 if (!STATUSES.has(doc.status)) fail(`${id}: неизвестный status ${String(doc.status)}`);
 assertEq(doc.old, prev.best, `${id}: old не совпадает с prev.best`);
 if (!Array.isArray(doc.rows)) fail(`${id}: отсутствует массив rows`);

 if (prev.best.width >= 100 - EPS) {
  if (doc.status !== 'prior') fail(`${id}: при prev.best.width=100 ожидается status=prior`);
  if (doc.rows.length !== 0) fail(`${id}: для status=prior ожидается пустой rows`);
  assertEq(doc.best, doc.old, `${id}: для prior best должен совпадать с old`);
  assertEq(doc.project, prev.project, `${id}: для prior project должен совпадать с prev.project`);
  return {id, status: doc.status, replayed: false, ok: true};
 }

 const winner = pickWinner(doc.rows);
 if (!winner) {
  if (doc.status !== 'blocked') fail(`${id}: без допустимых проб ожидается status=blocked`);
  assertEq(doc.best, doc.old, `${id}: для blocked best должен совпадать с old`);
  assertEq(doc.project, prev.project, `${id}: для blocked project должен совпадать с prev.project`);
 } else {
  if (doc.status !== 'gain') fail(`${id}: при наличии победителя ожидается status=gain`);
  const src = prev.rows?.[winner.source];
  if (!src) fail(`${id}: неверный source=${String(winner.source)}`);
  assertEq(winner.changes, src.changes, `${id}: несовпадение changes с prev.rows[source]`);
  assertEq(winner.extra, src.extra, `${id}: несовпадение extra с prev.rows[source]`);
  if (Number.isFinite(winner.loss) && winner.loss > EPS) {
   fail(`${id}: loss превышает 1e-6 (${winner.loss})`);
  }
  if (Number.isFinite(winner.priorLoss) && winner.priorLoss > EPS) {
   fail(`${id}: priorLoss превышает 1e-6 (${winner.priorLoss})`);
  }
  if (!(winner.s > prev.best.s + EPS)) fail(`${id}: s не вырос относительно prev.best`);
  if (winner.a < prev.best.a - EPS) fail(`${id}: a ухудшился относительно prev.best`);
  if (winner.finish < prev.best.finish - EPS) fail(`${id}: finish ухудшился относительно prev.best`);
  if (winner.shutters < prev.best.shutters - EPS) fail(`${id}: shutters ухудшился относительно prev.best`);
  verifyAllowedProjectChanges(id, prev.project, doc.project, winner.changes);
 }

 let replayed = false;
 if (doc.rows.length > 0) {
  const again = deps.run(item);
  assertEq(again, doc, `${id}: повтор run(item) не совпал с документом`);
  replayed = true;
 }
 return {id, status: doc.status, replayed, ok: true};
}

async function runCli() {
 const {existsSync, readFileSync} = await import('node:fs');
 const {resolve} = await import('node:path');
 const {run} = await import('./run.mjs');
 const {panel} = await import('../gf821/run.mjs');

 const [partArg = '0', totalArg = '1'] = process.argv.slice(2);
 const part = Number(partArg);
 const total = Number(totalArg);
 if (!Number.isInteger(part) || !Number.isInteger(total) || total < 1 || part < 0 || part >= total) {
  throw new TypeError('Usage: node tools/hybrid/gf824/audit.mjs [part=0] [total=1]');
 }

 const rowsDir = process.env.GF824_ROWS || 'outputs/gf824/rows';
 const prevDir = process.env.GF823_ROWS || 'outputs/gf823/rows';
 const items = panel();
 for (let i = 0; i < items.length; i++) {
  if (i % total !== part) continue;
  const item = items[i];
  const file = resolve(rowsDir, `${item.id}.json`);
  const prevFile = resolve(prevDir, `${item.id}.json`);
  if (!existsSync(file)) fail(`${item.id}: пропущен файл ${file}`);
  if (!existsSync(prevFile)) fail(`${item.id}: пропущен файл ${prevFile}`);
  const doc = JSON.parse(readFileSync(file, 'utf8'));
  const prev = JSON.parse(readFileSync(prevFile, 'utf8'));
  const out = auditHouse(item, doc, prev, {run});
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
