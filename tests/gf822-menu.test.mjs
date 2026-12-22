import assert from 'node:assert/strict';
import test from 'node:test';
import {menu, rank, widen} from '../tools/hybrid/gf822/menu.mjs';

function makeProject() {
 return {
  input: {
   level: 3,
   rooms: [
    {wall: 0, floor: 1, from: 0, to: 4, use: 'living'},
    {wall: 0, floor: 1, from: 4, to: 8, use: 'bedroom'},
    {wall: 1, floor: 1, from: 0, to: 6, use: 'kitchen'},
   ],
   fixed: [
    [
     {kind: 'window', u: 2, b: 0.9, t: 2.1, width: 1.2},
     {kind: 'entry', u: 3.2, b: 0, t: 2.1, width: 0.9},
     {kind: 'window', u: 6, b: 0.9, t: 2.1, width: 1.0},
    ],
    [{kind: 'window', u: 3, b: 0.9, t: 2.1, width: 1.1}],
   ],
  },
 };
}

test('menu returns 105 combinations in exact stable order', () => {
 const list = menu(makeProject());
 assert.equal(list.length, 105);
 assert.deepEqual(list[0], {cm: 10, group: false, theme: 3, code: 45, scale: 1, fold: false});
 assert.deepEqual(list[1], {cm: 10, group: false, theme: 3, code: 47, scale: 1, fold: false});
 assert.deepEqual(list[2], {cm: 10, group: false, theme: 3, code: 45, scale: 0.75, fold: false});
 assert.deepEqual(list[3], {cm: 10, group: false, theme: 3, code: 47, scale: 0.75, fold: false});
 assert.deepEqual(list[4], {cm: 10, group: false, theme: 3, code: 45, scale: 1, fold: true});
 assert.deepEqual(list[5], {cm: 10, group: false, theme: 3, code: 45, scale: 0.75, fold: true});
 assert.deepEqual(list[6], {cm: 10, group: false, theme: 3, code: 0, scale: 1, fold: false});
 assert.deepEqual(list[7], {cm: 10, group: false, theme: 4, code: 45, scale: 1, fold: false});
 assert.deepEqual(list[14], {cm: 10, group: false, theme: null, code: 45, scale: 1, fold: false});
 assert.deepEqual(list[21], {cm: 10, group: true, theme: 3, code: 45, scale: 1, fold: false});
 assert.deepEqual(list[42], {cm: 5, group: false, theme: 3, code: 45, scale: 1, fold: false});
 assert.deepEqual(list[63], {cm: 5, group: true, theme: 3, code: 45, scale: 1, fold: false});
 assert.deepEqual(list[84], {cm: 0, group: false, theme: 3, code: 45, scale: 1, fold: false});
 assert.deepEqual(list.at(-1), {cm: 0, group: false, theme: null, code: 0, scale: 1, fold: false});
 assert.equal(list.some(item => item.cm === 0 && item.group === true), false);
});

test('widen updates living or wall-group windows without mutating source or axes', () => {
 const base = makeProject();
 const snap = structuredClone(base);

 const single = widen(base, {cm: 10, group: false});
 assert.deepEqual(base, snap);
 assert.equal(single.input.fixed[0][0].width, 1.3);
 assert.equal(single.input.fixed[0][0].u, 2);
 assert.equal(single.input.fixed[0][1].width, 0.9);
 assert.equal(single.input.fixed[0][2].width, 1.0);
 assert.equal(single.input.fixed[1][0].width, 1.1);

 const grouped = widen(base, {cm: 5, group: true});
 assert.equal(grouped.input.fixed[0][0].width, 1.25);
 assert.equal(grouped.input.fixed[0][1].width, 0.9);
 assert.equal(grouped.input.fixed[0][2].width, 1.05);
 assert.equal(grouped.input.fixed[1][0].width, 1.1);

 const zero = widen(base, {cm: 0, group: false});
 assert.deepEqual(zero, base);
 assert.notEqual(zero, base);
});

test('rank prioritizes ok, max s, max a (1e-6 eps), min edits, min index', () => {
 const idx = rank([
  {ok: false, s: 100, a: 100, edits: 0},
  {ok: true, s: 80, a: 90, edits: 2},
  {ok: true, s: 80 + 5e-7, a: 90 + 5e-7, edits: 1},
  {ok: true, s: 80, a: 90, edits: 1},
  {ok: true, s: 80, a: 95, edits: 5},
 ]);
 assert.equal(idx, 4);

 const tieIdx = rank([
  {ok: true, s: 50, a: 70, edits: 3},
  {ok: true, s: 50 + 5e-7, a: 70 - 5e-7, edits: 2},
  {ok: true, s: 50, a: 70, edits: 2},
 ]);
 assert.equal(tieIdx, 1);

 assert.equal(rank([{ok: false, s: 1, a: 1, edits: 0}]), -1);
});
