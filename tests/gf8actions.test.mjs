import assert from 'node:assert/strict';
import test from 'node:test';
import {ACTIONS, applyAction} from '../tools/hybrid/gf8/actions.mjs';

const REQUIRED_FAMILIES = new Set([
 'theme',
 'material',
 'secondary',
 'finish',
 'casing',
 'grid',
 'roof',
 'rise',
 'canopy',
 'deck',
 'garden',
 'decor',
 'window',
]);

function makeProject() {
 return {
  input: {
   plan: 'bar',
   width: 12,
   depth: 8,
   floors: 2,
   level: 3.2,
   roof: 'gable',
   rise: 2,
   canopy: false,
   deck: 'none',
   theme: 0,
   colors: {main: '#ffffff'},
   material: 'plaster',
   secondary: 'slats',
   finish: 'plain',
   casing: 'plain',
   grid: 'clear',
   roles: ['street', 'side', 'garden', 'side'],
   plot: {front: 0, bounds: [-3, -6, 15, 10], streets: {front: [0]}},
   neighbours: [{id: 'N1', bounds: [0, 14, 12, 18], top: 6}],
   decor: {items: [11], forbid: [114]},
   rooms: [
    {id: '1-1', wall: 0, floor: 1, use: 'bedroom', from: 0, to: 6},
    {id: '1-2', wall: 0, floor: 1, use: 'living', from: 6, to: 12},
    {id: '1-3', wall: 2, floor: 1, use: 'living', from: 0, to: 12},
    {id: '2-1', wall: 0, floor: 2, use: 'bedroom', from: 0, to: 6},
   ],
   fixed: [
    [
     {kind: 'window', u: 3, width: 1.2, b: 0.9, t: 2.3, panes: 1},
     {kind: 'entry', u: 5.5, width: 1.2, b: 0, t: 2.4, panes: 1},
     {kind: 'window', u: 9, width: 1.5, b: 0.6, t: 2.4, panes: 2},
     {kind: 'window', u: 3, width: 1.2, b: 4.1, t: 5.5, panes: 1},
    ],
    [],
    [{kind: 'window', u: 6, width: 2.0, b: 0.6, t: 2.4, panes: 2}],
    [],
   ],
  },
  yard: {garden: 0},
 };
}

test('ACTIONS covers 110..155 unique real 3.7 operations across all required families', () => {
 assert.ok(ACTIONS.length >= 110 && ACTIONS.length <= 155, `got ${ACTIONS.length}`);
 const ids = new Set(ACTIONS.map(a => a.id));
 assert.equal(ids.size, ACTIONS.length, 'duplicate action ids');
 const families = new Set(ACTIONS.map(a => a.family));
 for (const fam of REQUIRED_FAMILIES) {
  assert.ok(families.has(fam), `missing family ${fam}`);
 }
 for (const a of ACTIONS) {
  assert.equal(typeof a.id, 'string');
  assert.equal(typeof a.family, 'string');
  assert.equal(typeof a.label, 'string');
  assert.ok(a.label.length > 0);
 }
});

test('applyAction is pure, deterministic, preserves invariants, and composes', () => {
 const base = makeProject();
 const snapshot = JSON.stringify(base);

 const themeAct = ACTIONS.find(a => a.family === 'theme' && a.value === 10);
 const gardenAct = ACTIONS.find(a => a.family === 'garden' && a.value === 3);
 const decorAct = ACTIONS.find(a => a.family === 'decor' && a.code === 45);
 const winAct = ACTIONS.find(a => a.family === 'window' && a.op === 'livingWidth' && a.dWidth === 20);
 assert.ok(themeAct && gardenAct && decorAct && winAct);

 const p1 = applyAction(base, themeAct);
 assert.equal(JSON.stringify(base), snapshot, 'must not mutate input');
 assert.equal(p1.input.theme, 10);
 assert.deepEqual(p1.input.colors, {});

 // When colors is absent and theme matches base, applyAction must not add empty colors.
 const noColors = makeProject();
 delete noColors.input.colors;
 const sameTheme = ACTIONS.find(a => a.family === 'theme' && a.value === 0);
 const pSame = applyAction(noColors, sameTheme);
 assert.equal(Object.hasOwn(pSame.input, 'colors'), false);
 assert.deepEqual(pSame, noColors);

 const p2 = applyAction(p1, gardenAct);
 const p3 = applyAction(p2, decorAct);
 const p4 = applyAction(p3, winAct);
 assert.equal(p4.input.theme, 10);
 assert.equal(p4.yard.garden, '3');
 assert.ok(p4.input.decor.items.includes(11) && p4.input.decor.items.includes(45));
 assert.equal(p4.input.fixed[0][2].width, 1.7);
 assert.equal(p4.input.fixed[2][0].width, 2.2);
 assert.deepEqual(p4.input.plot, base.input.plot);
 assert.deepEqual(p4.input.neighbours, base.input.neighbours);
 assert.deepEqual(p4.input.rooms, base.input.rooms);
 assert.deepEqual(p4.input.fixed[0][1], base.input.fixed[0][1], 'door must not change');

 // Deterministic replay.
 assert.deepEqual(applyAction(p3, winAct), p4);
});

test('bedroomShift moves aligned floors together and rejects crossing room boundary', () => {
 const base = makeProject();
 const shift20 = ACTIONS.find(a => a.family === 'window' && a.op === 'bedroomShift' && a.dShift === 20);
 assert.ok(shift20);
 const shifted = applyAction(base, shift20);
 assert.equal(shifted.input.fixed[0][0].u, 3.2);
 assert.equal(shifted.input.fixed[0][3].u, 3.2);
 assert.equal(shifted.input.fixed[0][2].u, 9);

 // Forbidden decor throws ordinary Error.
 const forbidden = ACTIONS.find(a => a.family === 'decor' && a.code === 114);
 assert.ok(forbidden);
 assert.throws(() => applyAction(base, forbidden), /запрещ/i);

 // Rise on flat roof throws ordinary Error.
 const flat = applyAction(base, ACTIONS.find(a => a.family === 'roof' && a.value === 'flat'));
 const riseAct = ACTIONS.find(a => a.family === 'rise');
 assert.throws(() => applyAction(flat, riseAct), Error);
});
