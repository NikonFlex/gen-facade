import {createHash} from 'node:crypto';
import {isDeepStrictEqual as same} from 'node:util';
import {lightGeometry} from '../../fresh/arch34/light.mjs';
import {diagnose} from '../../fresh/arch34/facadeStudy.mjs';
import {measureFacade} from '../../fresh/arch35/facade.mjs';
import {checkPlan} from '../../fresh/arch35/plan.mjs';
import {owners} from '../../fresh/corpus36/grid.mjs';
import {check31} from '../../fresh/synth/check31.mjs';
import {sheet} from '../../fresh/synth/core.mjs';
import {daylightStudy} from '../../fresh/synth/daylight.mjs';
import {sightlines, sightPlan} from '../../fresh/synth/sightlines.mjs';
import {views} from '../../fresh/synth/views.mjs';
import {windowsMaterialized} from '../../gf9/engine.mjs';
import {makeDiagnostic, RefusalError} from './codes.mjs';

const LIGHT_USES = new Set(['living', 'bedroom', 'kitchen']);
const SHUTTER_IDS = new Set([45, 46, 47, 48]);
const MIN_SHUTTER_GAP = 0.15;
const DENSE_RAYS = 201;
const EPS = 1e-7;

export const isDoor = o => o.kind !== 'window';
export const doorsOf = rows => rows.map(row => row.filter(isDoor));
const sha256 = payload => createHash('sha256').update(payload).digest('hex');

