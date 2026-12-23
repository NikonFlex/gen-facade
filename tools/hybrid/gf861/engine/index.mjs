import {isDeepStrictEqual as same} from 'node:util';
import {catalogue, checkGrid} from '../../fresh/arch37/catalogue.mjs';
import {checkPlan} from '../../fresh/arch35/plan.mjs';
import {generate} from '../../fresh/synth/core.mjs';
import {isRefusalError} from '../../gf6/engine.mjs';
import {makeDiagnostic, RefusalError} from './codes.mjs';
import {applyOps, flattenWindows, levelWindows} from './ops.mjs';
import {doorsOf, verifyAndMeasure} from './passport.mjs';
import {buildInput, validateHouse} from './program.mjs';

const MAX_GENERATE_CALLS = 2;
const FIXED_CUT_UNSUPPORTED = new Set([30, 35, 175]);

function refusalFromError(error, calls) {
 if (error instanceof RefusalError) {
  return {
   ok: false,
   calls,
   reason: error.message,
   diagnostics: [makeDiagnostic(error.code, undefined, error.direction)],
  };
 }
 if (!isRefusalError(error)) throw error;
 const msg = error.message ?? String(error);
 const code = 'ENGINE_REFUSAL';
 return {ok: false, calls, reason: msg, diagnostics: [makeDiagnostic(code, msg)]};
}

function buildSnapshot(house, seedInput, fixed) {
 const project = structuredClone(house.project);
 project.input = {
  ...structuredClone(seedInput),
  fixed: structuredClone(fixed),
  lightGoal: null,
  roofView: null,
  daylight: null,
  viewStudy: null,
  sunStudy: null,
 };
 return project;
}

function prepareFixed(hSeed, house, seedInput, program) {
 checkPlan(house.plan, hSeed);
 const rawFixed = catalogue(hSeed);
 if (!same(doorsOf(rawFixed), house.doors)) {
  throw new RefusalError('DOOR_INVARIANT', 'Двери каталога не совпадают с house.doors');
 }
 const fixed = program.native === true
  ? rawFixed
  : levelWindows(applyOps(rawFixed, seedInput, program.ops), seedInput.level);
 if (!same(doorsOf(fixed), house.doors)) {
  throw new RefusalError('DOOR_INVARIANT', 'Операторы изменили двери дома');
 }
 try {
  checkGrid(fixed);
 } catch (error) {
  throw new RefusalError('GRID_CHECK', error.message);
 }
 return fixed;
}

function checkRequiredFixedCuts(seedInput) {
 const requiredCut = (seedInput.decor?.required ?? []).find(id => FIXED_CUT_UNSUPPORTED.has(id));
 if (requiredCut !== undefined) {
  throw new RefusalError(
   'DECOR_REQUIRED_SKIPPED',
   `Деталь ${requiredCut} не поддерживается как обязательная при фиксированных проёмах`,
  );
 }
}

function validateFixedOpenings(fixed, house) {
 if (!Array.isArray(fixed)) {
  throw new RefusalError('GRID_CHECK', 'fixed должен быть массивом стен');
 }
 if (!same(doorsOf(fixed), house.doors)) {
  throw new RefusalError('DOOR_INVARIANT', 'Переданные двери fixed не совпадают с house.doors');
 }
 try {
  checkGrid(fixed);
 } catch (error) {
  throw new RefusalError('GRID_CHECK', error.message);
 }
}

function finalizeScene(h, context, hooks) {
 const {house, seedInput, fixed, calls} = context;
 const {study, ...measured} = verifyAndMeasure(h, house, fixed, hooks);
 const project = buildSnapshot(house, seedInput, fixed);
 const windows = flattenWindows(fixed, seedInput);
 hooks?.onHouse?.(h);
 if (study !== null) hooks?.onStudy?.(study);
 return {
  ok: true,
  calls,
  reason: '',
  ...measured,
  project,
  windows,
 };
}

function createRunner(lib, limit) {
 let calls = 0;
 return {
  get calls() {
   return calls;
  },
  run(input) {
   if (calls >= limit) {
    throw new RefusalError('HIDDEN_SEARCH_FORBIDDEN', `Превышен лимит ${limit} сборок generate`);
   }
   calls++;
   return generate(lib, input);
  },
 };
}

export function compile(lib, house, program, hooks = {}) {
 const runner = createRunner(lib, MAX_GENERATE_CALLS);
 try {
  validateHouse(house);
  const seedInput = buildInput(lib, house, program);
  checkRequiredFixedCuts(seedInput);
  const hSeed = runner.run(structuredClone(seedInput));
  const fixed = prepareFixed(hSeed, house, seedInput, program);
  const finalInput = {...structuredClone(seedInput), fixed: structuredClone(fixed)};
  const h = runner.run(finalInput);
  return finalizeScene(h, {house, seedInput, fixed, calls: runner.calls}, hooks);
 } catch (error) {
  return refusalFromError(error, runner.calls);
 }
}

export function refine(lib, house, program, fixed, hooks = {}) {
 const runner = createRunner(lib, 1);
 try {
  validateHouse(house);
  const seedInput = buildInput(lib, house, program);
  checkRequiredFixedCuts(seedInput);
  validateFixedOpenings(fixed, house);
  const clonedFixed = structuredClone(fixed);
  const finalInput = {...structuredClone(seedInput), fixed: structuredClone(clonedFixed)};
  const h = runner.run(finalInput);
  return finalizeScene(h, {house, seedInput, fixed: clonedFixed, calls: runner.calls}, hooks);
 } catch (error) {
  return refusalFromError(error, runner.calls);
 }
}
