import {isDeepStrictEqual as same} from 'node:util';
import {check31} from '../fresh/synth/check31.mjs';
import {generate, roofAt} from '../fresh/synth/core.mjs';
import {outlets} from '../fresh/synth/outlets31.mjs';
import {isRefusalError} from '../gf6/engine.mjs';
import {evaluate} from '../gf8/engine.mjs';
import {buildBeltBands} from '../gf8/linked/belt.mjs';
import {inspectDrain} from '../gf8/linked/drain.mjs';

const EPS = 1e-6;
const MIN_PITCHED_RISE_M = 1.0;
const CONTRAST_THRESHOLD = 0.10;
const PITCHED_ROOFS = new Set(['gable', 'hip', 'shed']);
const ROOF_CODES = new Set([109, 110, 111, 112, 116, 117, 118, 119, 127, 128]);
const RED_COLOR_KEYS = ['main', 'plinth', 'accent', 'trim', 'roof'];

const JOB_FAMILIES = {
 roof: ['roof', 'secondary', 'finish'],
 color: ['theme', 'secondary', 'finish'],
 garden: ['window', 'garden'],
};

const ALLOWED_INPUT = {
 roof: new Set(['roof', 'order', 'fold', 'rise', 'gableForm', 'decor', 'secondary', 'finish', 'bands']),
 color: new Set(['theme', 'colors', 'secondary', 'finish', 'bands']),
 garden: new Set(['fixed']),
};

const baseCache = new WeakMap();

const fail = reason => ({ok: false, reason, hash: '', signals: null, facts: null});

function getBaseState(ctx) {
 if (baseCache.has(ctx)) return baseCache.get(ctx);
 const baseH = generate(ctx.lib, structuredClone(ctx.project.input));
 const baseZones =
  ctx.project.input.finish === 'base' ? (baseH.metrics?.finishes?.zones ?? []) : [];
 const state = {
  baseH,
  baseZones,
  baseRoof: baseH.c.roof,
  baseGardenHash: ctx.base.signals?.gardenHash ?? null,
  baseGardenName: ctx.base.signals?.garden ?? null,
 };
 baseCache.set(ctx, state);
 return state;
}

function checkDecorItemsWhitelist(baseDecor, nextDecor) {
 for (const k of new Set([...Object.keys(baseDecor ?? {}), ...Object.keys(nextDecor ?? {})])) {
  if (k === 'items') continue;
  if (!same(baseDecor?.[k], nextDecor?.[k])) return `Изменено запрещённое поле input.decor.${k}`;
 }
 const baseItems = baseDecor?.items ?? [];
 const nextItems = nextDecor?.items ?? [];
 if (!Array.isArray(nextItems)) return 'input.decor.items должен быть массивом';
 if (nextItems.length < baseItems.length || baseItems.some((id, i) => nextItems[i] !== id)) {
  return 'input.decor.items должен сохранять исходный массив как префикс';
 }
 const baseSet = new Set(baseItems);
 const addedSeen = new Set();
 const forbidSet = new Set(baseDecor?.forbid ?? []);
 for (const id of nextItems.slice(baseItems.length)) {
  if (baseSet.has(id) || addedSeen.has(id)) return `Дубликат decor.items: ${String(id)}`;
  if (forbidSet.has(id)) return `Добавлен запрещённый код decor: ${String(id)}`;
  if (!ROOF_CODES.has(id)) return `Добавлен код вне комплекта кровли: ${String(id)}`;
  addedSeen.add(id);
 }
 return null;
}

function checkWhitelist(baseProject, project, job) {
 for (const key of new Set([...Object.keys(baseProject), ...Object.keys(project)])) {
  if (key === 'input' || (job === 'garden' && key === 'yard')) continue;
  if (!same(baseProject[key], project[key])) return `Изменено запрещённое поле ${key}`;
 }
 if (job === 'garden') {
  const by = baseProject.yard ?? {};
  const ny = project.yard ?? {};
  for (const key of new Set([...Object.keys(by), ...Object.keys(ny)])) {
   if (key === 'garden') continue;
   if (!same(by[key], ny[key])) return `Изменено запрещённое поле yard.${key}`;
  }
 }
 const bi = baseProject.input ?? {};
 const ni = project.input ?? {};
 const allowed = ALLOWED_INPUT[job];
 for (const key of new Set([...Object.keys(bi), ...Object.keys(ni)])) {
  if (same(bi[key], ni[key])) continue;
  if (!allowed.has(key)) return `Изменено запрещённое поле input.${key}`;
  if (job === 'roof' && key === 'decor') {
   const err = checkDecorItemsWhitelist(bi.decor, ni.decor);
   if (err) return err;
  }
 }
 return null;
}

