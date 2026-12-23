import assert from 'node:assert/strict';
import test from 'node:test';
import {auditHouse, sizeKey, summarizeSplit} from '../tools/hybrid/gf91/structure.mjs';

function makeProject(windows, level = 3.0) {
 const rooms = [];
 const fixed = [];
 for (const [w, wall] of windows.entries()) {
  fixed.push(wall.map(win => ({
   kind: 'window',
   u: win.u,
   width: win.width,
   b: win.b,
   t: win.t,
  })));
  for (const win of wall) {
   rooms.push({
    id: `r-${w}-${win.u}`,
    wall: w,
    floor: 1,
    from: win.u - win.width / 2 - 0.5,
    to: win.u + win.width / 2 + 0.5,
    use: win.use,
   });
  }
 }
 return {input: {level, rooms, fixed}};
}

test('positive synthetic: house with 2 original window sizes allows proper subsets through checkGrid', () => {
 // Two original sizes: living 1.2x1.5 (24/30) and other 0.9x1.5 (18/30).
 // Modifying a proper subset of living windows creates only a 3rd size, so checkGrid passes.
 const project = makeProject([
  [
   {u: 1.5, width: 1.2, b: 0.9, t: 2.4, use: 'living'},
   {u: 4.0, width: 1.2, b: 0.9, t: 2.4, use: 'living'},
  ],
  [
   {u: 1.5, width: 0.9, b: 0.9, t: 2.4, use: 'bed'},
  ],
 ]);
 const res = auditHouse(project);
 assert.equal(res.livingCount, 2);
 assert.equal(res.livingWalls, 1);
 assert.equal(res.structural, false);
 // 2^2 - 2 = 2 proper subsets × 5 increments = 10
 assert.equal(res.proper.checked, 10);
 assert.equal(res.proper.over3, 0);
 assert.equal(res.proper.gridPass, 10);
 assert.equal(res.full.checked, 5);
 assert.equal(res.full.gridPass, 5);
});

test('structural limit: 3 disjoint sizes (1 living + 2 other) reject every proper subset', () => {
 // 3 original sizes: living 1.2x1.5, bed 0.9x1.5, bath 0.6x0.9.
 const project = makeProject([
  [
   {u: 1.5, width: 1.2, b: 0.9, t: 2.4, use: 'living'},
   {u: 4.0, width: 1.2, b: 0.9, t: 2.4, use: 'living'},
  ],
  [
   {u: 1.5, width: 0.9, b: 0.9, t: 2.4, use: 'bed'},
   {u: 4.0, width: 0.6, b: 1.5, t: 2.4, use: 'bath'},
  ],
 ]);
 const res = auditHouse(project);
 assert.equal(res.livingCount, 2);
 assert.equal(res.livingWalls, 1);
 assert.equal(res.structural, true);
 assert.equal(res.proper.checked, 10);
 assert.equal(res.proper.over3, 10);
 assert.equal(res.proper.gridPass, 0);
 assert.equal(res.proper.sizeErrors, 10);
 assert.equal(res.full.checked, 5);
 assert.equal(res.full.gridPass, 5);
});

test('sizeKey uses 5 cm grid units and summarizeSplit aggregates counts cleanly', () => {
 assert.equal(sizeKey({width: 1.2, b: 0.9, t: 2.4}), '24/30');
 const p1 = makeProject([
  [
   {u: 1.5, width: 1.2, b: 0.9, t: 2.4, use: 'living'},
  ],
  [
   {u: 1.5, width: 1.2, b: 0.9, t: 2.4, use: 'living'},
   {u: 4.0, width: 0.9, b: 0.9, t: 2.4, use: 'bed'},
  ],
 ]);
 const summary = summarizeSplit([p1]);
 assert.equal(summary.houses, 1);
 assert.equal(summary.livingWallsGe2, 1);
 assert.equal(summary.properSubsets.checked, 10);
 assert.equal(summary.properSubsets.gridPass, 10);
 assert.equal(summary.fullGroup.checked, 5);
 assert.equal(summary.fullGroup.gridPass, 5);
});
