import {mkdirSync, readFileSync, renameSync, writeFileSync} from 'node:fs';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {isDeepStrictEqual as same} from 'node:util';
import {isRefusalError} from '../gf6/engine.mjs';

const DEFAULT_HOUSES_DIR = 'outputs/gf7/series471/source/houses';
const DEFAULT_ROWS_DIR = 'outputs/gf8/rows';
const DEFAULT_OUT_DIR = 'outputs/gf8/accent';
export const ACCENT_FINISH_ORDER = ['finish_entry', 'finish_base'];
const PAIR_FAMILIES = ['secondary', 'finish'];

function writeJsonAtomic(filePath, payload) {
 mkdirSync(dirname(filePath), {recursive: true});
 const tmp = `${filePath}.${process.pid}.tmp`;
 writeFileSync(tmp, `${JSON.stringify(payload, null, 2)}\n`, 'utf8');
 renameSync(tmp, filePath);
}

function firstWorkingSecondary(actions, rowById) {
 for (const action of actions) {
  if (action.family !== 'secondary') continue;
  const row = rowById.get(action.id);
  if (row && row.ok === true && row.changed === true) return {action, row};
 }
 return null;
}

function firstWorkingAccentFinish(actions, rowById) {
 const actionById = new Map(actions.map(a => [a.id, a]));
 for (const id of ACCENT_FINISH_ORDER) {
  const action = actionById.get(id);
  const row = rowById.get(id);
  if (action && row && row.ok === true && row.changed === true) return {action, row};
 }
 return null;
}

function applySequence(baseProject, first, second, applyAction) {
 try {
  const afterFirst = applyAction(structuredClone(baseProject), first);
  const afterSecond = applyAction(afterFirst, second);
  return {ok: true, project: afterSecond};
 } catch (err) {
  if (!isRefusalError(err)) throw err;
  return {ok: false, reason: err.message};
 }
}

function evalDirection(applied, ctx, evaluate) {
 if (!applied.ok) {
  return {ok: false, reason: applied.reason, changed: false, hash: '', ms: 0, signals: null};
 }
 const res = evaluate(ctx, applied.project, PAIR_FAMILIES);
 return {
  ok: Boolean(res.ok),
  reason: res.reason ?? '',
  changed: Boolean(res.changed),
  hash: res.hash ?? '',
  ms: res.ms ?? 0,
  signals: res.signals ?? null,
 };
}

function checkCompat(baseHash, pickA, pickB, dir) {
 if (!dir.ok) return {ok: false, reason: dir.reason || 'отказ проверки'};
 if (!dir.hash || dir.hash === baseHash) return {ok: false, reason: 'совпадает с исходником'};
 if (dir.hash === pickA.row.hash || dir.hash === pickB.row.hash) {
  return {ok: false, reason: 'совпадает с одиночной правкой'};
 }
 return {ok: true, reason: ''};
}

export function checkAccentHouse(houseId, deps) {
 const {lib, house, rowsDir, outDir, actions, applyAction, createContext, evaluate} = deps;
 const doc = JSON.parse(readFileSync(join(rowsDir, `${houseId}.json`), 'utf8'));
 const rowById = new Map(doc.rows.map(r => [r.id, r]));
 const ctx = createContext(lib, house);
 if (ctx.base.hash !== doc.base.hash) {
  throw new Error(`${houseId}: base hash mismatch (${ctx.base.hash} != ${doc.base.hash})`);
 }

 const pickA = firstWorkingSecondary(actions, rowById);
 const pickB = firstWorkingAccentFinish(actions, rowById);
 let payload;
 if (!pickA || !pickB) {
  payload = {
   id: houseId,
   status: 'unavailable',
   actionA: pickA?.action.id ?? null,
   actionB: pickB?.action.id ?? null,
   compatible: false,
   reason: `нет сработавшей правки для ${!pickA ? 'secondary' : 'finish_entry/finish_base'}`,
   differentOrder: false,
   ab: null,
   ba: null,
  };
 } else {
  const appliedAB = applySequence(ctx.project, pickA.action, pickB.action, applyAction);
  const appliedBA = applySequence(ctx.project, pickB.action, pickA.action, applyAction);
  const ab = evalDirection(appliedAB, ctx, evaluate);
  const sameInput = appliedAB.ok && appliedBA.ok && same(appliedAB.project, appliedBA.project);
  const ba = sameInput ? {...ab} : evalDirection(appliedBA, ctx, evaluate);
  const differentOrder = ab.ok !== ba.ok || ab.hash !== ba.hash;
  const cAB = checkCompat(ctx.base.hash, pickA, pickB, ab);
  const cBA = checkCompat(ctx.base.hash, pickA, pickB, ba);
  const compatible = cAB.ok && cBA.ok;
  const reason = compatible ? '' : cAB.reason || cBA.reason;
  payload = {
   id: houseId,
   status: ab.ok && ba.ok ? 'ok' : 'refused',
   actionA: pickA.action.id,
   actionB: pickB.action.id,
   compatible,
   reason,
   differentOrder,
   ab,
   ba,
  };
 }

 writeJsonAtomic(join(outDir, `${houseId}.json`), payload);
 return payload;
}

function defaultHouseIds() {
 return Array.from({length: 48}, (_, i) => `h${String(i + 1).padStart(2, '0')}`);
}

async function runCli() {
 const args = process.argv.slice(2).filter(a => !a.startsWith('--'));
 const ids = args.length ? args : defaultHouseIds();
 const {load} = await import('../fresh/world33/cases.mjs');
 const {DEFAULT_SITE, loadHouse} = await import('../gf5/measure.mjs');
 const {ACTIONS, applyAction} = await import('./actions.mjs');
 const {createContext, evaluate} = await import('./engine.mjs');

 const {lib} = load(DEFAULT_SITE);
 const housesDir = resolve(process.cwd(), DEFAULT_HOUSES_DIR);
 const rowsDir = resolve(process.cwd(), DEFAULT_ROWS_DIR);
 const outDir = resolve(process.cwd(), DEFAULT_OUT_DIR);
 for (const id of ids) {
  const house = loadHouse({id, dir: join(housesDir, id)});
  const res = checkAccentHouse(id, {
   lib,
   house,
   rowsDir,
   outDir,
   actions: ACTIONS,
   applyAction,
   createContext,
   evaluate,
  });
  process.stdout.write(`${id}: ${res.status} (${res.actionA ?? '-'} + ${res.actionB ?? '-'}) compat=${res.compatible}\n`);
 }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
 runCli().catch(err => {
  process.stderr.write(`${err?.stack ?? err}\n`);
  process.exit(1);
 });
}
