import {createHash} from 'node:crypto';
import {performance} from 'node:perf_hooks';
import {isDeepStrictEqual as same} from 'node:util';
import {diagnose} from '../fresh/arch34/facadeStudy.mjs';
import {measureFacade} from '../fresh/arch35/facade.mjs';
import {record} from '../fresh/arch35/joint.mjs';
import {checkPlan} from '../fresh/arch35/plan.mjs';
import {checkGrid} from '../fresh/arch37/catalogue.mjs';
import {inspect as corpusInspect} from '../fresh/corpus33/candidate.mjs';
import {owners} from '../fresh/corpus36/grid.mjs';
import {sheet} from '../fresh/synth/core.mjs';
import {profiles21} from '../fresh/synth/styles21.mjs';
import {assertFiniteNumbers, livingMinLux} from '../gf5/geometry.mjs';
import {evaluateBase} from '../gf5/inspect.mjs';
import {guardGf6, isRefusalError} from '../gf6/engine.mjs';

const FROZEN_INPUT_FIELDS = [
 'plot',
 'neighbours',
 'floors',
 'level',
 'grade',
 'width',
 'depth',
 'plan',
 'points',
 'rooms',
 'roles',
];
const FROZEN_YARD_FIELDS = ['house', 'plot', 'grade', 'front'];
const ROOF_FAMILIES = new Set(['roof', 'rise']);

const sha256 = payload => createHash('sha256').update(payload).digest('hex');

const normalizeSvg = svg =>
 svg
  .replace(/<!--[\s\S]*?-->/g, '')
  .replace(/<(title|desc|metadata)\b[\s\S]*?<\/\1>/gi, '');

const planWallsKey = h =>
 JSON.stringify([h.storeys.map(s => [s.floor, s.pts]), h.walls.map(w => [w.start, w.end, w.floor, w.block])]);

const roofGeomKey = h =>
 JSON.stringify([h.planes, h.roofForm?.triangles ?? null, h.blocks.map(b => b.planes), h.walls.map(w => w.top)]);

const openingsKey = h =>
 JSON.stringify(h.walls.map(w => w.openings.map(o => [o.kind, o.u, o.width, o.b, o.t, o.panes])));

const doorOpenings = fixed =>
 fixed.map(row => row.filter(o => o.kind !== 'window').map(o => [o.kind, o.u, o.width, o.b, o.t, o.panes]));

function validateFamilies(families) {
 if (!Array.isArray(families) || families.some(f => typeof f !== 'string' || !f)) {
  throw new TypeError('families должен быть массивом непустых строк');
 }
 return new Set(families);
}

function checkFrozenProjectFields(baseProject, project, famSet) {
 const bi = baseProject.input, ni = project.input;
 for (const key of FROZEN_INPUT_FIELDS) {
  if (!same(bi[key], ni[key])) throw Error(`Изменено запрещённое поле input.${key}`);
 }
 for (const key of FROZEN_YARD_FIELDS) {
  if (!same(baseProject.yard?.[key], project.yard?.[key])) {
   throw Error(`Изменено запрещённое поле yard.${key}`);
  }
 }
 if (!famSet.has('garden') && !same(baseProject.yard?.garden, project.yard?.garden)) {
  throw Error('Изменено поле yard.garden вне семейства garden');
 }
 if (!famSet.has('window') && !same(bi.fixed, ni.fixed)) {
  throw Error('Изменены проёмы input.fixed вне семейства window');
 }
 if (!same(doorOpenings(bi.fixed), doorOpenings(ni.fixed))) {
  throw Error('Изменены двери');
 }
}

function computeGardenHash(observed) {
 const plan = observed.plan;
 if (!plan) return null;
 const payload = {
  ring: plan.ring,
  zones: plan.zones,
  items: plan.items,
  area: plan.area,
  beds: plan.beds,
  lawn: plan.lawn,
  route: plan.route,
  stairs: observed.terrain?.stairs ?? null,
 };
 return sha256(JSON.stringify(payload));
}

