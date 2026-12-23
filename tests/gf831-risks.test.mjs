import assert from 'node:assert/strict';
import test from 'node:test';
import {riskScore, risks} from '../tools/hybrid/gf831/risks.mjs';

function makeHouse() {
 const wall0 = {
  index: 0,
  length: 6.0,
  openings: [
   {kind: 'window', u: 1.5, b: 0.9, t: 2.1, width: 1.0},
   {kind: 'window', u: 4.0, b: 0.9, t: 2.1, width: 1.0},
  ],
 };
 return {
  c: {level: 3, floors: 1},
  r: {axisTolerance: 0.15},
  walls: [wall0],
  decor: {
   parts: [
    // Owned by opening 0 -> must be ignored for opening 0
    {
     id: 57,
     wall: 0,
     opening: 0,
     points: [
      [0.95, 0.9],
      [2.05, 0.9],
      [2.05, 2.1],
      [0.95, 2.1],
     ],
    },
    // Unrelated key decor 183 sitting to the left of opening 0 at x=[0.4, 0.92]
    {
     id: 183,
     wall: 0,
     points: [
      [0.4, 1.0],
      [0.92, 1.0],
      [0.92, 1.7],
      [0.4, 1.7],
     ],
    },
    // Non-overlapping vertically (at roof level y=[2.8, 3.0]) -> must not conflict
    {
     id: 128,
     wall: 0,
     points: [
      [0.9, 2.8],
      [2.1, 2.8],
      [2.1, 3.0],
      [0.9, 3.0],
     ],
    },
   ],
  },
 };
}

test('risks returns 7-14 finite gf31_ numbers with no booleans', () => {
 const h = makeHouse();
 const fixed = [structuredClone(h.walls[0].openings)];
 const r = risks(h, fixed);
 const keys = Object.keys(r);
 assert.ok(keys.length >= 7 && keys.length <= 14);
 for (const k of keys) {
  assert.match(k, /^gf31_/);
  assert.equal(typeof r[k], 'number');
  assert.equal(Number.isFinite(r[k]), true);
 }
 assert.equal(r.gf31_changed_count, 0);
 assert.equal(r.gf31_geom_delta, 0);
 assert.equal(r.gf31_decor_conflicts, 0);
 assert.equal(r.gf31_move_cm, 0);
});

test('risks detects decor conflict with 183, ignores own opening part and non-overlapping height', () => {
 const h = makeHouse();
 const clean = [structuredClone(h.walls[0].openings)];
 clean[0][1].width = 1.1; // away from 183, no conflict
 const conflict = [structuredClone(h.walls[0].openings)];
 conflict[0][0].width = 1.3; // left edge = 1.5 - 0.65 = 0.85 < 0.92 -> hits 183!
 const geomBad = [structuredClone(h.walls[0].openings)];
 geomBad[0][0].u = 0.6; // pushes close to wall corner 0

 const rClean = risks(h, clean);
 const rConflict = risks(h, conflict);
 const rGeomBad = risks(h, geomBad);

 assert.equal(rClean.gf31_decor_conflicts, 0);
 assert.equal(rConflict.gf31_decor_conflicts, 1);
 assert.equal(rConflict.gf31_key_decor_conflicts, 1);
 assert.ok(rConflict.gf31_min_decor_gap < 0);
 assert.ok(rGeomBad.gf31_shift_cm > 0);
 assert.ok(riskScore(rClean) < riskScore(rConflict));
 assert.ok(riskScore(rConflict) < riskScore(rGeomBad) || rGeomBad.gf31_geom_delta === 0);
});

test('riskScore prioritizes geometric violations over decor conflicts over movement', () => {
 const base = {
  gf31_geom_delta: 0,
  gf31_key_decor_conflicts: 0,
  gf31_decor_conflicts: 0,
  gf31_min_decor_gap: 1.0,
  gf31_move_cm: 10,
  gf31_shift_cm: 0,
  gf31_sill_lift_cm: 0,
 };
 const bigMove = {...base, gf31_move_cm: 200};
 const oneDecor = {...base, gf31_decor_conflicts: 1};
 const oneKeyDecor = {...base, gf31_decor_conflicts: 1, gf31_key_decor_conflicts: 1};
 const oneGeom = {...base, gf31_geom_delta: 1};

 assert.ok(riskScore(bigMove) < riskScore(oneDecor));
 assert.ok(riskScore(oneDecor) < riskScore(oneKeyDecor));
 assert.ok(riskScore(oneKeyDecor) < riskScore(oneGeom));
});
