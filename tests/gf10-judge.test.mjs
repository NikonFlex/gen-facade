import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {openHouse, row} from '../tools/hybrid/gf9/data.mjs';
import {projectFor as gf9ProjectFor, trial as gf9Trial} from '../tools/hybrid/gf9/engine.mjs';
import {changedOutsideRooms, early, judge} from '../tools/hybrid/gf10/judge.mjs';

function loadTrainItems(limit = 4) {
 return JSON.parse(readFileSync('outputs/gf9/train.json', 'utf8')).slice(0, limit);
}

test('changedOutsideRooms detects added, removed, and moved windows in non-living rooms only', () => {
 const level = 3.0;
 const rooms = [
  {id: 'liv', wall: 0, floor: 1, from: 0, to: 6, use: 'living'},
  {id: 'bed', wall: 1, floor: 1, from: 0, to: 6, use: 'bed'},
  {id: 'kit', wall: 2, floor: 1, from: 0, to: 6, use: 'kitchen'},
 ];
 const baseFixed = [
  [{kind: 'window', u: 2, width: 1.2, b: 0.9, t: 2.4, panes: 2}],
  [{kind: 'window', u: 2, width: 1.0, b: 0.9, t: 2.4, panes: 1}],
  [{kind: 'window', u: 2, width: 1.0, b: 0.9, t: 2.4, panes: 1}],
 ];
 // Living window changed (ignored), bed window removed, kit window added.
 const nextFixed = [
  [{kind: 'window', u: 2, width: 1.4, b: 0.9, t: 2.4, panes: 2}],
  [],
  [
   {kind: 'window', u: 2, width: 1.0, b: 0.9, t: 2.4, panes: 1},
   {kind: 'window', u: 4, width: 1.0, b: 0.9, t: 2.4, panes: 1},
  ],
 ];
 assert.deepEqual(changedOutsideRooms(rooms, level, baseFixed, nextFixed), ['bed', 'kit']);
 assert.deepEqual(changedOutsideRooms(rooms, level, baseFixed, baseFixed), []);
});

test('judge accepts unchanged base project, matches gf9 base + row(), and sets strict=true', () => {
 const state = openHouse(loadTrainItems(1)[0]);
 const res = judge(state, structuredClone(state.ctx.project));
 assert.equal(res.ok, true);
 assert.equal(res.strict, true);
 assert.equal(res.strictReason, '');
 assert.equal(res.hash, state.base.hash);
 assert.equal(res.lux, state.base.lux);
 assert.equal(res.a, state.base.a);
 assert.deepEqual(res.flags, state.base.flags);
 assert.deepEqual(res.outside, []);
 assert.equal(res.windows, state.ctx.project.input.fixed.flat().filter(o => o.kind === 'window').length);
 const r = row(res);
 assert.ok(r.finish && Number.isFinite(r.finish.brick));
});

test('judge rejects frozen field changes and door modifications', () => {
 const state = openHouse(loadTrainItems(1)[0]);
 const badRoof = structuredClone(state.ctx.project);
 badRoof.input.roof = badRoof.input.roof === 'gable' ? 'hip' : 'gable';
 const r1 = judge(state, badRoof);
 assert.equal(r1.ok, false);
 assert.ok(r1.reason.length > 0);

 const badDoor = structuredClone(state.ctx.project);
 const entryWall = badDoor.input.fixed.find(xs => xs.some(o => o.kind === 'entry'));
 const entry = entryWall.find(o => o.kind === 'entry');
 entry.u += 0.1;
 const r2 = judge(state, badDoor);
 assert.equal(r2.ok, false);
 assert.ok(r2.reason.length > 0);
});

test('judge correlates with gf9 trial on training houses (strict agrees with gf9 ok)', () => {
 const items = loadTrainItems(2);
 const actions = [
  {dw: 0, up: 0, scope: 0, theme: 7, material: 'brick'},
  {dw: 10, up: 0, scope: 0, theme: -1, material: 'keep'},
  {dw: 0, up: 10, scope: 0, theme: -1, material: 'keep'},
  {dw: 10, up: 10, scope: 1, theme: 3, material: 'plaster'},
 ];
 for (const item of items) {
  const state = openHouse(item);
  for (const action of actions) {
   const p = gf9ProjectFor(state, action);
   const g9 = gf9Trial(state, action);
   const g10 = judge(state, p);
   if (g9.ok) {
    assert.equal(g10.ok, true);
    assert.equal(g10.strict, true);
    assert.equal(g10.hash, g9.hash);
    assert.equal(g10.lux, g9.lux);
    assert.equal(g10.a, g9.a);
    assert.deepEqual(g10.flags, g9.flags);
    assert.deepEqual(g10.outside, g9.outside);
   } else {
    assert.equal(g10.ok && g10.strict, false);
   }
  }
 }
});

test('judge handles window count change and reports non-strict or refusal without crashing', () => {
 const state = openHouse(loadTrainItems(1)[0]);
 const p = structuredClone(state.ctx.project);
 const wIdx = p.input.fixed.findIndex(xs => xs.filter(o => o.kind === 'window').length >= 2);
 if (wIdx >= 0) {
  const winPos = p.input.fixed[wIdx].findIndex(o => o.kind === 'window');
  p.input.fixed[wIdx].splice(winPos, 1);
  const res = judge(state, p);
  assert.equal(typeof res.ok, 'boolean');
  if (res.ok) {
   assert.equal(res.strict, false);
   assert.ok(res.strictReason.length > 0);
  } else {
   assert.ok(res.reason.length > 0);
  }
 }
});

test('early returns empty on base and every early refusal is also refused by full judge', () => {
 const items = loadTrainItems(2);
 const actions = [
  {dw: 0, up: 0, scope: 0, theme: -1, material: 'keep'},
  {dw: 0, up: 0, scope: 0, theme: 7, material: 'brick'},
  {dw: 10, up: 0, scope: 0, theme: -1, material: 'keep'},
  {dw: 0, up: 10, scope: 0, theme: -1, material: 'keep'},
  {dw: 30, up: 20, scope: 0, theme: 33, material: 'brick'},
  {dw: 10, up: 10, scope: 1, theme: 3, material: 'plaster'},
 ];
 let refusals = 0;
 for (const item of items) {
  const state = openHouse(item);
  assert.equal(early(state, structuredClone(state.ctx.project)), '');
  for (const action of actions) {
   const p = gf9ProjectFor(state, action);
   const reason = early(state, p);
   assert.equal(typeof reason, 'string');
   if (reason) {
    refusals++;
    const full = judge(state, p);
    assert.equal(full.ok, false, `early rejected (${reason}) but judge accepted`);
   }
  }
 }
 // Also test a clearly invalid door edit.
 const state0 = openHouse(items[0]);
 const badDoor = structuredClone(state0.ctx.project);
 badDoor.input.fixed.find(xs => xs.some(o => o.kind === 'entry')).find(o => o.kind === 'entry').u += 0.1;
 assert.ok(early(state0, badDoor).length > 0);
 assert.equal(judge(state0, badDoor).ok, false);
 assert.ok(refusals >= 0);
});
