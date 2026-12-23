import assert from 'node:assert/strict';
import test from 'node:test';
import {catalogue, expand} from '../tools/hybrid/gf823/catalogue.mjs';

function makeProjectAndHouse() {
 // 3 existing window sizes: (1.0, 1.2), (1.2, 1.2), (1.4, 1.2)
 // Wall 0 has living window width 1.0 (size #1)
 // Wall 1 has bedroom window width 1.0 (size #1) -> auxiliary group!
 // Wall 2 has kitchen window width 1.2 (size #2) and bath window width 1.4 (size #3)
 const fixed = [
  [{kind: 'window', u: 2.0, b: 0.9, t: 2.1, width: 1.0, panes: 1}],
  [{kind: 'window', u: 2.0, b: 0.9, t: 2.1, width: 1.0, panes: 1}],
  [
   {kind: 'window', u: 2.0, b: 0.9, t: 2.1, width: 1.2, panes: 1},
   {kind: 'window', u: 5.0, b: 0.9, t: 2.1, width: 1.4, panes: 1},
  ],
 ];
 const rooms = [
  {wall: 0, floor: 1, from: 0, to: 4, use: 'living'},
  {wall: 1, floor: 1, from: 0, to: 4, use: 'bedroom'},
  {wall: 2, floor: 1, from: 0, to: 4, use: 'kitchen'},
  {wall: 2, floor: 1, from: 4, to: 8, use: 'bath'},
 ];
 const project = {input: {level: 3, floors: 1, rooms, fixed}};
 const h = {
  c: {level: 3, floors: 1},
  r: {axisTolerance: 0.15},
  walls: [
   {index: 0, length: 4, top: [[0, 3], [4, 3]], openings: structuredClone(fixed[0])},
   {index: 1, length: 4, top: [[0, 3], [4, 3]], openings: structuredClone(fixed[1])},
   {index: 2, length: 8, top: [[0, 3], [8, 3]], openings: structuredClone(fixed[2])},
  ],
 };
 return {project, h};
}

test('expand widens unique windows by +10 cm without mutation, preserving axes and heights', () => {
 const {project} = makeProjectAndHouse();
 const snap = structuredClone(project);
 const next = expand(project, [
  [0, 0],
  [0, 0], // duplicate must not double-widen
  [1, 0],
 ]);
 assert.deepEqual(project, snap);
 assert.equal(next.input.fixed[0][0].width, 1.1);
 assert.equal(next.input.fixed[0][0].u, 2.0);
 assert.equal(next.input.fixed[0][0].b, 0.9);
 assert.equal(next.input.fixed[0][0].t, 2.1);
 assert.equal(next.input.fixed[1][0].width, 1.1);
 assert.equal(next.input.fixed[2][0].width, 1.2);

 project.input.fixed[0].push({kind: 'entry', u: 3.5, b: 0, t: 2.1, width: 0.9});
 assert.throws(() => expand(project, [[0, 1]]));
});

test('catalogue allows widening only after matching another wall group and blocks size/grid violations', () => {
 const {project, h} = makeProjectAndHouse();
 const res = catalogue(project, h);
 // 3 auxiliary groups: (1, 1.0), (2, 1.2), (2, 1.4) => 2^3 = 8 combinations
 assert.equal(res.total, 8);
 // Without changing wall 1's 1.0 window, house has 4 sizes (1.0, 1.1, 1.2, 1.4) -> blocked
 assert.ok((res.blocked['Неверное число типоразмеров'] ?? 0) >= 1);
 // Every valid variant must include [1, 0] (the other wall's 1.0 group)
 assert.ok(res.variants.length >= 1);
 for (const v of res.variants) {
  assert.ok(v.changes.some(([w, i]) => w === 0 && i === 0));
  assert.ok(v.changes.some(([w, i]) => w === 1 && i === 0));
 }
 // Variants sorted by extra ascending
 for (let i = 1; i < res.variants.length; i++) {
  assert.ok(res.variants[i].extra >= res.variants[i - 1].extra);
 }
 // Smallest valid variant changes only [0,0] and [1,0] (extra=1)
 assert.deepEqual(res.variants[0], {
  changes: [
   [0, 0],
   [1, 0],
  ],
  extra: 1,
 });
});

test('catalogue blocks symmetry/width mismatch when single living window widens on same wall', () => {
 const fixed = [
  [
   {kind: 'window', u: 1.5, b: 0.9, t: 2.1, width: 1.0, panes: 1},
   {kind: 'window', u: 4.5, b: 0.9, t: 2.1, width: 1.0, panes: 1},
  ],
 ];
 const rooms = [
  {wall: 0, floor: 1, from: 0, to: 3, use: 'living'},
  {wall: 0, floor: 1, from: 3, to: 6, use: 'bedroom'},
 ];
 const project = {input: {level: 3, floors: 1, rooms, fixed}};
 const h = {
  c: {level: 3, floors: 1},
  r: {axisTolerance: 0.15},
  walls: [{index: 0, length: 6, top: [[0, 3], [6, 3]], openings: structuredClone(fixed[0])}],
 };
 const res = catalogue(project, h);
 // Both windows on wall 0 share width 1.0, so they are grouped together -> 1 mandatory group, 0 auxiliary
 assert.equal(res.total, 1);
 assert.equal(res.variants.length, 1);
 assert.deepEqual(res.variants[0], {
  changes: [
   [0, 0],
   [0, 1],
  ],
  extra: 1,
 });
});
