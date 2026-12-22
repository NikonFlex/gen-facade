import test from 'node:test';
import assert from 'node:assert/strict';
import {
 MENU_NAMES,
 hasThreeDistinct,
 reachabilityForHouse,
 verifyPairsForHouse,
} from '../tools/hybrid/gf8/verify.mjs';

function makeProject(overrides = {}) {
 return {
  input: {
   level: 3.0,
   roles: ['street', 'garden'],
   rooms: [
    {id: '1-1', use: 'bedroom', wall: 0, floor: 1, from: 0, to: 6},
    {id: '1-2', use: 'living', wall: 1, floor: 1, from: 0, to: 6},
   ],
   fixed: [
    [{kind: 'window', u: overrides.bedU ?? 2.0, width: 1.4, b: 0.95, t: 2.3, panes: 2}],
    [{kind: 'window', u: 3.0, width: overrides.livW ?? 2.0, b: overrides.livB ?? 0.3, t: 2.3, panes: 3}],
   ],
  },
 };
}

test('MENU_NAMES: ровно 4 меню', () => {
 assert.deepEqual(MENU_NAMES, [
  'gf7_fine_9',
  'gf7_nonshift_plus_axial_3',
  'gf7_nonshift_plus_axial_8',
  'union_gf7_9_gf8_17',
 ]);
});

test('hasThreeDistinct: точный поиск тройки разных геометрий', () => {
 assert.equal(hasThreeDistinct(['a'], ['b'], ['c']), true);
 // Same geometry cannot satisfy 2 goals simultaneously
 assert.equal(hasThreeDistinct(['a'], ['a'], ['c']), false);
 // Works when one set has an alternative
 assert.equal(hasThreeDistinct(['a', 'b'], ['a'], ['c']), true);
 // Fails if any goal has no positive candidate
 assert.equal(hasThreeDistinct(['a'], [], ['c']), false);
});

test('verifyPairsForHouse: принимает валидные пары и ловит collapsed BA и потерю decor', () => {
 const rowsData = {
  id: 'h01',
  base: {hash: 'base-h', signals: {applied: [10]}},
  rows: [
   {id: 't1', family: 'theme', hash: 'h-t1', signals: {applied: [10]}},
   {id: 'm1', family: 'material', hash: 'h-m1', signals: {applied: [10]}},
   {id: 'r1', family: 'roof', hash: 'h-r1', signals: {applied: [10]}},
   {id: 'd1', family: 'decor', hash: 'h-d1', signals: {applied: [10, 42]}},
  ],
 };
 const goodPairs = {
  id: 'h01',
  baseHash: 'base-h',
  pairs: [
   {
    families: ['theme', 'material'],
    actionA: 't1',
    actionB: 'm1',
    compatible: true,
    ab: {ok: true, hash: 'h-tm-ab', signals: {applied: [10]}},
    ba: {ok: true, hash: 'h-tm-ba', signals: {applied: [10]}},
   },
   {
    families: ['roof', 'decor'],
    actionA: 'r1',
    actionB: 'd1',
    compatible: true,
    ab: {ok: true, hash: 'h-rd-ab', signals: {applied: [10, 42]}},
    ba: {ok: true, hash: 'h-rd-ba', signals: {applied: [10, 42]}},
   },
  ],
 };
 const okRes = verifyPairsForHouse(rowsData, goodPairs);
 assert.equal(okRes.compatible, 2);
 assert.deepEqual(okRes.violations, []);

 // Negative: BA collapsed to single row hash h-t1!
 const collapsedBA = structuredClone(goodPairs);
 collapsedBA.pairs[0].ba.hash = 'h-t1';
 const badBA = verifyPairsForHouse(rowsData, collapsedBA);
 assert.equal(badBA.violations.length, 1);
 assert.match(badBA.violations[0].reason, /BA/i);

 // Negative: decor code 42 lost in BA!
 const lostDecorBA = structuredClone(goodPairs);
 lostDecorBA.pairs[1].ba.signals.applied = [10];
 const badDecor = verifyPairsForHouse(rowsData, lostDecorBA);
 assert.equal(badDecor.violations.length, 1);
 assert.match(badDecor.violations[0].reason, /decor|42/i);

 // Negative: baseHash mismatch
 const badBase = structuredClone(goodPairs);
 badBase.baseHash = 'other';
 const baseRes = verifyPairsForHouse(rowsData, badBase);
 assert.equal(baseRes.violations.length, 1);
 assert.match(baseRes.violations[0].reason, /baseHash/i);
});

test('reachabilityForHouse: считает 4 меню с реальной площадью gardenArea и отсеивает отказы/no-op', () => {
 const baseProj = makeProject();
 const baseRes = {living: 300, privateRays: 4};
 const gf7Row = {
  base: {project: baseProj, result: baseRes},
  trials: [
   // 0: living +30 -> improves BOTH light and garden
   {id: 0, ok: true, project: makeProject({livW: 2.3}), result: {living: 330, privateRays: 4}},
   // 1..5: refused or no-op
   {id: 1, ok: false},
   {id: 2, ok: false},
   {id: 3, ok: false},
   {id: 4, ok: false},
   {id: 5, ok: false},
   // 6,7: refused
   {id: 6, ok: false},
   {id: 7, ok: false},
   // 8: sill -10 -> improves garden distinctly from trial 0
   {id: 8, ok: true, project: makeProject({livB: 0.2}), result: {living: 300, privateRays: 4}},
  ],
 };
 const gf8Row = {
  base: {hash: 'b'},
  rows: [
   // Axial shift +5 improves privacy!
   {id: 'window_bedroom_shift+5', family: 'window', ok: true, changed: true, signals: {living: 300, privateRays: 3}},
   // No-op (changed:false) must be ignored even if ok:true
   {id: 'window_bedroom_shift-5', family: 'window', ok: true, changed: false, signals: {living: 300, privateRays: 0}},
  ],
 };
 const actions = [
  {id: 'window_bedroom_shift+5', family: 'window'},
  {id: 'window_bedroom_shift-5', family: 'window'},
 ];
 const applyAction = (proj, action) => {
  const next = structuredClone(proj);
  if (action.id === 'window_bedroom_shift+5') next.input.fixed[0][0].u += 0.05;
  return next;
 };

 const reach = reachabilityForHouse(gf7Row, gf8Row, actions, applyAction);
 // In gf7_fine_9 alone: no privacy improvement -> false
 assert.equal(reach.gf7_fine_9, false);
 // With axial +5 added: light (trial 0), garden (trial 8), privacy (shift+5) -> 3 distinct -> true!
 assert.equal(reach.gf7_nonshift_plus_axial_3, true);
 assert.equal(reach.gf7_nonshift_plus_axial_8, true);
 assert.equal(reach.union_gf7_9_gf8_17, true);
});
