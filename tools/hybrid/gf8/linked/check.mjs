import {isDeepStrictEqual as same} from 'node:util';
import {inspect as corpusInspect} from '../../fresh/corpus33/candidate.mjs';
import {check31} from '../../fresh/synth/check31.mjs';
import {isRefusalError} from '../../gf6/engine.mjs';
import {evaluate} from '../engine.mjs';

const ROOF_TARGETS = new Set(['gable', 'hip', 'flat', 'shed']);
const VALID_TARGETS = new Set([...ROOF_TARGETS, 'wood']);
const ALLOWED_ROOF_INPUT = new Set(['roof', 'gableForm', 'rise', 'fold', 'order', 'decor']);
const ALLOWED_WOOD_INPUT = new Set(['secondary', 'finish']);
const ROOF_CODES = new Set([109, 110, 111, 112, 116, 117, 118, 119, 127, 128]);
const EPS = 1e-6;

const failResult = reason => ({
 ok: false,
 reason,
 met: false,
 clean: false,
 hash: '',
 signals: null,
 facts: null,
});

function checkDecorItemsWhitelist(baseDecor, nextDecor) {
 const baseKeys = new Set(Object.keys(baseDecor ?? {}));
 const nextKeys = new Set(Object.keys(nextDecor ?? {}));
 for (const k of new Set([...baseKeys, ...nextKeys])) {
  if (k === 'items') continue;
  if (!same(baseDecor?.[k], nextDecor?.[k])) return `Изменено запрещённое поле input.decor.${k}`;
 }
 const baseItems = baseDecor?.items ?? [];
 const nextItems = nextDecor?.items ?? [];
 if (!Array.isArray(nextItems)) return 'input.decor.items должен быть массивом';
 if (
  nextItems.length < baseItems.length ||
  baseItems.some((id, idx) => nextItems[idx] !== id)
 ) {
  return 'input.decor.items должен сохранять исходный массив как префикс';
 }
 const baseSet = new Set(baseItems);
 const addedSeen = new Set();
 const forbidSet = new Set(baseDecor?.forbid ?? []);
 for (const id of nextItems.slice(baseItems.length)) {
  if (baseSet.has(id) || addedSeen.has(id)) {
   return `Дублирующееся добавление decor.items: ${String(id)}`;
  }
  if (forbidSet.has(id)) return `Добавлен запрещённый код decor: ${String(id)}`;
  if (!ROOF_CODES.has(id)) return `Добавлен код вне комплекта кровли: ${String(id)}`;
  addedSeen.add(id);
 }
 return null;
}

function checkWhitelist(baseProject, project, isRoof) {
 const topKeys = new Set([...Object.keys(baseProject), ...Object.keys(project)]);
 for (const key of topKeys) {
  if (key === 'input') continue;
  if (!same(baseProject[key], project[key])) return `Изменено запрещённое поле ${key}`;
 }
 const bi = baseProject.input ?? {};
 const ni = project.input ?? {};
 const allowed = isRoof ? ALLOWED_ROOF_INPUT : ALLOWED_WOOD_INPUT;
 const inputKeys = new Set([...Object.keys(bi), ...Object.keys(ni)]);
 for (const key of inputKeys) {
  if (same(bi[key], ni[key])) continue;
  if (!allowed.has(key)) return `Изменено запрещённое поле input.${key}`;
  if (isRoof && key === 'decor') {
   const decorErr = checkDecorItemsWhitelist(bi.decor, ni.decor);
   if (decorErr) return decorErr;
  }
 }
 return null;
}

