import {mkdirSync, renameSync, writeFileSync} from 'node:fs';
import {basename, dirname, resolve} from 'node:path';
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
import {assertFiniteNumbers, findRoom, livingMinLux, roundMeters} from '../gf5/geometry.mjs';
import {evaluateBase} from '../gf5/inspect.mjs';
import {DEFAULT_SITE, loadHouse} from '../gf5/measure.mjs';
import {guardGf6, isRefusalError} from '../gf6/engine.mjs';
import {selectTargets} from '../gf6/primitives.mjs';

const eps = 1e-6;
const MIN_SILL_M = 0.15;

export const ACTIONS = [
 {id: 0, label: 'Гостиные: ширина +30 см', target: 'livingAll', dWidth: 30, dSill: 0, dShift: 0},
 {id: 1, label: 'Гостиные: ширина +20 см', target: 'livingAll', dWidth: 20, dSill: 0, dShift: 0},
 {id: 2, label: 'Гостиные: ширина +10 см', target: 'livingAll', dWidth: 10, dSill: 0, dShift: 0},
 {id: 3, label: 'Спальня (лучи): сдвиг +40 см', target: 'bedroomOne', dWidth: 0, dSill: 0, dShift: 40},
 {id: 4, label: 'Спальня (лучи): сдвиг −40 см', target: 'bedroomOne', dWidth: 0, dSill: 0, dShift: -40},
 {id: 5, label: 'Спальня (лучи): сдвиг +20 см', target: 'bedroomOne', dWidth: 0, dSill: 0, dShift: 20},
 {id: 6, label: 'Панорама (сад): ширина +30 см, низ −15 см', target: 'livingGarden', dWidth: 30, dSill: 15, dShift: 0, requireGarden: true},
 {id: 7, label: 'Панорама (все гостиные): ширина +20 см, низ −15 см', target: 'livingAll', dWidth: 20, dSill: 15, dShift: 0, requireGarden: true},
 {id: 8, label: 'Панорама (все гостиные): низ −10 см', target: 'livingAll', dWidth: 0, dSill: 10, dShift: 0, requireGarden: true},
];

export function gardenArea(project) {
 const {fixed, rooms, roles, level} = project?.input ?? {};
 if (!Array.isArray(roles)) throw new TypeError('Вход требует input.roles');
 let area = 0;
 for (const [w, row] of fixed.entries()) {
  if (roles[w] !== 'garden') continue;
  for (const o of row) {
   if (o.kind !== 'window') continue;
   const zone = findRoom(rooms, level, w, o);
   if (zone.use === 'living') area += o.width * (o.t - o.b);
  }
 }
 if (!Number.isFinite(area)) throw new TypeError('Неконечная площадь окон в сад');
 return roundMeters(area);
}

function selectActionWindows(project, targets, action) {
 const roles = project.input.roles;
 if (!Array.isArray(roles)) throw new TypeError('Вход требует input.roles');
 const gardenLiving = targets.livingWindows.filter(w => roles[w.wall] === 'garden');
 if (action.requireGarden && !gardenLiving.length) {
  throw Error('Нет окон гостиных на стороне сада');
 }
 if (action.target === 'livingAll') return targets.livingWindows;
 if (action.target === 'livingGarden') return gardenLiving;
 if (action.target === 'bedroomOne') return targets.bedroomWindow ? [targets.bedroomWindow] : [];
 throw new TypeError(`Неизвестная цель действия: ${action.target}`);
}

export function applyAction(baseProject, targets, action) {
 const list = selectActionWindows(baseProject, targets, action);
 if (!list.length) throw Error('Нет целевого окна');
 const keySet = new Set(list.map(w => `${w.wall}:${w.index}`));
 const next = structuredClone(baseProject);
 const level = next.input.level;
 let changed = 0;
 next.input.fixed = next.input.fixed.map((row, w) =>
  row.map((opening, i) => {
   if (!keySet.has(`${w}:${i}`)) return {...opening};
   const width = roundMeters(opening.width + action.dWidth / 100);
   const u = roundMeters(opening.u + action.dShift / 100);
   const b = roundMeters(opening.b - action.dSill / 100);
   const floorIdx = Math.floor((opening.b + eps) / level);
   const minB = floorIdx * level + MIN_SILL_M;
   if (!(width > 0)) throw Error('Неположительная ширина окна');
   if (action.dSill > 0 && b < minB - eps) throw Error('Подоконник ниже 15 см от пола');
   if (width !== opening.width || u !== opening.u || b !== opening.b) changed++;
   return {...opening, width, u, b};
  }),
 );
 if (changed === 0) throw Error('Правка не меняет окна');
 return next;
}

function toPublicResult(rec, observers, plan, project) {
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
  garden: gardenArea(project),
 };
 assertFiniteNumbers(result);
 return result;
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
 const rec = record('gf7', study, measureFacade(h), codes);
 const reasons = guardGf6(baseCtx.rec, rec);
 if (reasons.length) return {ok: false, reason: reasons.join('; ')};
 return {ok: true, result: toPublicResult(rec, study.observers, house.plan, nextProject)};
}

export function measureHouseGf7(lib, house) {
 const evalCache = new Map();
 const baseCtx = evaluateBase(lib, house, evalCache);
 const baseResult = toPublicResult(baseCtx.rec, baseCtx.observers, house.plan, house.project);
 const targets = selectTargets(house.project, house.plan, baseResult);
 const trials = ACTIONS.map(action => {
  try {
   const nextProject = applyAction(house.project, targets, action);
   const evaluated = evaluateCandidate(lib, nextProject, house, baseCtx, evalCache);
   if (!evaluated.ok) return {id: action.id, label: action.label, ok: false, reason: evaluated.reason};
   return {id: action.id, label: action.label, ok: true, result: evaluated.result, project: nextProject};
  } catch (error) {
   if (!isRefusalError(error)) throw error;
   return {id: action.id, label: action.label, ok: false, reason: error.message};
  }
 });
 return {base: {project: structuredClone(house.project), result: baseResult}, trials};
}

function writeAtomic(path, data) {
 mkdirSync(dirname(path), {recursive: true});
 const tmp = `${path}.${process.pid}.tmp`;
 writeFileSync(tmp, `${JSON.stringify(data)}\n`);
 renameSync(tmp, path);
}

function runCli() {
 const [houseDir, outFile] = process.argv.slice(2);
 if (!houseDir || !outFile) {
  throw new TypeError('Usage: node tools/hybrid/gf7/engine.mjs <HOUSE_DIR> <OUTFILE>');
 }
 const dir = resolve(houseDir);
 const id = basename(dir);
 const {lib} = load(DEFAULT_SITE);
 const data = measureHouseGf7(lib, loadHouse({id, dir}));
 writeAtomic(resolve(outFile), data);
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
 try {
  runCli();
 } catch (err) {
  process.stderr.write(`${err?.stack ?? err}\n`);
  process.exit(1);
 }
}
