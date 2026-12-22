import {resolve} from 'node:path';
import readline from 'node:readline';
import {pathToFileURL} from 'node:url';
import {diagnose} from '../fresh/arch34/facadeStudy.mjs';
import {measureFacade} from '../fresh/arch35/facade.mjs';
import {record} from '../fresh/arch35/joint.mjs';
import {checkPlan} from '../fresh/arch35/plan.mjs';
import {checkGrid} from '../fresh/arch37/catalogue.mjs';
import {inspect as corpusInspect} from '../fresh/corpus33/candidate.mjs';
import {owners} from '../fresh/corpus36/grid.mjs';
import {profiles21} from '../fresh/synth/styles21.mjs';
import {load} from '../fresh/world33/cases.mjs';
import {assertFiniteNumbers, isExpectedError, livingMinLux} from '../gf5/geometry.mjs';
import {evaluateBase, guardCandidate} from '../gf5/inspect.mjs';
import {DEFAULT_SITE, loadHouse} from '../gf5/measure.mjs';
import {applyDeltas, buildMenu, computeDeltas, selectTargets} from './primitives.mjs';

const eps = 1e-6;
const INSTRUMENTAL_CHECK31 = new Set([
 'Неконечное число в геометрии дома',
 'Некорректный лист SVG',
]);

export function isRefusalError(error) {
 if (!isExpectedError(error)) return false;
 return !INSTRUMENTAL_CHECK31.has(error.message);
}

function validateRequest(req) {
 if (!req || typeof req !== 'object') throw new TypeError('Запрос должен быть объектом');
 if (typeof req.dir !== 'string' || !req.dir) throw new TypeError('Запрос требует непустой dir');
 if (typeof req.id !== 'string' || !req.id) throw new TypeError('Запрос требует непустой id');
 if (!Array.isArray(req.edits)) throw new TypeError('Запрос требует массив edits');
 for (const d of req.edits) {
  if (!Number.isInteger(d) || d < 0 || d > 9) {
   throw new TypeError(`Некорректный код правки: ${String(d)}`);
  }
 }
}

function toPublicResult(rec, observers, plan) {
 const result = {
  lux: rec.lux,
  rays: rec.rays,
  light: rec.light,
  privateRays: rec.privateRays,
  observers,
  axes: rec.axes,
  living: livingMinLux(rec.lux, plan),
  outlets: rec.outlets,
  checks: rec.checks,
  applied: rec.applied,
 };
 assertFiniteNumbers(result);
 return result;
}

export function guardGf6(baseRec, nextRec) {
 const errors = guardCandidate(baseRec, nextRec);
 for (const [id, baseLux] of Object.entries(baseRec.lux)) {
  const nextLux = nextRec.lux[id];
  if (!Number.isFinite(nextLux) || nextLux < 0.95 * baseLux - eps) {
   errors.push(`свет комнаты ${id}`);
  }
 }
 for (const [id, baseRays] of Object.entries(baseRec.rays)) {
  const nextRays = nextRec.rays[id];
  if (!Number.isFinite(nextRays) || nextRays > baseRays) {
   errors.push(`лучи комнаты ${id}`);
  }
 }
 return errors;
}

function evaluateCandidate(lib, nextProject, house, baseCtx, evalCache) {
 checkGrid(nextProject.input.fixed);
 const {row, observed} = corpusInspect(lib, nextProject, house.card.style, house.card.id);
 if (row.signature !== house.card.signature) throw Error('Изменён объём дома');
 const h = observed.geometry;
 checkPlan(house.plan, h);
 const roomOwners = owners(h, house.plan.zones);
 if (JSON.stringify(roomOwners) !== JSON.stringify(baseCtx.roomOwners)) {
  throw Error('Нарушена принадлежность проёмов комнатам');
 }
 const study = diagnose(h, house.plan, evalCache);
 const profile = profiles21[house.card.style - 1].items;
 const codes = profile.filter(id => study.applied.includes(id));
 const rec = record('gf6', study, measureFacade(h), codes);
 const reasons = guardGf6(baseCtx.rec, rec);
 if (reasons.length) return {ok: false, reason: reasons.join('; ')};
 return {ok: true, result: toPublicResult(rec, study.observers, house.plan)};
}

export function createEngine(options = {}) {
 const lib = options.lib ?? load(options.site ?? DEFAULT_SITE).lib;
 let cached = null;

 function getHouseState(dir, id) {
  const key = `${dir}\0${id}`;
  if (cached && cached.key === key) return cached;
  const house = loadHouse({id, dir});
  const evalCache = new Map();
  const baseCtx = evaluateBase(lib, house, evalCache);
  const targets = selectTargets(house.project, house.plan, baseCtx.result);
  cached = {key, house, baseCtx, targets, evalCache};
  return cached;
 }

 function handle(req) {
  validateRequest(req);
  const {house, baseCtx, targets, evalCache} = getHouseState(req.dir, req.id);
  if (req.edits.length === 0) {
   const menu = buildMenu(house.project, targets, new Map());
   return {ok: true, result: baseCtx.result, project: structuredClone(house.project), menu};
  }
  const {deltas, lastHasTarget, lastChanged} = computeDeltas(targets, req.edits);
  if (!lastHasTarget) return {ok: false, reason: 'Нет целевого окна'};
  if (lastChanged === 0) return {ok: false, reason: 'Правка не меняет окна'};
  try {
   const nextProject = applyDeltas(house.project, deltas);
   const evaluated = evaluateCandidate(lib, nextProject, house, baseCtx, evalCache);
   if (!evaluated.ok) return evaluated;
   const menu = buildMenu(house.project, targets, deltas);
   return {ok: true, result: evaluated.result, project: nextProject, menu};
  } catch (error) {
   if (!isRefusalError(error)) throw error;
   return {ok: false, reason: error.message};
  }
 }

 return {handle};
}

async function runCli() {
 const engine = createEngine();
 const rl = readline.createInterface({input: process.stdin, crlfDelay: Infinity});
 for await (const raw of rl) {
  const line = raw.trim();
  if (!line) continue;
  const req = JSON.parse(line);
  const resp = engine.handle(req);
  process.stdout.write(`${JSON.stringify(resp)}\n`);
 }
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
 runCli().catch(err => {
  process.stderr.write(`${err?.stack ?? err}\n`);
  process.exit(1);
 });
}
