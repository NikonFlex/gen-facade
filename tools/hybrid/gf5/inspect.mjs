import assert from 'node:assert/strict';
import {performance} from 'node:perf_hooks';
import {diagnose} from '../fresh/arch34/facadeStudy.mjs';
import {measureFacade} from '../fresh/arch35/facade.mjs';
import {guard, record} from '../fresh/arch35/joint.mjs';
import {checkPlan} from '../fresh/arch35/plan.mjs';
import {checkGrid} from '../fresh/arch37/catalogue.mjs';
import {inspect as corpusInspect} from '../fresh/corpus33/candidate.mjs';
import {owners} from '../fresh/corpus36/grid.mjs';
import {profiles21} from '../fresh/synth/styles21.mjs';
import {apply} from './edit.mjs';
import {assertFiniteNumbers, isExpectedError, livingMinLux} from './geometry.mjs';

const eps = 1e-6;

function near(a, b, label) {
 assert.ok(Number.isFinite(a) && Number.isFinite(b) && Math.abs(a - b) <= eps, label);
}

function verifyMapNear(actual, expected, label) {
 assert.deepEqual(Object.keys(actual).sort(), Object.keys(expected).sort(), label);
 for (const k of Object.keys(expected)) near(actual[k], expected[k], `${label}.${k}`);
}

function verifySelected(rec, selected) {
 assert.equal(rec.layout, selected.layout, 'audit.selected.layout');
 near(rec.light, selected.light, 'audit.selected.light');
 assert.equal(rec.privateRays, selected.privateRays, 'audit.selected.privateRays');
 if (selected.axes === null) assert.equal(rec.axes, null, 'audit.selected.axes');
 else near(rec.axes, selected.axes, 'audit.selected.axes');
 assert.equal(rec.windows, selected.windows, 'audit.selected.windows');
 assert.equal(rec.outlets, selected.outlets, 'audit.selected.outlets');
 assert.deepEqual(rec.checks, selected.checks, 'audit.selected.checks');
 assert.deepEqual(rec.counts, selected.counts, 'audit.selected.counts');
 assert.deepEqual(rec.applied, selected.applied, 'audit.selected.applied');
 assert.deepEqual(rec.codes, selected.codes, 'audit.selected.codes');
 verifyMapNear(rec.lux, selected.lux, 'audit.selected.lux');
 assert.deepEqual(rec.rays, selected.rays, 'audit.selected.rays');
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

function evaluateScene(lib, project, house, cache) {
 if (!Array.isArray(project?.input?.fixed) || !project.input.fixed.length) {
  throw new TypeError('Вход требует непустой project.input.fixed');
 }
 checkGrid(project.input.fixed);
 const {row, observed} = corpusInspect(lib, project, house.card.style, house.card.id);
 if (row.signature !== house.card.signature) throw Error('Изменён объём дома');
 const h = observed.geometry;
 checkPlan(house.plan, h);
 const roomOwners = owners(h, house.plan.zones);
 const study = diagnose(h, house.plan, cache);
 const profile = profiles21[house.card.style - 1].items;
 const codes = profile.filter(id => study.applied.includes(id));
 const rec = record('eval', study, measureFacade(h), codes);
 return {rec, observers: study.observers, roomOwners};
}

export function guardCandidate(baseRec, nextRec) {
 const errors = guard(baseRec, nextRec);
 if (baseRec.applied.some(id => !nextRec.applied.includes(id))) errors.push('applied');
 if (!Number.isFinite(nextRec.outlets) || nextRec.outlets < baseRec.outlets) errors.push('outlets');
 return errors;
}

export function evaluateBase(lib, house, cache = new Map()) {
 const evaluated = evaluateScene(lib, house.project, house, cache);
 verifySelected(evaluated.rec, house.audit.selected);
 const result = toPublicResult(evaluated.rec, evaluated.observers, house.plan);
 return {...evaluated, result};
}

export function evaluateTrial(lib, house, baseCtx, action, cache = new Map()) {
 const t0 = performance.now();
 const elapsed = () => Math.round((performance.now() - t0) * 1000) / 1000;
 try {
  const nextProject = apply(house.project, action);
  const {rec, observers, roomOwners} = evaluateScene(lib, nextProject, house, cache);
  if (JSON.stringify(roomOwners) !== JSON.stringify(baseCtx.roomOwners)) {
   throw Error('Нарушена принадлежность проёмов комнатам');
  }
  const reasons = guardCandidate(baseCtx.rec, rec);
  if (reasons.length) return {action: action.id, ok: false, reason: reasons.join('; '), ms: elapsed()};
  return {action: action.id, ok: true, result: toPublicResult(rec, observers, house.plan), ms: elapsed()};
 } catch (error) {
  if (!isExpectedError(error)) throw error;
  return {action: action.id, ok: false, reason: error.message, ms: elapsed()};
 }
}

export function measureHouse(lib, house, actions) {
 const cache = new Map();
 const baseCtx = evaluateBase(lib, house, cache);
 const trials = actions.map(action => evaluateTrial(lib, house, baseCtx, action, cache));
 return {id: house.id, base: baseCtx.result, trials};
}