function checkWoodEffect(h) {
 const zones = h.metrics?.finishes?.zones ?? [];
 const entries = h.walls.flatMap((w, wall) =>
  w.openings
   .filter(o => o.kind === 'entry')
   .map(o => ({wall, u: o.u, width: o.width, b: o.b, t: o.t})),
 );
 const woodZones = zones.filter(
  z => z.role === 'accent' && z.material === 'wood' && Number(z.exposed) > 0,
 );
 const woodExposedArea = woodZones.reduce((sum, z) => sum + Number(z.exposed), 0);
 const entryCovered =
  entries.length > 0 &&
  entries.every(e =>
   woodZones.some(
    z =>
     z.wall === e.wall &&
     z.from <= e.u - e.width / 2 + EPS &&
     z.to >= e.u + e.width / 2 - EPS &&
     z.bottom <= e.b + EPS &&
     z.top >= e.t - EPS,
   ),
 );
 const exposedMain = Number(h.metrics?.finishes?.exposedMain ?? 0);
 const entryWallIdx = entries[0]?.wall ?? null;
 const wallEntry =
  entryWallIdx === null
   ? null
   : (h.metrics?.finishes?.walls ?? []).find(w => w.wall === entryWallIdx) ?? null;
 const entryWallMainExposed =
  wallEntry?.visible?.main !== undefined ? Number(wallEntry.visible.main) : null;
 const firstZone = woodZones[0] ?? null;
 const met =
  h.c.finish === 'entry' &&
  h.c.secondary === 'wood' &&
  entryCovered &&
  woodExposedArea > 0 &&
  exposedMain > 0 &&
  entryWallMainExposed !== null &&
  entryWallMainExposed > 0;
 return {
  met,
  zoneRole: firstZone?.role ?? null,
  zoneMaterial: firstZone?.material ?? null,
  entryCovered,
  woodExposedArea,
  exposedMain,
  entryWallMainExposed,
  accentMainDelta: firstZone?.main?.delta ?? null,
 };
}

function roofGeometryChanged(baseH, nextH) {
 const baseBlocks = baseH.blocks.map(b => b.planes);
 const nextBlocks = nextH.blocks.map(b => b.planes);
 return (
  !same(nextH.planes, baseH.planes) ||
  !same(nextH.roofForm?.triangles ?? null, baseH.roofForm?.triangles ?? null) ||
  !same(nextBlocks, baseBlocks)
 );
}

export function inspectOption(ctx, project, target) {
 if (!VALID_TARGETS.has(target)) {
  throw new TypeError(`Неизвестный target: ${String(target)}`);
 }
 if (!project || typeof project !== 'object' || !project.input) {
  throw new TypeError('Проект должен быть объектом с полем input');
 }
 const isRoof = ROOF_TARGETS.has(target);
 const wlErr = checkWhitelist(ctx.project, project, isRoof);
 if (wlErr) return failResult(wlErr);

 const families = isRoof ? ['roof'] : ['secondary', 'finish'];
 const evalRes = evaluate(ctx, project, families);
 if (!evalRes.ok) return failResult(evalRes.reason);

 const baseInsp = corpusInspect(ctx.lib, ctx.project, ctx.house.card.style, ctx.house.card.id);
 const nextInsp = corpusInspect(ctx.lib, project, ctx.house.card.style, ctx.house.card.id);
 const refH = baseInsp.observed.geometry;
 const h = nextInsp.observed.geometry;
 try {
  check31(h, refH);
 } catch (err) {
  if (!isRefusalError(err)) throw err;
  return failResult(err.message);
 }

 const baseApplied = ctx.base.signals.applied;
 const nextApplied = evalRes.signals.applied;
 const baseSet = new Set(baseApplied);
 const nextSet = new Set(nextApplied);
 const addedCodes = nextApplied.filter(id => !baseSet.has(id));
 const lostCodes = baseApplied.filter(id => !nextSet.has(id));

 const svgChanged = evalRes.signals.svgHash !== ctx.base.signals.svgHash;
 const roofChanged = roofGeometryChanged(refH, h);
 const wood = checkWoodEffect(h);

 const met = isRoof
  ? evalRes.changed && svgChanged && h.c.roof === target && roofChanged
  : evalRes.changed && svgChanged && wood.met;
 const clean =
  Array.isArray(evalRes.signals.checks) &&
  evalRes.signals.checks.length === 3 &&
  evalRes.signals.checks.every(c => c === 0);

 const facts = {
  target,
  roof: h.c.roof,
  gableForm: h.c.gableForm ?? null,
  rise: h.c.rise ?? null,
  planesCount: h.planes.length,
  trianglesCount: h.roofForm?.triangles?.length ?? 0,
  roofGeometryChanged: roofChanged,
  svgChanged,
  zoneRole: wood.zoneRole,
  zoneMaterial: wood.zoneMaterial,
  entryCovered: wood.entryCovered,
  woodExposedArea: wood.woodExposedArea,
  exposedMain: wood.exposedMain,
  baseMaterial: refH.c.material,
  entryWallMainExposed: wood.entryWallMainExposed,
  accentMainDelta: wood.accentMainDelta,
  outletsBefore: ctx.base.signals.outlets,
  outletsAfter: evalRes.signals.outlets,
  addedCodes,
  lostCodes,
 };

 return {
  ok: true,
  reason: '',
  met,
  clean,
  hash: evalRes.hash,
  signals: evalRes.signals,
  facts,
 };
}