export function computeMaterialized(observed) {
 const h = observed.geometry;
 const svgHash = sha256(normalizeSvg(sheet(h)));
 const gardenHash = computeGardenHash(observed);
 const payload = {
  svgHash,
  gardenHash,
  planes: h.planes,
  roofTriangles: h.roofForm?.triangles ?? null,
  blocksPlanes: h.blocks.map(b => b.planes),
  wallTops: h.walls.map(w => w.top),
  colors: h.colors ?? null,
  openings: h.walls.map(w => w.openings),
  decks: h.decks ?? null,
  platforms: h.platforms ?? null,
  decorParts: h.decor?.parts ?? null,
  rooftop: h.decor?.rooftop ?? null,
  finishes: h.metrics?.finishes ?? null,
 };
 return {hash: sha256(JSON.stringify(payload)), svgHash, gardenHash};
}

function buildSignals(observed, rec, plan, mat) {
 const signals = {
  living: livingMinLux(rec.lux, plan),
  privateRays: rec.privateRays,
  light: rec.light,
  garden: observed.garden?.style ?? null,
  appliedCount: rec.applied.length,
  applied: [...rec.applied],
  svgHash: mat.svgHash,
  gardenHash: mat.gardenHash,
  outlets: rec.outlets,
  checks: rec.checks,
 };
 assertFiniteNumbers(signals);
 return signals;
}

export function createContext(lib, house) {
 const evalCache = new Map();
 const baseCtx = evaluateBase(lib, house, evalCache);
 const {observed} = corpusInspect(lib, house.project, house.card.style, house.card.id);
 const h = observed.geometry;
 const mat = computeMaterialized(observed);
 const signals = buildSignals(observed, baseCtx.rec, house.plan, mat);
 return {
  lib,
  house,
  project: structuredClone(house.project),
  base: {hash: mat.hash, signals},
  baseCtx,
  evalCache,
  planWalls: planWallsKey(h),
  roofKey: roofGeomKey(h),
  baseOpenings: openingsKey(h),
 };
}

export function evaluate(ctx, project, families = []) {
 const t0 = performance.now();
 const elapsed = () => Math.round((performance.now() - t0) * 1000) / 1000;
 if (!project || typeof project !== 'object' || !Array.isArray(project.input?.fixed)) {
  throw new TypeError('Проект должен содержать непустой input.fixed');
 }
 const famSet = validateFamilies(families);
 const allowRoof = [...famSet].some(f => ROOF_FAMILIES.has(f));
 const allowWindow = famSet.has('window');
 try {
  checkFrozenProjectFields(ctx.project, project, famSet);
  checkGrid(project.input.fixed);
  const {row, observed} = corpusInspect(ctx.lib, project, ctx.house.card.style, ctx.house.card.id);
  const h = observed.geometry;
  if (allowRoof) {
   if (planWallsKey(h) !== ctx.planWalls) throw Error('Изменён план или стены при смене кровли');
   if (!allowWindow && openingsKey(h) !== ctx.baseOpenings) {
    throw Error('Изменены проёмы при смене кровли');
   }
  } else if (row.signature !== ctx.house.card.signature) {
   throw Error('Изменён объём дома');
  }
  checkPlan(ctx.house.plan, h);
  const roomOwners = owners(h, ctx.house.plan.zones);
  if (!same(roomOwners, ctx.baseCtx.roomOwners)) {
   throw Error('Нарушена принадлежность проёмов комнатам');
  }
  const cache = !allowRoof && roofGeomKey(h) === ctx.roofKey ? ctx.evalCache : new Map();
  const study = diagnose(h, ctx.house.plan, cache);
  const profile = profiles21[ctx.house.card.style - 1].items;
  const codes = profile.filter(id => study.applied.includes(id));
  const rec = record('gf8', study, measureFacade(h), codes);
  const reasons = guardGf6(ctx.baseCtx.rec, rec);
  if (reasons.length) {
   return {ok: false, reason: reasons.join('; '), changed: false, hash: '', ms: elapsed(), signals: null};
  }
  const mat = computeMaterialized(observed);
  const signals = buildSignals(observed, rec, ctx.house.plan, mat);
  return {
   ok: true,
   reason: '',
   changed: mat.hash !== ctx.base.hash,
   hash: mat.hash,
   ms: elapsed(),
   signals,
  };
 } catch (error) {
  if (!isRefusalError(error)) throw error;
  return {ok: false, reason: error.message, changed: false, hash: '', ms: elapsed(), signals: null};
 }
}