function roofGeomChanged(baseH, nextH) {
 const baseBlocks = baseH.blocks.map(b => b.planes);
 const nextBlocks = nextH.blocks.map(b => b.planes);
 return (
  !same(nextH.planes, baseH.planes) ||
  !same(nextH.roofForm?.triangles ?? null, baseH.roofForm?.triangles ?? null) ||
  !same(nextBlocks, baseBlocks)
 );
}

function woodEntryInfo(h) {
 const zones = h.metrics?.finishes?.zones ?? [];
 const entries = h.walls.flatMap((w, wall) =>
  w.openings
   .filter(o => o.kind === 'entry')
   .map(o => ({wall, u: o.u, width: o.width, b: o.b, t: o.t})),
 );
 const woodZones = zones.filter(
  z => z.role === 'accent' && z.material === 'wood' && Number(z.exposed) > 0,
 );
 const isEntryFinish = h.c.finish === 'entry';
 const entryWoodZones = isEntryFinish
  ? woodZones.filter(z =>
     entries.some(
      e =>
       z.wall === e.wall &&
       z.from <= e.u - e.width / 2 + EPS &&
       z.to >= e.u + e.width / 2 - EPS &&
       z.bottom <= e.b + EPS &&
       z.top >= e.t - EPS,
     ),
    )
  : [];
 const covering =
  isEntryFinish &&
  h.c.secondary === 'wood' &&
  entries.length > 0 &&
  entries.every(e =>
   entryWoodZones.some(
    z =>
     z.wall === e.wall &&
     z.from <= e.u - e.width / 2 + EPS &&
     z.to >= e.u + e.width / 2 - EPS &&
     z.bottom <= e.b + EPS &&
     z.top >= e.t - EPS,
   ),
  );
 const entryZone = entryWoodZones[0] ?? null;
 const anyAccent = isEntryFinish
  ? zones.find(
     z =>
      z.role === 'accent' &&
      entries.some(e => z.wall === e.wall && z.from <= e.u && z.to >= e.u),
    )
  : null;
 const delta = entryZone?.main?.delta ?? anyAccent?.main?.delta ?? null;
 return {
  wood: Boolean(covering),
  entryWoodZones,
  delta: delta !== null ? Number(delta) : null,
  hasAccent: Boolean(entryZone || anyAccent),
 };
}

function isTheme7Applied(lib, h) {
 const target = lib.themes?.[7]?.colors;
 const actual = h.colors;
 if (!target || !actual) return false;
 return RED_COLOR_KEYS.every(
  k =>
   typeof target[k] === 'string' &&
   target[k].length > 0 &&
   typeof actual[k] === 'string' &&
   actual[k].length > 0 &&
   actual[k].toLowerCase() === target[k].toLowerCase(),
 );
}

function windowsMaterialized(fixed, h) {
 if (!Array.isArray(fixed) || !Array.isArray(h?.walls) || fixed.length !== h.walls.length) {
  return false;
 }
 for (let w = 0; w < fixed.length; w++) {
  const reqWins = fixed[w].filter(o => o.kind === 'window');
  const matWins = h.walls[w].openings.filter(o => o.kind === 'window');
  if (reqWins.length !== matWins.length) return false;
  for (let i = 0; i < reqWins.length; i++) {
   const a = reqWins[i];
   const b = matWins[i];
   if (
    Math.abs(a.u - b.u) > EPS ||
    Math.abs(a.width - b.width) > EPS ||
    Math.abs(a.b - b.b) > EPS ||
    Math.abs(a.t - b.t) > EPS
   ) {
    return false;
   }
  }
 }
 return true;
}

function isBeltPreserved(baseZones, h, woodZones) {
 if (!baseZones.length) return true;
 const expected = buildBeltBands(baseZones, woodZones);
 if (!expected.length) return true;
 const actualZones = h.metrics?.finishes?.zones ?? [];
 return expected.every(exp =>
  actualZones.some(
   z =>
    z.wall === exp.wall &&
    z.material === exp.material &&
    z.role === exp.role &&
    Math.abs(z.from - exp.from) <= EPS &&
    Math.abs(z.to - exp.to) <= EPS &&
    Math.abs(z.bottom - exp.bottom) <= EPS &&
    Math.abs(z.top - exp.top) <= EPS,
  ),
 );
}

