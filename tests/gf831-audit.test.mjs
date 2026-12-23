import assert from 'node:assert/strict';
import test from 'node:test';
import {auditHouse, bestOkIndex} from '../tools/hybrid/gf831/audit.mjs';

function makeFlags(passCount = 8) {
 return Array.from({length: 12}, (_, i) => (i < 10 ? i < passCount : null));
}

function makeBaseProject() {
 return {
  yard: {garden: 'scandi'},
  input: {
   roof: 'gable',
   level: 3.0,
   rooms: [{use: 'living'}, {use: 'bedroom'}],
   fixed: [
    [
     {kind: 'window', u: 2.0, width: 1.5, b: 0.9, t: 2.3, panes: 2}, // living: area = 1.5 * 1.4 = 2.10
     {kind: 'window', u: 5.0, width: 1.2, b: 0.9, t: 2.3, panes: 2}, // bedroom: area = 1.2 * 1.4 = 1.68
     {kind: 'entry', u: 3.5, width: 1.2, b: 0.0, t: 2.2, panes: 1},
    ],
   ],
  },
 };
}

function fakeFindRoom(_rooms, _level, _wall, o) {
 return o.u < 3 ? {use: 'living'} : {use: 'bedroom'};
}

function fakeProjectFor(project, row) {
 const next = structuredClone(project);
 for (let j = 0; j < row.changes.length; j++) {
  const [w, i] = row.changes[j];
  const o = next.input.fixed[w][i];
  o.width = Number((o.width + 0.1).toFixed(6));
  if (row.adjust) {
   o.u = Number((o.u + row.shifts[j] / 100).toFixed(6));
   o.b = Number((o.b + row.sills[j] / 100).toFixed(6));
  }
 }
 if (row.repair) next.input.gf824 = structuredClone(row.repair);
 return next;
}

function okRow(row, hash, a = 80) {
 return {
  ...structuredClone(row),
  ok: true,
  reason: '',
  a,
  hash,
  rays: 4,
  loss: 0,
  shadow: 0,
  third: 0,
  flags: makeFlags(a / 10),
 };
}

function failRow(row, reason) {
 return {...structuredClone(row), ok: false, reason};
}

function makeFixture() {
 const project = makeBaseProject();
 const item = {id: '671-h01', key: 'poly-671-1', project};
 const base = {a: 70, hash: 'h-base', rays: 4};

 const oldMenuRows = [
  {changes: [[0, 0]], shifts: [0], cm: 10, extra: 0, repair: null, features: {extra: 0}, rule: 20},
  {changes: [[0, 0], [0, 1]], shifts: [0, 0], cm: 10, extra: 1, repair: null, features: {extra: 1}, rule: 10},
 ];
 const oldMenu = {id: item.id, key: item.key, total: 2, blocked: {}, geometries: 2, rows: oldMenuRows};
 const oldDoc = {
  ...structuredClone(oldMenu),
  base: structuredClone(base),
  rows: [failRow(oldMenuRows[0], 'обзор; лучи комнаты 1-4'), failRow(oldMenuRows[1], 'геометрия')],
 };

 // 3 new adjusted rows:
 // 0: rule=30, score.ok=0.6 -> fail
 // 1: rule=20, score.ok=0.9 -> ok (a=80, extra=0, |shift|+|sill|=5+5=10)
 // 2: rule=10, score.ok=0.9 -> ok (a=80, extra=0, |shift|+|sill|=5+0=5) -> BEST NEW OK (smaller moveSum!)
 // Note tie on net: row 1 (0.9, rule 20) > row 2 (0.9, rule 10) > row 0 (0.6, rule 30) -> net=[1, 2, 0]
 // rule=[0, 1, 2]: rule takes [0(fail), 1(ok)] (stops at 1); net takes [1(ok)] (stops at 1); bestNewOk = 2 -> replay [0, 1, 2]!
 const newMenuRows = [
  {adjust: true, cm: 10, changes: [[0, 0]], shifts: [10], sills: [0], extra: 0, repair: null, features: {extra: 0}, rule: 30},
  {adjust: true, cm: 10, changes: [[0, 0]], shifts: [-5], sills: [5], extra: 0, repair: null, features: {extra: 0}, rule: 20},
  {adjust: true, cm: 10, changes: [[0, 0]], shifts: [5], sills: [0], extra: 0, repair: null, features: {extra: 0}, rule: 10},
 ];
 const newMenuDoc = {id: item.id, key: item.key, blocked: {}, rows: newMenuRows};
 const newTestDoc = {
  ...structuredClone(newMenuDoc),
  base: structuredClone(base),
  rows: [
   failRow(newMenuRows[0], 'Потеря света'),
   okRow(newMenuRows[1], 'h-new-1', 80),
   okRow(newMenuRows[2], 'h-new-2', 80),
  ],
 };
 const scores = [
  {ok: 0.6, decor: 0.1},
  {ok: 0.9, decor: 0.05},
  {ok: 0.9, decor: 0.05},
 ];
 const order = {
  rule: [0, 1, 2],
  net: [1, 2, 0],
 };
 return {item, oldMenu, oldDoc, newMenuDoc, newTestDoc, scores, order};
}

test('bestOkIndex breaks ties by max a, min extra, min abs(shifts)+abs(sills), then idx', () => {
 const rows = [
  {ok: true, a: 80, extra: 1, shifts: [0], sills: [0]},
  {ok: true, a: 80, extra: 0, shifts: [-10], sills: [5]},
  {ok: true, a: 80, extra: 0, shifts: [5], sills: [0]},
  {ok: false, a: 100, extra: 0, shifts: [0], sills: [0]},
 ];
 assert.equal(bestOkIndex(rows), 2);
});

