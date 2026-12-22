import assert from 'node:assert/strict';
import test from 'node:test';
import {checkShutters} from '../tools/hybrid/gf822/shutters.mjs';

function makeBox(id, wall, opening, x0, x1, y0, y1) {
 return {
  id,
  wall,
  opening,
  points: [
   [x0, y0],
   [x1, y0],
   [x1, y1],
   [x0, y1],
  ],
 };
}

function makeFixture({
 partsMid = [],
 partsH = [],
 logH = [],
 area = 20,
 mirror = [[0, 1]],
} = {}) {
 const wall = {
  index: 0,
  length: 10,
  openings: [
   {kind: 'entry', u: 5, width: 1, b: 0, t: 2.1},
   {kind: 'window', u: 2, width: 1, b: 0.9, t: 2.1},
   {kind: 'window', u: 8, width: 1, b: 0.9, t: 2.1},
  ],
 };
 const state = {
  wall: 0,
  nodes: [
   {index: 1, u: 2, width: 1},
   {index: 2, u: 8, width: 1},
  ],
  edges: {mirror, axis: [], neighbour: []},
 };
 const makeDoc = (parts, log = []) => ({
  walls: [wall],
  planes: [{id: 0}],
  c: {material: 'plaster'},
  colors: {main: '#d8d0c8', trim: '#202020'},
  decor: {parts, log, rooftop: null},
  metrics: {
   finishes: {
    walls: [
     {
      zones: [],
      visible: {
       area,
       main: area,
       borders: [
        {main: 5, parts: []},
        {main: 4, parts: []},
        {main: 4, parts: []},
       ],
      },
     },
    ],
    zones: [],
   },
  },
 });
 return {state, mid: makeDoc(partsMid), h: makeDoc(partsH, logH)};
}

test('checkShutters with code=0 measures existing shutters on wall', () => {
 const existing = [makeBox(45, 0, 1, 1.5, 2.5, 0.9, 2.1)];
 const {state, mid, h} = makeFixture({partsMid: existing, partsH: existing, area: 12});
 const res = checkShutters(state, mid, h, {code: 0, scale: 1, fold: false});
 assert.equal(res.ok, true);
 assert.equal(res.shutters, 50);
 assert.deepEqual(res.selected, [1]);
 assert.ok(Math.abs(res.area - 1.2 / 12) < 1e-6);
});

test('checkShutters accepts valid centered symmetric shutters under area cap', () => {
 const added = [
  makeBox(45, 0, 1, 1.25, 1.5, 0.9, 2.1),
  makeBox(45, 0, 1, 2.5, 2.75, 0.9, 2.1),
  makeBox(45, 0, 2, 7.25, 7.5, 0.9, 2.1),
  makeBox(45, 0, 2, 8.5, 8.75, 0.9, 2.1),
 ];
 const {state, mid, h} = makeFixture({partsMid: [], partsH: added, area: 20});
 const res = checkShutters(state, mid, h, {code: 45, scale: 1, fold: false});
 assert.equal(res.ok, true);
 assert.equal(res.shutters, 100);
 assert.deepEqual(res.selected, [1, 2]);
 assert.ok(Math.abs(res.area - 1.2 / 20) < 1e-6);
});

test('checkShutters rejects missing, mutated, off-axis, asymmetric, and oversized shutters', () => {
 // Missing new parts
 {
  const {state, mid, h} = makeFixture({
   logH: [{id: 45, wall: 0, reason: 'Недостаточная ширина простенка'}],
  });
  const res = checkShutters(state, mid, h, {code: 45, scale: 1, fold: false});
  assert.equal(res.ok, false);
  assert.match(res.reason, /простен/i);
 }
 // Mutated existing part
 {
  const {state, mid, h} = makeFixture({
   partsMid: [makeBox(37, 0, 1, 1.4, 2.6, 0.8, 2.2)],
   partsH: [makeBox(45, 0, 1, 1.2, 2.8, 0.9, 2.1)],
  });
  const res = checkShutters(state, mid, h, {code: 45, scale: 1, fold: false});
  assert.equal(res.ok, false);
  assert.match(res.reason, /прежн/i);
 }
 // Changed walls
 {
  const {state, mid, h} = makeFixture({
   partsH: [makeBox(45, 0, 1, 1.2, 2.8, 0.9, 2.1), makeBox(45, 0, 2, 7.2, 8.8, 0.9, 2.1)],
  });
  h.walls = [{...h.walls[0], length: 10.5}];
  const res = checkShutters(state, mid, h, {code: 45, scale: 1, fold: false});
  assert.equal(res.ok, false);
  assert.match(res.reason, /стен/i);
 }
 // Off-axis shutter
 {
  const {state, mid, h} = makeFixture({
   partsH: [
    makeBox(45, 0, 1, 1.4, 2.8, 0.9, 2.1),
    makeBox(45, 0, 2, 7.2, 8.8, 0.9, 2.1),
   ],
  });
  const res = checkShutters(state, mid, h, {code: 45, scale: 1, fold: false});
  assert.equal(res.ok, false);
  assert.match(res.reason, /оси/i);
 }
 // Broken mirror symmetry
 {
  const {state, mid, h} = makeFixture({
   partsH: [makeBox(45, 0, 1, 1.2, 2.8, 0.9, 2.1)],
  });
  const res = checkShutters(state, mid, h, {code: 45, scale: 1, fold: false});
  assert.equal(res.ok, false);
  assert.match(res.reason, /симметр/i);
 }
 // Exceeds 0.25 area cap
 {
  const {state, mid, h} = makeFixture({
   partsH: [makeBox(45, 0, 1, 1.2, 2.8, 0.9, 2.1), makeBox(45, 0, 2, 7.2, 8.8, 0.9, 2.1)],
   area: 10,
  });
  const res = checkShutters(state, mid, h, {code: 45, scale: 1, fold: false});
  assert.equal(res.ok, false);
  assert.match(res.reason, /четверт/i);
 }
});
