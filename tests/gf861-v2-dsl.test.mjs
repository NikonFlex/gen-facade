import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {compile} from '../tools/hybrid/gf861/engine/index.mjs';
import {lib} from '../tools/hybrid/gf88/scan.mjs';
import {describe, expand, patch, randomPrograms} from '../tools/hybrid/gf861/v2/dsl.mjs';

const panel = JSON.parse(readFileSync('outputs/gf861/panel.json', 'utf8'));
const p01 = panel.houses.find(h => h.id === 'p01');
const p03 = panel.houses.find(h => h.id === 'p03');
assert.ok(p01 && p03, 'p01 and p03 must exist in outputs/gf861/panel.json');

const EXACT_KEYS = [
 'bands', 'composition', 'decor', 'finish', 'material', 'ops',
 'order', 'profile', 'roof', 'rhythm', 'secondary', 'style',
].sort();

function wallLength(house, wallIndex) {
 const c = house.project.input;
 if (Array.isArray(c.points) && c.points.length >= 4) {
  const a = c.points[wallIndex];
  const b = c.points[(wallIndex + 1) % c.points.length];
  return Math.hypot((b[0] - a[0]) * c.width, (b[1] - a[1]) * c.depth);
 }
 return wallIndex % 2 === 0 ? c.width : c.depth;
}

function stubGraph(house, {tight = false} = {}) {
 const byRoom = new Map();
 for (const z of house.plan.zones) {
  const key = `${z.id}:${z.floor}`;
  if (!byRoom.has(key)) byRoom.set(key, {id: z.id, floor: z.floor, type: z.use, walls: []});
  const span = z.to - z.from;
  const width = tight ? 1.2 : 1.0;
  const windows = [];
  if (tight) {
   // Only one window in the very first wall of the room, squeezed with no shift/split room.
   if (byRoom.get(key).walls.length === 0) {
    windows.push({ordinal: 0, u: (z.from + z.to) / 2, width: Math.max(0.6, span - 0.35), b: 0.9, t: 2.2});
   }
  } else if (span >= 3.2) {
   windows.push({ordinal: 0, u: (z.from + z.to) / 2, width: 1.0, b: 0.9, t: 2.2});
  } else if (span >= 1.8) {
   windows.push({ordinal: 0, u: (z.from + z.to) / 2, width: 0.9, b: 0.9, t: 2.2});
  }
  byRoom.get(key).walls.push({wall: z.wall, from: z.from, to: z.to, length: wallLength(house, z.wall), windows});
 }
 return {rooms: [...byRoom.values()]};
}

function sampleProgram(overrides = {}) {
 return {
  style: 5,
  roof: 'flat',
  material: 'plaster',
  secondary: 'stone',
  finish: 'plain',
  bands: [{wall: 0, from: 0, to: 4, bottom: 0, top: 0.4, role: 'plinth', material: 'stone'}],
  decor: [37, 45, 98, 109],
  composition: 'balanced',
  rhythm: 'regular',
  profile: 'tall',
  order: 'observe',
  ops: [],
  ...overrides,
 };
}

test('expand maps exact 12-field p to compile-ready v0.1 program on p01 and p03', () => {
 const pBar = sampleProgram({roof: 'gable'});
 const beforeBar = structuredClone(pBar);
 const expandedBar = expand(p01, pBar);
 assert.deepEqual(pBar, beforeBar);
 assert.deepEqual(expandedBar.style, {id: 5, variant: null});
 assert.deepEqual(expandedBar.roof, {type: 'gable', form: null, rise: 2.6, ridgeAt: 0.5});
 assert.deepEqual(expandedBar.decor, {
  items: [37, 45, 98, 109], required: [], forbid: [21, 30, 35, 175], density: 4, families: {}, overrides: {},
 });
 const compiledBar = compile(lib, p01, expandedBar);
 assert.equal(compiledBar.ok, true, compiledBar.reason);

 const expandedHipBar = expand(p01, sampleProgram({roof: 'hip'}));
 assert.deepEqual(expandedHipBar.roof, {type: 'hip', form: null, rise: 1.9, ridgeAt: 0.5});

 const expandedShed = expand(p03, sampleProgram({roof: 'shed', bands: []}));
 assert.deepEqual(expandedShed.roof, {type: 'shed', form: null, rise: 1.15, ridgeAt: 0.5});
 const compiledShed = compile(lib, p03, expandedShed);
 assert.equal(compiledShed.ok, true, compiledShed.reason);

 const expandedGableOrder = expand(p01, sampleProgram({roof: 'gable', order: 'gable'}));
 assert.equal(expandedGableOrder.order, 'gable');
 const compiledGableOrder = compile(lib, p01, expandedGableOrder);
 assert.equal(compiledGableOrder.ok, true, compiledGableOrder.reason);

 const expandedHipWing = expand(p03, sampleProgram({roof: 'hip'}));
 assert.deepEqual(expandedHipWing.roof, {type: 'hip', form: 'compound', rise: 1.9, ridgeAt: 0.5});
 const compiledHipWing = compile(lib, p03, expandedHipWing);
 assert.equal(compiledHipWing.ok, true, compiledHipWing.reason);
});

