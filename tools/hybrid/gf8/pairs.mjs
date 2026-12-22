import {mkdirSync, readFileSync, renameSync, writeFileSync} from 'node:fs';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {isDeepStrictEqual as same} from 'node:util';
import {isRefusalError} from '../gf6/engine.mjs';

const DEFAULT_HOUSES_DIR = 'outputs/gf7/series471/source/houses';
const DEFAULT_ROWS_DIR = 'outputs/gf8/rows';
const DEFAULT_OUT_DIR = 'outputs/gf8/pairs';

export const FAMILY_PAIRS = [
 ['theme', 'material'],
 ['window', 'garden'],
 ['secondary', 'finish'],
 ['roof', 'decor'],
];

function writeJsonAtomic(filePath, payload) {
 mkdirSync(dirname(filePath), {recursive: true});
 const tmp = `${filePath}.${process.pid}.tmp`;
 writeFileSync(tmp, `${JSON.stringify(payload, null, 2)}\n`, 'utf8');
 renameSync(tmp, filePath);
}

function firstWorking(actions, rowById, family) {
 for (const action of actions) {
  if (action.family !== family) continue;
  const row = rowById.get(action.id);
  if (row && row.ok === true && row.changed === true) return {action, row};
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

function evalDirection(applied, ctx, families, evaluate) {
 if (!applied.ok) {
  return {ok: false, reason: applied.reason, changed: false, hash: '', ms: 0, signals: null};
 }
 const res = evaluate(ctx, applied.project, families);
 return {
  ok: res.ok,
  reason: res.reason ?? '',
  changed: Boolean(res.changed),
  hash: res.hash ?? '',
  ms: res.ms ?? 0,
  signals: res.signals ?? null,
 };
}

function addedDecorCodes(baseApplied, singleApplied) {
 const baseSet = new Set(Array.isArray(baseApplied) ? baseApplied : []);
 if (!Array.isArray(singleApplied)) return [];
 return singleApplied.filter(id => !baseSet.has(id));
}

function checkCompatibility(ctx, pickA, pickB, ab, ba) {
 if (!ab.ok || !ba.ok) {
  return {compatible: false, reason: ab.reason || ba.reason || 'отказ проверки'};
 }
 if (!ab.hash || ab.hash === ctx.base.hash) {
  return {compatible: false, reason: 'совпадает с исходником'};
 }
 if (ab.hash === pickA.row.hash || ab.hash === pickB.row.hash) {
  return {compatible: false, reason: 'совпадает с одиночной правкой'};
 }
 const decorPick = pickA.action.family === 'decor'
  ? pickA
  : pickB.action.family === 'decor'
   ? pickB
   : null;
 if (decorPick) {
  const added = addedDecorCodes(ctx.base.signals?.applied, decorPick.row.signals?.applied);
  const jointSet = new Set(Array.isArray(ab.signals?.applied) ? ab.signals.applied : []);
  const lost = added.filter(id => !jointSet.has(id));
  if (lost.length) {
   return {compatible: false, reason: `потерян decor код: ${lost.join(', ')}`};
  }
 }
 return {compatible: true, reason: ''};
}

function evaluatePair(pair, ctx, actions, rowById, deps) {
 const [famA, famB] = pair;
 const pickA = firstWorking(actions, rowById, famA);
 const pickB = firstWorking(actions, rowById, famB);
 if (!pickA || !pickB) {
  return {
   families: pair,
   actionA: pickA?.action.id ?? null,
   actionB: pickB?.action.id ?? null,
   status: 'unavailable',
   ok: false,
   reason: `нет сработавшей правки для ${!pickA ? famA : famB}`,
   hash: '',
   differentOrder: false,
   compatible: false,
   signals: null,
   ab: null,
   ba: null,
  };
 }

 const appliedAB = applySequence(ctx.project, pickA.action, pickB.action, deps.applyAction);
 const appliedBA = applySequence(ctx.project, pickB.action, pickA.action, deps.applyAction);
 const ab = evalDirection(appliedAB, ctx, pair, deps.evaluate);
 const sameInput = appliedAB.ok && appliedBA.ok && same(appliedAB.project, appliedBA.project);
 const ba = sameInput ? {...ab} : evalDirection(appliedBA, ctx, pair, deps.evaluate);

 const differentOrder = ab.ok !== ba.ok || ab.hash !== ba.hash;
 const compat = checkCompatibility(ctx, pickA, pickB, ab, ba);
 return {
  families: pair,
  actionA: pickA.action.id,
  actionB: pickB.action.id,
  status: ab.ok && ba.ok ? 'ok' : 'refused',
  ok: ab.ok && ba.ok,
  reason: compat.reason,
  hash: ab.hash,
  differentOrder,
  compatible: compat.compatible,
  signals: ab.signals,
  ab,
  ba,
 };
}

export function runPairsForHouse(houseId, deps, outPath) {
 const {actions, rowsData, createContext, applyAction, evaluate, lib, house} = deps;
 const ctx = createContext(lib, house);
 const rowById = new Map((rowsData.rows ?? []).map(r => [r.id, r]));
 const pairs = FAMILY_PAIRS.map(pair =>
  evaluatePair(pair, ctx, actions, rowById, {applyAction, evaluate}),
 );
 const payload = {id: houseId, baseHash: ctx.base.hash, pairs};
 writeJsonAtomic(outPath, payload);
 return payload;
}

function defaultHouseIds() {
 return Array.from({length: 48}, (_, i) => `h${String(i + 1).padStart(2, '0')}`);
}

async function runCli() {
 const args = process.argv.slice(2).filter(a => !a.startsWith('--'));
 const houseIds = args.length ? args : defaultHouseIds();
 const {load} = await import('../fresh/world33/cases.mjs');
 const {DEFAULT_SITE, loadHouse} = await import('../gf5/measure.mjs');
 const {ACTIONS, applyAction} = await import('./actions.mjs');
 const {createContext, evaluate} = await import('./engine.mjs');

 const {lib} = load(DEFAULT_SITE);
 const housesDir = resolve(process.cwd(), DEFAULT_HOUSES_DIR);
 const rowsDir = resolve(process.cwd(), DEFAULT_ROWS_DIR);
 const outDir = resolve(process.cwd(), DEFAULT_OUT_DIR);

 let compatTotal = 0;
 let availTotal = 0;
 for (const id of houseIds) {
  const rowsData = JSON.parse(readFileSync(join(rowsDir, `${id}.json`), 'utf8'));
  const house = loadHouse({id, dir: join(housesDir, id)});
  const outPath = join(outDir, `${id}.json`);
  const res = runPairsForHouse(
   id,
   {lib, house, rowsData, actions: ACTIONS, createContext, applyAction, evaluate},
   outPath,
  );
  const avail = res.pairs.filter(p => p.status !== 'unavailable').length;
  const compat = res.pairs.filter(p => p.compatible).length;
  availTotal += avail;
  compatTotal += compat;
  process.stdout.write(`${id}: compatible=${compat}/${avail} (of ${res.pairs.length})\n`);
 }
 process.stdout.write(`TOTAL: compatible=${compatTotal}/${availTotal}\n`);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
 runCli().catch(err => {
  process.stderr.write(`${err?.stack ?? err}\n`);
  process.exit(1);
 });
}