test('replays old prior(<=4)+bestOld and new rule(<=2)+net(<=2)+bestNew and verifies full adjusted diffs', () => {
 const f = makeFixture();
 const replayedOld = [];
 const replayedNew = [];
 const res = auditHouse({
  ...f,
  menuFn: () => structuredClone(f.oldMenu),
  enrichFn: (_item, d) => d,
  proposeFn: () => structuredClone(f.newMenuDoc),
  priorFn: (_rows, _labeled, budget) => {
   assert.equal(budget, 4);
   return [0, 1];
  },
  measureFn: (_item, subDoc) => {
   const isNew = subDoc.rows[0]?.adjust === true;
   const srcMenu = isNew ? f.newMenuDoc : f.oldMenu;
   const srcTest = isNew ? f.newTestDoc : f.oldDoc;
   const indices = subDoc.rows.map(r => srcMenu.rows.findIndex(m => m.rule === r.rule));
   (isNew ? replayedNew : replayedOld).push(indices);
   return {...subDoc, base: structuredClone(srcTest.base), rows: indices.map(i => structuredClone(srcTest.rows[i]))};
  },
  projectForFn: fakeProjectFor,
  findRoomFn: fakeFindRoom,
 });
 assert.deepEqual(res, {id: f.item.id, ok: true, replayed: 5});
 assert.deepEqual(replayedOld, [[0, 1]]);
 assert.deepEqual(replayedNew, [[0, 1, 2]]);
});

test('allows empty old and new menus and rejects leaks, bad orders, bad diffs, area loss, and replay mismatch', () => {
 // Empty old and new menus
 const project = makeBaseProject();
 const emptyItem = {id: '671-h02', key: 'poly-empty', project};
 const base = {a: 70, hash: 'h-e', rays: 2};
 const emptyOldMenu = {id: emptyItem.id, key: emptyItem.key, total: 0, blocked: {остекление: 1}, geometries: 0, rows: []};
 const emptyOldDoc = {...structuredClone(emptyOldMenu), base: structuredClone(base)};
 const emptyNewMenu = {id: emptyItem.id, key: emptyItem.key, blocked: {}, rows: []};
 const emptyNewTest = {...structuredClone(emptyNewMenu), base: structuredClone(base)};
 const rEmpty = auditHouse({
  item: emptyItem,
  oldDoc: emptyOldDoc,
  newMenuDoc: emptyNewMenu,
  newTestDoc: emptyNewTest,
  scores: [],
  order: {rule: [], net: []},
  menuFn: () => structuredClone(emptyOldMenu),
  enrichFn: (_i, d) => d,
  proposeFn: () => structuredClone(emptyNewMenu),
  priorFn: () => [],
  measureFn: () => {
   throw new Error('Must not replay empty menus');
  },
  projectForFn: fakeProjectFor,
  findRoomFn: fakeFindRoom,
 });
 assert.deepEqual(rEmpty, {id: emptyItem.id, ok: true, replayed: 0});

 const run = (f, extra = {}) =>
  auditHouse({
   ...f,
   menuFn: () => structuredClone(f.oldMenu),
   enrichFn: (_i, d) => d,
   proposeFn: () => structuredClone(f.newMenuDoc),
   priorFn: () => [0, 1],
   measureFn: (_item, subDoc) => {
    const isNew = subDoc.rows[0]?.adjust === true;
    const srcMenu = isNew ? f.newMenuDoc : f.oldMenu;
    const srcTest = isNew ? f.newTestDoc : f.oldDoc;
    const indices = subDoc.rows.map(r => srcMenu.rows.findIndex(m => m.rule === r.rule));
    return {...subDoc, base: structuredClone(srcTest.base), rows: indices.map(i => structuredClone(srcTest.rows[i]))};
   },
   projectForFn: fakeProjectFor,
   findRoomFn: fakeFindRoom,
   ...extra,
  });

 // Leaked label in newMenuDoc
 const leak = makeFixture();
 leak.newMenuDoc.rows[0].ok = false;
 assert.throws(() => run(leak));

 // Base mismatch between oldDoc and newTestDoc
 const badBase = makeFixture();
 badBase.newTestDoc.base.a = 71;
 assert.throws(() => run(badBase));

 // Bad net tie-break order (row 1 rule 20 must precede row 2 rule 10)
 const badOrder = makeFixture();
 badOrder.order.net = [2, 1, 0];
 assert.throws(() => run(badOrder));

 // Invalid sill cm (25 is outside {0,5,10,15,20})
 const badSill = makeFixture();
 badSill.newMenuDoc.rows[1].sills = [25];
 badSill.newTestDoc.rows[1].sills = [25];
 assert.throws(() => run(badSill));

 // Area decrease (sill +20 on 1.5x1.4 window: 1.6 * 1.2 = 1.92 < 2.10!)
 const areaDrop = makeFixture();
 areaDrop.newMenuDoc.rows[1].sills = [20];
 areaDrop.newTestDoc.rows[1].sills = [20];
 assert.throws(() => run(areaDrop));

 // Mutated protected field in projectFor
 const badField = makeFixture();
 assert.throws(() =>
  run(badField, {
   projectForFn: (p, row) => {
    const next = fakeProjectFor(p, row);
    next.input.roof = 'shed';
    return next;
   },
  }),
 );
});