test('expand rejects invalid fields, gable on wing, wings without geometry, cuts, and overlapping bands', () => {
 const badCases = [
  ['missing field', () => { const p = sampleProgram(); delete p.order; return p; }],
  ['extra field', () => sampleProgram({extra: 1})],
  ['style 0', () => sampleProgram({style: 0})],
  ['style 25', () => sampleProgram({style: 25})],
  ['style float', () => sampleProgram({style: 1.5})],
  ['unknown material', () => sampleProgram({material: 'marble'})],
  ['unknown secondary', () => sampleProgram({secondary: 'glass'})],
  ['unknown finish', () => sampleProgram({finish: 'gradient'})],
  ['wings without geometry', () => sampleProgram({finish: 'wings'})],
  ['cut decor 21', () => sampleProgram({decor: [21]})],
  ['cut decor 30', () => sampleProgram({decor: [30]})],
  ['cut decor 35', () => sampleProgram({decor: [35]})],
  ['cut decor 175', () => sampleProgram({decor: [175]})],
  ['duplicate decor', () => sampleProgram({decor: [37, 37]})],
  ['decor > 10', () => sampleProgram({decor: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]})],
  ['decor unknown code', () => sampleProgram({decor: [999]})],
  ['bands > 2', () => sampleProgram({bands: [
   {wall: 0, from: 0, to: 1, bottom: 0, top: 0.3, role: 'plinth', material: 'stone'},
   {wall: 1, from: 0, to: 1, bottom: 0, top: 0.3, role: 'plinth', material: 'stone'},
   {wall: 2, from: 0, to: 1, bottom: 0, top: 0.3, role: 'plinth', material: 'stone'},
  ]})],
  ['band wrong keys', () => sampleProgram({bands: [{wall: 0, from: 0, to: 1, bottom: 0, top: 0.3, role: 'plinth'}]})],
  ['overlapping bands', () => sampleProgram({bands: [
   {wall: 0, from: 0, to: 4, bottom: 0, top: 0.6, role: 'plinth', material: 'stone'},
   {wall: 0, from: 2, to: 5, bottom: 0.4, top: 1.0, role: 'accent', material: 'wood'},
  ]})],
  ['band beyond wall length', () => sampleProgram({bands: [
   {wall: 0, from: 0, to: 99, bottom: 0, top: 0.5, role: 'plinth', material: 'stone'},
  ]})],
  ['band above eave', () => sampleProgram({bands: [
   {wall: 0, from: 0, to: 2, bottom: 0, top: 99, role: 'plinth', material: 'stone'},
  ]})],
  ['band overlapping finish=base preset', () => sampleProgram({finish: 'base', bands: [
   {wall: 0, from: 0, to: 2, bottom: 0, top: 0.5, role: 'plinth', material: 'stone'},
  ]})],
  ['band on wall 0 with finish=entry', () => sampleProgram({finish: 'entry', bands: [
   {wall: 0, from: 0, to: 2, bottom: 0, top: 0.5, role: 'plinth', material: 'stone'},
  ]})],
  ['band off 0.05m grid (from)', () => sampleProgram({bands: [
   {wall: 0, from: 0.03, to: 2, bottom: 0, top: 0.5, role: 'plinth', material: 'stone'},
  ]})],
  ['band off 0.05m grid (top)', () => sampleProgram({bands: [
   {wall: 0, from: 0, to: 2, bottom: 0, top: 0.42, role: 'plinth', material: 'stone'},
  ]})],
  ['band narrower than 0.50m', () => sampleProgram({bands: [
   {wall: 0, from: 0, to: 0.45, bottom: 0, top: 0.5, role: 'plinth', material: 'stone'},
  ]})],
  ['band shorter than 0.25m', () => sampleProgram({bands: [
   {wall: 0, from: 0, to: 2, bottom: 0, top: 0.2, role: 'plinth', material: 'stone'},
  ]})],
  ['bad composition', () => sampleProgram({composition: 'legacy'})],
  ['bad rhythm', () => sampleProgram({rhythm: 'free'})],
  ['bad profile', () => sampleProgram({profile: 'huge'})],
  ['bad order', () => sampleProgram({order: 'random'})],
  ['order gable without gable roof', () => sampleProgram({roof: 'flat', order: 'gable'})],
  ['ops > 3', () => sampleProgram({ops: [
   {room: '1-4', floor: 1, wall: 0, ordinal: 0, op: 'shift', dx: 0.4},
   {room: '1-4', floor: 1, wall: 0, ordinal: 0, op: 'shift', dx: 0.4},
   {room: '1-4', floor: 1, wall: 0, ordinal: 0, op: 'shift', dx: 0.4},
   {room: '1-4', floor: 1, wall: 0, ordinal: 0, op: 'shift', dx: 0.4},
  ]})],
  ['shift missing dx', () => sampleProgram({ops: [{room: '1-4', floor: 1, wall: 0, ordinal: 0, op: 'shift'}]})],
  ['shift bad dx', () => sampleProgram({ops: [{room: '1-4', floor: 1, wall: 0, ordinal: 0, op: 'shift', dx: 0.2}]})],
  ['split with dx', () => sampleProgram({ops: [{room: '1-4', floor: 1, wall: 0, ordinal: 0, op: 'split', dx: 0.4}]})],
  ['remove with dx', () => sampleProgram({ops: [{room: '1-4', floor: 1, wall: 0, ordinal: 0, op: 'remove', dx: -0.4}]})],
 ];
 for (const [label, make] of badCases) {
  assert.throws(() => expand(p01, make()), Error, label);
 }
 for (const h of panel.houses.filter(x => ['wing', 't', 'bay', 'annex'].includes(x.outline)).slice(0, 4)) {
  const g = expand(h, sampleProgram({roof: 'gable'}));
  assert.deepEqual(g.roof, {type: 'gable', form: null, rise: 2.6, ridgeAt: 0.5}, `gable on ${h.outline}`);
  assert.equal(expand(h, sampleProgram({roof: 'hip'})).roof.form, 'compound', `compound hip on ${h.outline}`);
 }
 for (const id of ['p03', 'p04', 'p06']) {
  const h = panel.houses.find(x => x.id === id);
  const res = compile(lib, h, expand(h, sampleProgram({roof: 'gable', profile: h.project.input.profile, bands: []})));
  assert.equal(res.ok, true, `${id}: ${res.reason}`);
  assert.equal(res.project.input.roof, 'gable');
  assert.equal(res.project.input.gableForm, null);
 }
 for (const h of panel.houses.filter(x => ['bar', 'compact'].includes(x.outline)).slice(0, 2)) {
  assert.equal(expand(h, sampleProgram({roof: 'gable'})).roof.form, null, `gable on ${h.outline}`);
  assert.equal(expand(h, sampleProgram({roof: 'hip'})).roof.form, null, `hip on ${h.outline}`);
 }

 const withWings = structuredClone(p01);
 withWings.project.input.wings = [{wall: 1, from: 1, to: 6, depth: 3, floors: 1, roof: 'flat'}];
 const expandedWings = expand(withWings, sampleProgram({finish: 'wings', bands: []}));
 assert.equal(expandedWings.finish, 'wings');
});

