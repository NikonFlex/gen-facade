import {createHash} from 'node:crypto';
import {isDeepStrictEqual as same} from 'node:util';
import {diagnose} from '../fresh/arch34/facadeStudy.mjs';
import {measureFacade} from '../fresh/arch35/facade.mjs';
import {checkPlan} from '../fresh/arch35/plan.mjs';
import {checkGrid} from '../fresh/arch37/catalogue.mjs';
import {owners} from '../fresh/corpus36/grid.mjs';
import {check31} from '../fresh/synth/check31.mjs';
import {generate, roofAt, sheet} from '../fresh/synth/core.mjs';
import {outlets} from '../fresh/synth/outlets31.mjs';
import {assertFiniteNumbers} from '../gf5/geometry.mjs';
import {isRefusalError} from '../gf6/engine.mjs';
import {inspectDrain} from '../gf8/linked/drain.mjs';
import {diagnostics} from '../gf85/quality.mjs';
import {windowsMaterialized} from '../gf9/engine.mjs';
import {shutterGaps} from '../gf10/shutters.mjs';

const LIGHT_USES = new Set(['living', 'bedroom', 'kitchen']);

const MIN_SHUTTER_GAP = 0.15;
const EPS = 1e-7;
const fail = reason => ({ok: false, reason});
const isDoor = o => o.kind !== 'window';
const doorsOf = rows => rows.map(row => row.filter(isDoor));
const sha256 = payload => createHash('sha256').update(payload).digest('hex');

function validateArgs(scene, fixed) {
 if (!scene || typeof scene !== 'object' || !scene.input || !scene.plan) {
  throw new TypeError('scene должен содержать input, doors и plan');
 }
 if (scene.input.fixed !== null) {
  throw new TypeError('scene.input.fixed должен быть null');
 }
 if (!Array.isArray(scene.doors) || !Array.isArray(fixed)) {
  throw new TypeError('doors и fixed должны быть массивами');
 }
}

function materializedDoorsMatch(expected, actual) {
 if (expected.length !== actual.length) return false;
 return expected.every((expWall, w) => {
  const actWall = actual[w];
  if (expWall.length !== actWall.length) return false;
  return expWall.every((exp, i) => {
   const act = actWall[i];
   return Object.keys(exp).every(k => Object.hasOwn(act, k) && same(act[k], exp[k]));
  });
 });
}

function checkRoomCoverage(plan, lux, rays) {
 for (const f of plan.floors) {
  for (const r of f.rooms) {
   if (LIGHT_USES.has(r.use) && (!Object.hasOwn(lux, r.id) || !Number.isFinite(lux[r.id]))) {
    throw new TypeError(`Нет конечной освещённости для комнаты ${r.id}`);
   }
   if (r.use === 'bedroom' && (!Object.hasOwn(rays, r.id) || !Number.isFinite(rays[r.id]))) {
    throw new TypeError(`Нет конечных лучей для спальни ${r.id}`);
   }
  }
 }
}

function evaluate(lib, scene, fixed) {
 const {input, doors, plan} = scene;
 if (!same(doorsOf(fixed), doors)) return fail('Изменены двери');
 checkGrid(fixed);
 const h = generate(lib, {...structuredClone(input), fixed: structuredClone(fixed)});
 if (!materializedDoorsMatch(doors, doorsOf(h.walls.map(w => w.openings)))) {
  return fail('Материализованные двери не совпадают с doors');
 }
 checkPlan(plan, h);
 owners(h, plan.zones);
 if (!windowsMaterialized(fixed, h)) return fail('windows-not-materialized');
 if (h.decor.parts.some(r => r.cut)) return fail('Несогласованный вырез');
 check31(h);
 for (const [key, gap] of shutterGaps(h)) {
  if (gap < MIN_SHUTTER_GAP - EPS) return fail(`Зазор ставни < 0.15 м: ${key}`);
 }
 const study = diagnose(h, plan, new Map());
 const quality = measureFacade(h);
 const lux = Object.fromEntries(study.floors.flatMap(f => f.lights.map(p => [p.id, p.lux])));
 const rays = Object.fromEntries(study.floors.flatMap(f => f.sight.map(p => [p.id, p.clear])));
 checkRoomCoverage(plan, lux, rays);
 const diag = diagnostics(Array.from({length: 6}, () => ({pass: true})), h);
 const drain = inspectDrain(h, {outletsFn: outlets, roofAtFn: roofAt});
 const result = {
  ok: true,
  lux,
  rays,
  quality,
  axes: study.axes,
  windows: study.windows,
  outlets: study.outlets,
  applied: study.applied,
  covered: drain.covered,
  heads: diag.rules[7].pass,
  glazing: diag.rules[8].pass,
  hash: sha256(sheet(h)),
 };
 assertFiniteNumbers({
  lux: result.lux,
  rays: result.rays,
  axes: result.axes,
  windows: result.windows,
  outlets: result.outlets,
 });
 return result;
}

export function measure(lib, scene, fixed) {
 validateArgs(scene, fixed);
 try {
  return evaluate(lib, scene, fixed);
 } catch (error) {
  if (!isRefusalError(error)) throw error;
  return fail(error.message);
 }
}
