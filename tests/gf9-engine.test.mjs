import assert from 'node:assert/strict';
import test from 'node:test';
import {loadHouse} from '../tools/hybrid/gf5/measure.mjs';
import {projectFor, setup, trial} from '../tools/hybrid/gf9/engine.mjs';

const NOOP = {dw: 0, up: 0, scope: 0, theme: -1, material: 'keep'};
const H01_DIR = 'outputs/gf833/source/houses/h01';
const H02_DIR = 'outputs/gf833/source/houses/h02';

const loadH = (id, dir) => loadHouse({id, dir});

function countChanged(base, next) {
 let n = 0;
 base.input.fixed.forEach((xs, i) => xs.forEach((o, j) => {
  if (o.kind !== 'window') return;
  const v = next.input.fixed[i][j];
  if (o.width !== v.width || o.t !== v.t || o.b !== v.b || o.u !== v.u) n++;
 }));
 return n;
}

test('setup returns ctx, before, and valid base result for h01', () => {
 const state = setup(loadH('h01', H01_DIR));
 assert.ok(state.ctx && state.before && state.base);
 assert.equal(state.base.ok, true);
 assert.equal(state.base.hash, state.ctx.base.hash);
 assert.equal(state.base.flags.length, 12);
 assert.ok(Number.isFinite(state.base.lux) && state.base.lux > 0);
 assert.ok(Number.isFinite(state.base.a) && state.base.a >= 0 && state.base.a <= 100);
 assert.ok(Number.isInteger(state.base.privateRays) && state.base.privateRays >= 0);
 assert.deepEqual(state.base.outside, []);
 assert.equal(state.base.windows, 0);
 assert.equal(typeof state.base.main, 'string');
 assert.equal(typeof state.base.trim, 'string');
 assert.equal(typeof state.base.material, 'string');
 assert.equal(typeof state.base.theme, 'number');
 assert.ok(Number.isFinite(state.base.mainShare) && state.base.mainShare >= 0 && state.base.mainShare <= 1);
 assert.ok(state.base.contrast === null || Number.isFinite(state.base.contrast));
});

test('noop trial matches base result', () => {
 const state = setup(loadH('h01', H01_DIR));
 const res = trial(state, NOOP);
 assert.deepEqual(res, state.base);
});

test('projectFor validates action contract strictly', () => {
 const state = setup(loadH('h01', H01_DIR));
 const badActions = [
  null,
  {...NOOP, dw: 5},
  {...NOOP, dw: 40},
  {...NOOP, up: -10},
  {...NOOP, up: 15},
  {...NOOP, scope: 1},
  {...NOOP, scope: 2},
  {...NOOP, theme: 0},
  {...NOOP, theme: 9},
  {...NOOP, theme: 16},
  {...NOOP, theme: 24},
  {...NOOP, material: 'stone'},
 ];
 for (const action of badActions) {
  assert.throws(() => projectFor(state, action), TypeError);
  assert.throws(() => trial(state, action), TypeError);
 }
});

test('projectFor applies theme, resets colors, sets material, and does not mutate state', () => {
 const state = setup(loadH('h01', H01_DIR));
 const beforeJson = JSON.stringify(state.ctx.project);
 const next = projectFor(state, {dw: 0, up: 0, scope: 0, theme: 7, material: 'brick'});
 assert.equal(next.input.theme, 7);
 assert.deepEqual(next.input.colors, {});
 assert.equal(next.input.material, 'brick');
 assert.equal(JSON.stringify(state.ctx.project), beforeJson);

 const keep = projectFor(state, NOOP);
 assert.equal(keep.input.theme, state.ctx.project.input.theme);
 assert.equal(keep.input.material, state.ctx.project.input.material);
 assert.deepEqual(keep.input.colors, state.ctx.project.input.colors);
});

test('projectFor supports allowed gf819 palettes and materials', () => {
 const state = setup(loadH('h01', H01_DIR));
 for (const theme of [3, 4, 7, 33, 17, 20]) {
  const next = projectFor(state, {...NOOP, theme});
  assert.equal(next.input.theme, theme);
  assert.deepEqual(next.input.colors, {});
 }
 for (const material of ['brick', 'plaster', 'wood']) {
  const next = projectFor(state, {...NOOP, material});
  assert.equal(next.input.material, material);
 }
});