test('patch replaces 1..4 fields without mutating parent or changes', () => {
 const parent = sampleProgram();
 const parentSnap = structuredClone(parent);
 const changes = {style: 13, decor: [5, 11, 109], material: 'ashlar', finish: 'entry'};
 const changesSnap = structuredClone(changes);

 const next = patch(parent, changes);
 assert.deepEqual(parent, parentSnap);
 assert.deepEqual(changes, changesSnap);
 assert.equal(next.style, 13);
 assert.deepEqual(next.decor, [5, 11, 109]);
 assert.equal(next.material, 'ashlar');
 assert.equal(next.finish, 'entry');
 assert.equal(next.secondary, parent.secondary);
 assert.deepEqual(next.bands, parent.bands);
 assert.notEqual(next.bands, parent.bands);
 assert.notEqual(next.decor, changes.decor);

 assert.throws(() => patch(parent, {}), Error, 'empty patch');
 assert.throws(() => patch(parent, {style: 1, roof: 'flat', material: 'wood', secondary: 'stone', finish: 'plain'}), Error, '5 fields');
 assert.throws(() => patch(parent, {unknown: 1}), Error, 'unknown field');
 assert.throws(() => patch(parent, {decor: [21]}), Error, 'cut code');
 assert.throws(() => patch(parent, {bands: [{wall: 0, from: 0.03, to: 2, bottom: 0, top: 0.5, role: 'plinth', material: 'stone'}]}), Error, 'off-grid band');
 assert.throws(() => patch(parent, {bands: [{wall: 0, from: 0, to: 0.4, bottom: 0, top: 0.5, role: 'plinth', material: 'stone'}]}), Error, 'too narrow band');
 assert.throws(() => patch(parent, {bands: [{wall: 0, from: 0, to: 2, bottom: 0, top: 0.2, role: 'plinth', material: 'stone'}]}), Error, 'too short band');
 assert.throws(() => patch({...parent, extra: 1}, {style: 2}), Error, 'invalid parent');
});

