import test from 'node:test';
import assert from 'node:assert/strict';
import {clearance, toWorldQuad} from '../tools/hybrid/gf84/clearance.mjs';

function makeWall(index, start, end, top = 3.3, ground = 0) {
 const length = Math.hypot(end[0] - start[0], end[1] - start[1]);
 return {
  index,
  start,
  end,
  length,
  ground: [ground, ground],
  top: [[0, top], [length, top]],
 };
}

function makePart(wall, id, l, r, low, high, z, depth) {
 return {
  wall,
  id,
  points: [[l, low], [r, low], [r, high], [l, high]],
  z,
  depth,
 };
}

test('toWorldQuad: точное обратное преобразование координат roof21', () => {
 const w = makeWall(0, [0, 0], [10, 0]);
 // tangent=(1,0), outward normal=(0,-1)
 const q = toWorldQuad(w, 2, 4, 0.66, 0.82);
 assert.deepEqual(q, [
  [2, -0.66],
  [4, -0.66],
  [4, -0.82],
  [2, -0.82],
 ]);
});

test('clearance: разрешает чистые оси и касание граней, ловит пересечение с чужой стеной и 128', () => {
 const w0 = makeWall(0, [0, 0], [10, 0]);
 const w1 = makeWall(1, [10, 0], [10, 10]);
 const w2 = makeWall(2, [10, 10], [0, 10]);
 const w3 = makeWall(3, [0, 10], [0, 0]);

 // Clean vent on wall 0 away from corners
 const clean = {
  walls: [w0, w1, w2, w3],
  decor: {
   parts: [
    makePart(0, 128, 4.0, 4.16, 2.84, 3.0, 0, 0.82),
    makePart(0, 128, 4.0, 4.16, 3.0, 4.15, 0.66, 0.16),
    makePart(2, 128, 4.0, 4.16, 3.0, 4.15, 0.66, 0.16),
   ],
  },
 };
 const rClean = clearance(clean);
 assert.equal(rClean.ok, true);
 assert.equal(rClean.count, 3);
 assert.deepEqual(rClean.hits, []);

 // Negative: two 128 stacks on perpendicular walls meeting at inner corner (L-shape)
 const innerA = makeWall(0, [0, 0], [4, 0]);
 const innerB = makeWall(1, [4, 0], [4, -4]);
 const collided128 = {
  walls: [innerA, innerB],
  decor: {
   parts: [
    makePart(0, 128, 3.5, 3.66, 2.84, 4.1, 0.66, 0.16), // x in [3.5,3.66], y in [-0.82,-0.66]
    makePart(1, 128, 0.66, 0.82, 2.84, 4.1, 0.34, 0.20), // x in [3.46,3.66], y in [-0.82,-0.66]
   ],
  },
 };
 const r128 = clearance(collided128);
 assert.equal(r128.ok, false);
 assert.ok(r128.hits.some(h => h.kind === 'detail' && h.otherId === 128));

 // Negative: vent branch piercing right through perpendicular wall 1 (same L-shape inner corner)
 const pierceWall = {
  walls: [innerA, innerB],
  decor: {
   parts: [
    makePart(0, 128, 3.8, 4.2, 2.84, 3.0, 0, 0.82), // crosses x=4 at y in [-0.82, 0]
   ],
  },
 };
 const rWall = clearance(pierceWall);
 assert.equal(rWall.ok, false);
 assert.ok(rWall.hits.some(h => h.kind === 'wall' && h.otherWall === 1));

 // Touching faces on z (adjacent non-overlapping boxes) -> NOT a hit!
 const touch = {
  walls: [innerA, innerB],
  decor: {
   parts: [
    makePart(0, 128, 3.5, 3.66, 2.84, 4.1, 0.66, 0.16), // x in [3.5, 3.66]
    makePart(1, 128, 0.66, 0.82, 2.84, 4.1, 0.50, 0.16), // x in [3.34, 3.50] -> exact touch at x=3.5!
   ],
  },
 };
 const rTouch = clearance(touch);
 assert.equal(rTouch.ok, true);
 assert.deepEqual(rTouch.hits, []);
});