export function materializedDoorsMatch(expected, actual) {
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

function checkShutterGaps(h) {
 const gaps = new Map();
 for (const part of h.decor?.parts ?? []) {
  if (!SHUTTER_IDS.has(part.id)) continue;
  const wallLen = h.walls[part.wall].length;
  const minEdge = Math.min(...part.points.map(([u]) => Math.min(u, wallLen - u)));
  const key = `${part.id}|${part.wall}|${part.opening ?? 'none'}`;
  const prev = gaps.get(key);
  if (prev === undefined || minEdge < prev) gaps.set(key, minEdge);
 }
 for (const [key, gap] of gaps) {
  if (gap < MIN_SHUTTER_GAP - EPS) {
   throw new RefusalError('SHUTTER_GAP', `Зазор ставни < ${MIN_SHUTTER_GAP} м: ${key} (${gap.toFixed(3)} м)`);
  }
 }
}

function streetSamples(c, count) {
 const [left, front, right] = c.plot.bounds;
 const denom = count - 1;
 return Array.from({length: count}, (_, i) => [left + (i * (right - left)) / denom, -front, 1.6 - c.base]);
}

function measureFloorLightAndSight(h, level, observers, out) {
 const {floor, partitions, rooms} = level;
 const scene = {
  ...h,
  c: {...h.c, sightlines: {floor, partitions, tolerance: 0.1, goal: 'observe'}},
  metrics: {...h.metrics},
 };
 // Decompose compound hip roof only for ray checks, matching arch34/light.mjs.
 Object.assign(scene, lightGeometry(scene));
 scene.metrics.sightlines = sightlines(scene, sightPlan(scene));

 const points = rooms
  .filter(r => LIGHT_USES.has(r.use))
  .map(({id, center: [x, y]}) => ({id, x, y, height: 0.85}));
 if (points.length) {
  scene.c.daylight = {floor, points, transmission: 0.7, outdoor: 10000, sky: 'overcast', step: 0.1};
  const light = daylightStudy(scene);
  for (const p of light.points) out.lux[p.id] = p.lux;
 }

 for (const {id, center: [x, y]} of rooms.filter(r => r.use === 'bedroom')) {
  scene.c.viewStudy = {floor, wall: 0, eye: [x, y, 1.55], observers};
  const street = views(scene).street;
  if (street.unknown !== 0) {
   throw new RefusalError('VISIBILITY_UNKNOWN', `Неизвестные лучи видимости (${street.unknown}) для ${id}`);
  }
  out.rays201[id] = street.clear;
 }
}

function checkCoverage(plan, lux, rays201) {
 for (const f of plan.floors) {
  for (const r of f.rooms) {
   if (LIGHT_USES.has(r.use) && (!Object.hasOwn(lux, r.id) || !Number.isFinite(lux[r.id]))) {
    throw new RefusalError('LIGHT_COVERAGE', `Нет конечной освещённости для комнаты ${r.id}`);
   }
   if (r.use === 'bedroom' && (!Object.hasOwn(rays201, r.id) || !Number.isFinite(rays201[r.id]))) {
    throw new RefusalError('VISIBILITY_COVERAGE', `Нет конечной видимости (201) для спальни ${r.id}`);
   }
  }
 }
}

function summarizeDecor(h) {
 const log = h.decor?.log ?? [];
 const appliedSet = new Set(log.filter(r => r.status === 'applied' && r.count > 0).map(r => r.id));
 const requested = new Set([...(h.c.decor?.items ?? []), ...(h.c.decor?.required ?? []), ...log.map(r => r.id)]);
 return {
  applied: [...appliedSet],
  skipped: [...requested].filter(id => !appliedSet.has(id)),
  log,
 };
}

function collectDiagnostics(decor, quality) {
 const diagnostics = [];
 const skippedReasons = new Map();
 for (const row of decor.log) {
  if (row.status === 'skip' && !decor.applied.includes(row.id) && !skippedReasons.has(row.id)) {
   skippedReasons.set(row.id, row.reason);
  }
 }
 for (const [id, reason] of skippedReasons) {
  diagnostics.push(makeDiagnostic('DECOR_SKIPPED', `Код ${id}: ${reason}`));
 }
 if (quality.aligned[1] > 0 && quality.aligned[0] < quality.aligned[1]) {
  diagnostics.push(makeDiagnostic('QUALITY_HEADS', `${quality.aligned[0]}/${quality.aligned[1]}`));
 }
 if (quality.rhythm[1] > 0 && quality.rhythm[0] < quality.rhythm[1]) {
  diagnostics.push(makeDiagnostic('QUALITY_RHYTHM', `${quality.rhythm[0]}/${quality.rhythm[1]}`));
 }
 return diagnostics;
}

function runCheck(code, fn) {
 try {
  fn();
 } catch (error) {
  throw new RefusalError(code, error.message);
 }
}

function assertGeometryValid(h, house, fixed) {
 if (!materializedDoorsMatch(house.doors, doorsOf(h.walls.map(w => w.openings)))) {
  throw new RefusalError('DOOR_INVARIANT', 'Материализованные двери не совпадают с house.doors');
 }
 runCheck('PLAN_CHECK', () => checkPlan(house.plan, h));
 runCheck('OWNER_CHECK_FAILED', () => owners(h, house.plan.zones));
 if (!windowsMaterialized(fixed, h)) {
  throw new RefusalError('WINDOW_NOT_MATERIALIZED', 'Материализованные окна не совпадают с заданным каталогом');
 }
 const cutParts = (h.decor?.parts ?? []).filter(p => p.cut);
 if (cutParts.length > 0) {
  const cutIds = [...new Set(cutParts.map(p => p.id))].join(',');
  throw new RefusalError('DECOR_CUT_UNSUPPORTED', `Детали с вырезом стены (${cutIds}) недоступны при фиксированных проёмах`);
 }
 runCheck('CHECK31_FAILED', () => check31(h));
 checkShutterGaps(h);
}

export function verifyAndMeasure(h, house, fixed, hooks = {}) {
 assertGeometryValid(h, house, fixed);
 const out = {lux: {}, rays201: {}};
 const observers = streetSamples(h.c, DENSE_RAYS);
 for (const level of house.plan.floors) {
  measureFloorLightAndSight(h, level, observers, out);
 }
 checkCoverage(house.plan, out.lux, out.rays201);

 const quality = measureFacade(h);
 const decor = summarizeDecor(h);
 const svg = sheet(h);
 const hash = sha256(svg);
 const diagnostics = collectDiagnostics(decor, quality);
 const neighbourWindows = h.metrics.neighbours?.windows ?? [];
 const study = typeof hooks?.onStudy === 'function' ? diagnose(h, house.plan, new Map()) : null;
 return {...out, quality, ...decor, svg, hash, diagnostics, neighbourWindows, study};
}