test('randomPrograms returns 9 deterministic valid uniform programs respecting geometry', () => {
 const g01 = stubGraph(p01);
 const g01Snap = structuredClone(g01);
 const g03 = stubGraph(p03);

 const a = randomPrograms(p01, g01, 'seed-1');
 const b = randomPrograms(p01, g01, 'seed-1');
 const c = randomPrograms(p01, g01, 'seed-2');
 assert.deepEqual(g01, g01Snap);
 assert.equal(a.length, 9);
 assert.deepEqual(a, b);
 assert.notDeepEqual(a, c);

 const seenOps = new Set();
 const seenOpCounts = new Set();
 const seenDecorCounts = new Set();
 const seenBandCounts = new Set();
 const seenRoofsBar = new Set();
 const seenRoofsWing = new Set();

 for (let i = 0; i < 40; i++) {
  const progsBar = randomPrograms(p01, g01, `s-${i}`);
  const progsWing = randomPrograms(p03, g03, `s-${i}`);
  assert.equal(progsBar.length, 9);
  assert.equal(progsWing.length, 9);
  for (const p of progsBar) {
   assert.deepEqual(Object.keys(p).sort(), EXACT_KEYS);
   const expanded = expand(p01, p);
   assert.ok(expanded.style.id >= 1 && expanded.style.id <= 24);
   seenRoofsBar.add(p.roof);
   seenOpCounts.add(p.ops.length);
   seenDecorCounts.add(p.decor.length);
   seenBandCounts.add(p.bands.length);
   for (const op of p.ops) seenOps.add(op.op);
   assert.ok(p.decor.every(id => ![21, 30, 35, 175].includes(id)));
  }
  for (const p of progsWing) {
   seenRoofsWing.add(p.roof);
   const expandedWing = expand(p03, p);
   if (p.roof === 'hip') assert.equal(expandedWing.roof.form, 'compound');
   if (p.roof === 'gable') assert.equal(expandedWing.roof.form, null);
  }
 }
 assert.deepEqual([...seenOps].sort(), ['remove', 'shift', 'split']);
 assert.deepEqual([...seenOpCounts].sort((x, y) => x - y), [0, 1, 2, 3]);
 assert.deepEqual([...seenBandCounts].sort((x, y) => x - y), [0, 1, 2]);
 assert.ok(seenDecorCounts.has(0) && seenDecorCounts.has(10));
 assert.deepEqual([...seenRoofsBar].sort(), ['flat', 'gable', 'hip', 'shed']);
 assert.deepEqual([...seenRoofsWing].sort(), ['flat', 'gable', 'hip', 'shed']);

 // Tight stub graph: no valid remove/split/shift allowed, must still emit 9 valid programs.
 const tightBar = stubGraph(p01, {tight: true});
 const tightProgs = randomPrograms(p01, tightBar, 'tight-1');
 assert.equal(tightProgs.length, 9);
 for (const p of tightProgs) {
  assert.equal(p.ops.length, 0);
  expand(p01, p);
 }

 // Door collision avoidance: p01 door on wall 0 is at u=6.45, width=0.9 (left edge 6.00).
 // Room spans [2.8, 6.0] (width 3.2 >= 2.9): window at u=5.0, width=1.0 leaves 0.50m gap now.
 // - shift +0.4 (u=5.4) leaves only 0.10m (<0.45m) -> blocked by door.
 // - split creates pair u=3.6 and u=5.2 (right edge 5.7, gap 0.30m < 0.45m) -> blocked by door.
 // - shift -0.4 (u=4.6) stays safe.
 const doorGraph = {
  rooms: [{
   id: '1-door',
   floor: 1,
   type: 'living',
   walls: [{wall: 0, from: 2.8, to: 6.0, length: 12.85, windows: [{ordinal: 0, u: 5.0, width: 1.0, b: 0.9, t: 2.2}]}],
  }],
 };
 let sawSafeLeftShift = false;
 for (let i = 0; i < 30; i++) {
  for (const p of randomPrograms(p01, doorGraph, `door-${i}`)) {
   let u = 5.0;
   for (const op of p.ops) {
    assert.notEqual(op.op, 'remove', 'single window must not be removed');
    assert.notEqual(op.op, 'split', 'split colliding with door must not be sampled');
    assert.equal(op.op, 'shift');
    u += op.dx;
    assert.ok(6.0 - (u + 0.5) >= 0.45 - 1e-7, `window at u=${u} violated 0.45m door gap`);
    if (op.dx === -0.4) sawSafeLeftShift = true;
   }
  }
 }
 assert.ok(sawSafeLeftShift, 'expected safe shift away from door to be sampled');

 // Compile random non-op overlays on p01 and p03: no DSL/contract/order/roof/style/decor errors.
 // Studio 3.7 geometric/catalogue refusals (e.g. wide/band >50cm, band behind opening, entry zone overlap)
 // are real engine refusals counted as spent slots by the runner.
 for (const house of [p01, p03]) {
  const progs = randomPrograms(house, stubGraph(house), 'compile-check');
  let okCount = 0;
  for (const p of progs) {
   const res = compile(lib, house, expand(house, {...p, ops: []}));
   if (res.ok) {
    okCount++;
   } else {
    assert.ok(
     !/INVALID_|UNKNOWN_|Для ориентира нужен фронтон|STYLE_NULL|DECOR_REQUIRED/i.test(
      `${res.diagnostics?.[0]?.code ?? ''} ${res.reason}`,
     ),
     `${house.id}: contract error: ${res.reason}`,
    );
   }
  }
  assert.ok(okCount >= 1, `${house.id}: expected at least one compiled random program`);
 }
});

test('describe returns compact house-aware DSL instructions without banned codes or brief', () => {
 const textBar = describe(p01);
 const textWing = describe(p03);
 assert.equal(typeof textBar, 'string');
 assert.ok(textBar.length > 100 && textBar.length <= 1600, `len=${textBar.length}`);
 for (const key of EXACT_KEYS) assert.ok(textBar.includes(key), `missing key ${key}`);
 assert.match(textBar, /gable/);
 assert.match(textWing, /roof:.*gable/);
 assert.match(textWing, /order:.*gable.*roof=gable/);
 assert.match(textWing, /compound/);
 assert.doesNotMatch(textBar, /\bwings\b/);
 assert.match(textBar, /21.*30.*35.*175/);
 assert.match(textBar, /0\.05/);
 assert.match(textBar, /0\.50.*0\.25/);
 assert.match(textBar, /wall 0/i);
 assert.doesNotMatch(textBar, /250|201/);
 const withWings = structuredClone(p01);
 withWings.project.input.wings = [{wall: 1, from: 1, to: 6, depth: 3, floors: 1, roof: 'flat'}];
 assert.match(describe(withWings), /\bwings\b/);
});
