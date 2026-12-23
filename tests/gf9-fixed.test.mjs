import assert from 'node:assert/strict';
import test from 'node:test';
import {actionKey, indexTrials, simulateFixed} from '../tools/hybrid/gf9/fixed.mjs';

const A1 = {dw: 10, up: 0, scope: 0, material: 'brick', theme: 7};
const A2 = {dw: 0, up: 10, scope: 0, material: 'brick', theme: 7};
const A3 = {dw: 20, up: 0, scope: 0, material: 'brick', theme: 7};
const A4 = {dw: 0, up: 20, scope: 0, material: 'brick', theme: 7};

test('actionKey is canonical regardless of property order', () => {
 assert.equal(
  actionKey({theme: 7, material: 'brick', scope: 0, up: 10, dw: 0}),
  actionKey(A2),
 );
 assert.notEqual(actionKey(A1), actionKey(A2));
});

test('indexTrials extracts only executed exact action matches from matching house', () => {
 const plans = [
  {job: {goal: 5, material: 'brick', locked: false}, methods: {rule: [A1, A2, A3, A4]}},
 ];
 const record = {
  id: 't1',
  traces: [{rule: [{ok: true, hash: 'h1', lux: 120}, {ok: false, reason: 'gap'}]}],
 };
 const cache = indexTrials(plans, record);
 assert.equal(cache.size, 2);
 assert.deepEqual(cache.get(actionKey(A1)), {ok: true, hash: 'h1', lux: 120});
 assert.deepEqual(cache.get(actionKey(A2)), {ok: false, reason: 'gap'});
 assert.equal(cache.has(actionKey(A3)), false);
 assert.equal(cache.has(actionKey(A4)), false);
});

test('simulateFixed reuses exact trial hits, stops on full success, and avoids extra engine calls', () => {
 const base = {
  ok: true,
  hash: 'base',
  lux: 100,
  finish: {brick: 0, plaster: 0, wood: 0},
 };
 const full = {
  ok: true,
  hash: 'full',
  lux: 120,
  outside: [],
  finish: {brick: 100, plaster: 0, wood: 0},
 };
 const partial = {
  ok: true,
  hash: 'part',
  lux: 101,
  outside: [],
  finish: {brick: 50, plaster: 0, wood: 0},
 };
 const fixedPlans = [
  {job: {goal: 5, material: 'brick', locked: false}, order: [A1, A2, A3, A4]},
  {job: {goal: 10, material: 'brick', locked: false}, order: [A2, A1, A3, A4]},
 ];
 const trialCache = new Map([[actionKey(A1), full]]);
 let calls = 0;
 const runner = action => {
  calls++;
  return {...partial, hash: `eval-${action.dw}-${action.up}`};
 };
 const inputOf = action => ({dw: action.dw, up: action.up, scope: action.scope, t: action.theme, m: action.material});

 const out = simulateFixed('t1', base, fixedPlans, {trialCache, runTrial: runner, inputOf});
 assert.equal(out.id, 't1');
 assert.equal(out.traces.length, 2);
 // Request 1: A1 reused from trialCache and satisfies goal=5 + finish=100 -> early stop at 1 step.
 assert.equal(out.traces[0].length, 1);
 assert.equal(out.traces[0][0].hash, 'full');
 // Request 2: A2 evaluated (not in cache), A1 reused from cache and satisfies goal=10 + finish=100 -> early stop at 2 steps.
 assert.equal(out.traces[1].length, 2);
 assert.equal(out.traces[1][1].hash, 'full');
 assert.equal(calls, 1);
 assert.equal(out.unique, 1);
 assert.equal(out.reused, 2);
});