function computeFacts(ctx, baseState, h, signals, drain) {
 const {baseH, baseZones, baseGardenHash, baseGardenName} = baseState;
 const geomChanged = roofGeomChanged(baseH, h);
 const roofChanged = PITCHED_ROOFS.has(h.c.roof) && h.c.roof !== baseH.c.roof && geomChanged;
 const woodInfo = woodEntryInfo(h);
 const red = isTheme7Applied(ctx.lib, h);
 const gardenName = signals?.garden ?? baseGardenName;
 const gardenHash = signals?.gardenHash ?? baseGardenHash;
 const japanese =
  gardenName === 'Японский' &&
  (baseGardenName === 'Японский' || gardenHash !== baseGardenHash);
 const hasBelt = baseZones.length > 0;
 const belt = isBeltPreserved(baseZones, h, woodInfo.entryWoodZones);
 const contrast = woodInfo.hasAccent
  ? woodInfo.delta !== null && woodInfo.delta >= CONTRAST_THRESHOLD - EPS
  : true;
 return {
  roofChanged,
  wood: woodInfo.wood,
  red,
  japanese,
  covered: drain.covered,
  belt,
  hasBelt,
  hasAccent: woodInfo.hasAccent,
  contrast,
  delta: woodInfo.delta,
  missingWalls: drain.missingWalls,
  roof: h.c.roof,
 };
}

export function withBelt(ctx, project) {
 if (!project?.input || !ctx?.project?.input) return null;
 if (Array.isArray(project.input.bands) && project.input.bands.length > 0) return null;
 const baseState = getBaseState(ctx);
 if (ctx.project.input.finish !== 'base' || !baseState.baseZones.length) return null;
 if (project.input.finish !== 'entry' || project.input.secondary !== 'wood') return null;
 if (project.input.roof !== ctx.project.input.roof) return null;
 const h = generate(ctx.lib, structuredClone(project.input));
 const woodInfo = woodEntryInfo(h);
 if (!woodInfo.entryWoodZones.length) return null;
 const bands = buildBeltBands(baseState.baseZones, woodInfo.entryWoodZones);
 if (!bands.length) return null;
 const next = structuredClone(project);
 next.input.bands = bands;
 return next;
}

export function measure(ctx, project, job) {
 if (!Object.hasOwn(JOB_FAMILIES, job)) {
  throw new TypeError(`Неизвестный job: ${String(job)}`);
 }
 if (!project || typeof project !== 'object' || !project.input) {
  throw new TypeError('Проект должен быть объектом с полем input');
 }
 const baseState = getBaseState(ctx);
 if (same(project, ctx.project)) {
  const drain = inspectDrain(baseState.baseH, {outletsFn: outlets, roofAtFn: roofAt});
  const facts = computeFacts(ctx, baseState, baseState.baseH, ctx.base.signals, drain);
  return {ok: true, reason: '', hash: ctx.base.hash, signals: ctx.base.signals, facts};
 }

 const wlErr = checkWhitelist(ctx.project, project, job);
 if (wlErr) return fail(wlErr);

 if (
  job === 'roof' &&
  project.input.roof !== baseState.baseRoof &&
  PITCHED_ROOFS.has(project.input.roof) &&
  Number(project.input.rise) < MIN_PITCHED_RISE_M - EPS
 ) {
  return fail('low-rise');
 }

 const evalRes = evaluate(ctx, project, JOB_FAMILIES[job]);
 if (!evalRes.ok) return fail(evalRes.reason);

 const h = generate(ctx.lib, structuredClone(project.input));
 const fixedChanged = job === 'garden' && !same(project.input.fixed, ctx.project.input.fixed);
 try {
  if (fixedChanged) check31(h);
  else check31(h, baseState.baseH);
 } catch (err) {
  if (!isRefusalError(err)) throw err;
  return fail(err.message);
 }
 if (fixedChanged && !windowsMaterialized(project.input.fixed, h)) {
  return fail('windows-not-materialized');
 }
 const drain = inspectDrain(h, {outletsFn: outlets, roofAtFn: roofAt});
 const roofChangedAny = h.c.roof !== baseState.baseH.c.roof || roofGeomChanged(baseState.baseH, h);
 if (roofChangedAny) {
  if (h.c.roof !== 'flat' && Number(h.c.rise) < MIN_PITCHED_RISE_M - EPS) {
   return fail('low-rise');
  }
  if (!drain.covered) {
   return fail('drain-uncovered');
  }
 }
 const facts = computeFacts(ctx, baseState, h, evalRes.signals, drain);
 return {ok: true, reason: '', hash: evalRes.hash, signals: evalRes.signals, facts};
}