test('projectFor widens and lifts living windows in cm for scope 0 and 1', () => {
 const state = setup(loadH('h01', H01_DIR));
 const s0 = projectFor(state, {dw: 10, up: 20, scope: 0, theme: -1, material: 'keep'});
 const s1 = projectFor(state, {dw: 10, up: 20, scope: 1, theme: -1, material: 'keep'});
 const c0 = countChanged(state.ctx.project, s0);
 const c1 = countChanged(state.ctx.project, s1);
 assert.ok(c0 > 0);
 assert.ok(c1 >= c0);
});

test('trial returns ok result with expected fields or refusal reason across actions', () => {
 const state = setup(loadH('h01', H01_DIR));
 const actions = [
  {dw: 0, up: 0, scope: 0, theme: 7, material: 'brick'},
  {dw: 0, up: 0, scope: 0, theme: 33, material: 'brick'},
  {dw: 0, up: 0, scope: 0, theme: 3, material: 'plaster'},
  {dw: 0, up: 0, scope: 0, theme: 17, material: 'wood'},
  {dw: 10, up: 0, scope: 0, theme: -1, material: 'keep'},
  {dw: 0, up: 10, scope: 0, theme: -1, material: 'keep'},
  {dw: 10, up: 10, scope: 1, theme: 4, material: 'plaster'},
  {dw: 30, up: 30, scope: 1, theme: 20, material: 'wood'},
 ];
 let okCount = 0;
 for (const action of actions) {
  const res = trial(state, action);
  assert.equal(typeof res.ok, 'boolean');
  if (!res.ok) {
   assert.equal(typeof res.reason, 'string');
   assert.ok(res.reason.length > 0);
  } else {
   okCount++;
   assert.equal(res.flags.length, 12);
   assert.ok(Array.isArray(res.outside));
   assert.ok(Number.isInteger(res.windows) && res.windows >= 0);
   assert.ok(res.lux >= state.base.lux * 0.95 - 1e-6);
   assert.ok(res.privateRays <= state.base.privateRays);
   for (let i = 0; i < 12; i++) {
    assert.ok(!(res.flags[i] === false && state.base.flags[i] !== false));
   }
   if (action.theme >= 0) assert.equal(res.theme, action.theme);
   if (action.material !== 'keep') assert.equal(res.material, action.material);
   if (action.dw === 0 && action.up === 0) assert.equal(res.windows, 0);
  }
 }
 assert.ok(okCount >= 1);
});

test('setup and noop trial work on a second house h02', () => {
 const state = setup(loadH('h02', H02_DIR));
 assert.equal(state.base.ok, true);
 assert.equal(state.base.flags.length, 12);
 assert.deepEqual(trial(state, NOOP), state.base);
});

test('combined window + theme + material edit succeeds and preserves covered, belt, contrast flags', () => {
 const houses = ['h01', 'h02', 'h03', 'h04', 'h05'];
 const edits = [
  {dw: 10, up: 0, scope: 0, theme: 7, material: 'brick'},
  {dw: 0, up: 10, scope: 0, theme: 7, material: 'brick'},
  {dw: 10, up: 10, scope: 1, theme: 33, material: 'brick'},
 ];
 let passed = null;
 let baseRef = null;
 for (const id of houses) {
  const state = setup(loadH(id, `outputs/gf833/source/houses/${id}`));
  for (const action of edits) {
   const res = trial(state, action);
   if (res.ok && res.windows > 0 && res.theme === action.theme && res.material === action.material) {
    passed = {id, action, res};
    baseRef = state.base;
    break;
   }
  }
  if (passed) break;
 }
 assert.ok(passed, 'Expected at least one combined window+theme+material edit to succeed');
 assert.equal(typeof passed.res.flags[3], 'boolean');
 assert.equal(typeof passed.res.flags[4], 'boolean');
 assert.equal(typeof passed.res.flags[5], 'boolean');
 assert.ok(!(passed.res.flags[3] === false && baseRef.flags[3] !== false));
 assert.ok(!(passed.res.flags[4] === false && baseRef.flags[4] !== false));
 assert.ok(!(passed.res.flags[5] === false && baseRef.flags[5] !== false));
 assert.ok(Number.isFinite(passed.res.mainShare) && passed.res.mainShare >= 0 && passed.res.mainShare <= 1);
 assert.ok(passed.res.contrast === null || Number.isFinite(passed.res.contrast));
});
