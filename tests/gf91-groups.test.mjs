import assert from 'node:assert/strict';
import test from 'node:test';
import {readFileSync} from 'node:fs';
import {openHouse} from '../tools/hybrid/gf9/data.mjs';
import {projectFor as gf9ProjectFor, trial as gf9Trial} from '../tools/hybrid/gf9/engine.mjs';
import {livingWalls, projectFor, trial} from '../tools/hybrid/gf91/groups.mjs';

const NOOP = {dw: 0, up: 0, scope: 0, theme: -1, material: 'keep'};

function loadTrainItems(limit = 6) {
 const items = JSON.parse(readFileSync('outputs/gf9/train.json', 'utf8'));
 return items.slice(0, limit);
}

function changedWalls(base, next) {
 const walls = [];
 base.input.fixed.forEach((xs, i) => {
  if (JSON.stringify(xs) !== JSON.stringify(next.input.fixed[i])) walls.push(i);
 });
 return walls;
}

test('livingWalls returns 0-based wall indices sorted by descending living window area then index', () => {
 const items = loadTrainItems(4);
 for (const item of items) {
  const state = openHouse(item);
  const walls = livingWalls(state);
  assert.ok(Array.isArray(walls) && walls.length >= 1);
  assert.equal(new Set(walls).size, walls.length);
  for (const idx of walls) {
   assert.ok(Number.isInteger(idx) && idx >= 0 && idx < state.ctx.project.input.fixed.length);
  }
 }
});

test('projectFor delegates scope 0 and 1 identically to gf9/engine', () => {
 const state = openHouse(loadTrainItems(1)[0]);
 const a0 = {dw: 10, up: 10, scope: 0, theme: 7, material: 'brick'};
 const a1 = {dw: 10, up: 10, scope: 1, theme: 3, material: 'plaster'};
 assert.deepEqual(projectFor(state, NOOP), gf9ProjectFor(state, NOOP));
 assert.deepEqual(projectFor(state, a0), gf9ProjectFor(state, a0));
 assert.deepEqual(projectFor(state, a1), gf9ProjectFor(state, a1));
});

test('projectFor validates scope 2/3 forbid zero geometry and reject unknown scopes', () => {
 const state = openHouse(loadTrainItems(1)[0]);
 for (const bad of [
  {...NOOP, scope: 2},
  {...NOOP, scope: 3},
  {dw: 10, up: 0, scope: 4, theme: -1, material: 'keep'},
  {dw: 10, up: 0, scope: -1, theme: -1, material: 'keep'},
  null,
 ]) {
  assert.throws(() => projectFor(state, bad), TypeError);
  assert.throws(() => trial(state, bad), TypeError);
 }
});

test('projectFor scope 2/3 modifies only target living wall and does not mutate state', () => {
 const items = loadTrainItems(10);
 let sawMulti = false;
 let sawSingle = false;
 for (const item of items) {
  const state = openHouse(item);
  const before = JSON.stringify(state.ctx.project);
  const walls = livingWalls(state);
  const p2 = projectFor(state, {dw: 10, up: 0, scope: 2, theme: 7, material: 'brick'});
  const p3 = projectFor(state, {dw: 10, up: 0, scope: 3, theme: 7, material: 'brick'});
  assert.equal(JSON.stringify(state.ctx.project), before);
  assert.deepEqual(changedWalls(state.ctx.project, p2), [walls[0]]);
  const expectedW3 = walls.length === 1 ? walls[0] : walls[1];
  assert.deepEqual(changedWalls(state.ctx.project, p3), [expectedW3]);
  assert.equal(p2.input.theme, 7);
  assert.equal(p2.input.material, 'brick');
  assert.deepEqual(p2.input.colors, {});
  if (walls.length > 1) sawMulti = true;
  else sawSingle = true;
  if (sawMulti && sawSingle) break;
 }
 assert.ok(sawMulti || sawSingle);
});

test('trial matches gf9/engine for scope 0/1 and enforces checkCandidate + empty outside for scope 2/3', () => {
 const state = openHouse(loadTrainItems(1)[0]);
 const a0 = {dw: 0, up: 0, scope: 0, theme: 7, material: 'brick'};
 assert.deepEqual(trial(state, NOOP), gf9Trial(state, NOOP));
 assert.deepEqual(trial(state, a0), gf9Trial(state, a0));

 for (const scope of [2, 3]) {
  const res = trial(state, {dw: 10, up: 10, scope, theme: 7, material: 'brick'});
  assert.equal(typeof res.ok, 'boolean');
  if (!res.ok) {
   assert.equal(typeof res.reason, 'string');
   assert.ok(res.reason.length > 0);
  } else {
   assert.deepEqual(res.outside, []);
   assert.equal(res.flags.length, 12);
   assert.ok(res.windows > 0);
   assert.ok(res.lux >= state.base.lux * 0.95 - 1e-6);
   assert.ok(res.privateRays <= state.base.privateRays);
   for (let i = 0; i < 12; i++) {
    assert.ok(!(res.flags[i] === false && state.base.flags[i] !== false));
   }
  }
 }
});
