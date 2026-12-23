import assert from 'node:assert/strict';
import test from 'node:test';
import {catalogue} from '../tools/hybrid/gf823/catalogue.mjs';
import {quality} from '../tools/hybrid/gf823/quality.mjs';

test('catalogue throws on missing living windows and >=31 auxiliary groups', () => {
 const noLiving = {
  input: {
   level: 3,
   floors: 1,
   rooms: [{wall: 0, floor: 1, from: 0, to: 4, use: 'bedroom'}],
   fixed: [[{kind: 'window', u: 2, b: 0.9, t: 2.1, width: 1.0, panes: 1}]],
  },
 };
 const h0 = {c: {level: 3, floors: 1}, r: {axisTolerance: 0.15}, walls: [{index: 0, length: 4, top: [[0, 3], [4, 3]], openings: noLiving.input.fixed[0]}]};
 assert.throws(() => catalogue(noLiving, h0), /гостин/i);

 const rooms = [{wall: 0, floor: 1, from: 0, to: 4, use: 'living'}];
 const fixed = [[{kind: 'window', u: 2, b: 0.9, t: 2.1, width: 1.0, panes: 1}]];
 for (let w = 1; w <= 31; w++) {
  rooms.push({wall: w, floor: 1, from: 0, to: 4, use: 'bedroom'});
  fixed.push([{kind: 'window', u: 2, b: 0.9, t: 2.1, width: 1.0, panes: 1}]);
 }
 const tooMany = {input: {level: 3, floors: 1, rooms, fixed}};
 const hMany = {
  c: {level: 3, floors: 1},
  r: {axisTolerance: 0.15},
  walls: fixed.map((openings, index) => ({index, length: 4, top: [[0, 3], [4, 3]], openings})),
 };
 assert.throws(() => catalogue(tooMany, hMany), /групп|перебор/i);
});

test('quality exports function matching gf822 signature semantics', () => {
 assert.equal(typeof quality, 'function');
 assert.equal(quality.length, 4);
});
