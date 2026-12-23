import assert from 'node:assert/strict';
import test from 'node:test';
import {checkShutters, shutterGaps} from '../tools/hybrid/gf10/shutters.mjs';

function makeHouse(walls, parts, level = 3.0) {
 return {c: {level}, walls, decor: {parts}};
}

const shutterPart = (wall, opening, uMin, uMax) => ({
 id: 47,
 wall,
 opening,
 points: [[uMin, 1], [uMax, 1], [uMax, 2], [uMin, 2]],
});

test('shutterGaps computes minimum edge gap across all parts of each shutter', () => {
 const h = makeHouse(
  [{length: 6, openings: [{u: 1.5, width: 1.2, b: 0.9, t: 2.4}]}],
  [
   shutterPart(0, 0, 0.25, 0.8),
   shutterPart(0, 0, 0.12, 0.8),
   {id: 41, wall: 0, opening: 0, points: [[0.01, 1]]},
  ],
 );
 const gaps = shutterGaps(h);
 assert.equal(gaps.size, 1);
 const [val] = [...gaps.values()];
 assert.ok(Math.abs(val - 0.12) < 1e-9);
});

test('checkShutters rejects new or re-indexed shutter under 0.15m with no matching base shutter', () => {
 const before = makeHouse(
  [{length: 6, openings: [{u: 2.0, width: 1.2, b: 0.9, t: 2.4}]}],
  [shutterPart(0, 0, 0.4, 0.8)],
 );
 // Same opening geometry re-indexed from 0 -> 1, now closer to wall edge (0.10m < 0.15m).
 const afterCloser = makeHouse(
  [{length: 6, openings: [{u: 0.5, width: 0.6, b: 0.9, t: 2.4}, {u: 2.0, width: 1.2, b: 0.9, t: 2.4}]}],
  [shutterPart(0, 1, 0.10, 0.8)],
 );
 assert.equal(checkShutters(before, afterCloser), false);

 // New shutter on a new opening with gap 0.12m < 0.15m.
 const afterNewBad = makeHouse(
  [{length: 6, openings: [{u: 2.0, width: 1.2, b: 0.9, t: 2.4}, {u: 5.0, width: 1.2, b: 0.9, t: 2.4}]}],
  [shutterPart(0, 0, 0.4, 0.8), shutterPart(0, 1, 5.2, 5.88)],
 );
 assert.equal(checkShutters(before, afterNewBad), false);
});

test('checkShutters allows re-indexed shutter when matching base shutter had same or worse gap, and allows >= 0.15m', () => {
 const before = makeHouse(
  [{length: 6, openings: [{u: 2.0, width: 1.2, b: 0.9, t: 2.4}]}],
  [shutterPart(0, 0, 0.10, 0.8)],
 );
 // Re-indexed 0 -> 1 with same opening geometry and same gap (0.10m).
 const afterSame = makeHouse(
  [{length: 6, openings: [{u: 4.0, width: 0.9, b: 0.9, t: 2.4}, {u: 2.0, width: 1.2, b: 0.9, t: 2.4}]}],
  [shutterPart(0, 1, 0.10, 0.8)],
 );
 assert.equal(checkShutters(before, afterSame), true);

 // Re-indexed 0 -> 1 with improved gap (0.12m >= 0.10m).
 const afterBetter = makeHouse(
  [{length: 6, openings: [{u: 4.0, width: 0.9, b: 0.9, t: 2.4}, {u: 2.0, width: 1.2, b: 0.9, t: 2.4}]}],
  [shutterPart(0, 1, 0.12, 0.8)],
 );
 assert.equal(checkShutters(before, afterBetter), true);

 // New opening with gap >= 0.15m.
 const afterNewOk = makeHouse(
  [{length: 6, openings: [{u: 2.0, width: 1.2, b: 0.9, t: 2.4}, {u: 5.0, width: 1.2, b: 0.9, t: 2.4}]}],
  [shutterPart(0, 0, 0.10, 0.8), shutterPart(0, 1, 5.2, 5.85)],
 );
 assert.equal(checkShutters(before, afterNewOk), true);
});
