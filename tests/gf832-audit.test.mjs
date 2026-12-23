import assert from 'node:assert/strict';
import test from 'node:test';
import {auditHouse} from '../tools/hybrid/gf832/audit.mjs';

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
     {kind: 'window', u: 2.0, width: 1.5, b: 0.9, t: 2.3, panes: 2},
     {kind: 'window', u: 5.0, width: 1.2, b: 0.9, t: 2.3, panes: 2},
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
 const item = {id: '681-h01', key: 'poly-681-1', project};
 const base = {a: 70, hash: 'h-base', rays: 4};

 const oldMenuRows = [
  {changes: [[0, 0]], shifts: [0], cm: 10, extra: 0, repair: null, features: {extra: 0}, rule: 20},
  {changes: [[0, 0], [0, 1]], shifts: [0, 0], cm: 10, extra: 1, repair: null, features: {extra: 1}, rule: 10},
 ];
 const oldMenu = {id: item.id, key: item.key, total: 2, blocked: {}, geometries: 2, rows: oldMenuRows};
 const oldDoc = {
  ...structuredClone(oldMenu),
  base: structuredClone(base),
  rows: [failRow(oldMenuRows[0], 'Изменился состав прежнего декора'), failRow(oldMenuRows[1], 'геометрия')],
 };

 // 4 new rows, baseline = 2 (rows 0, 1 are old GF8.31 menu; rows 2, 3 are new GF8.32)
 // 0: rule=15, score.ok=0.3 -> fail
 // 1: rule=25, score.ok=0.4 -> fail
 // 2: rule=40, score.ok=0.8 -> ok (a=80, extra=0, move=0)
 // 3: rule=35, score.ok=0.8 -> ok (a=90, extra=0, move=5) -> BEST NEW OK (max a=90)!
 // order.old (among [0,1]): [1(25), 0(15)] -> both fail -> tries [1, 0]
 // order.rule (all): [2(40), 3(35), 1(25), 0(15)] -> stops at 2(ok) -> tries [2]
 // order.net (all): tie 0.8 between 2(rule 40) and 3(rule 35) => [2, 3, 1, 0] -> stops at 2(ok) -> tries [2]
 // bestNew = 3 => newChosen = [1, 0, 2, 3]
 const newMenuRows = [
  {adjust: true, cm: 10, changes: [[0, 0]], shifts: [10], sills: [0], extra: 0, repair: null, features: {extra: 0}, rule: 15},
  {adjust: true, cm: 10, changes: [[0, 0]], shifts: [-5], sills: [0], extra: 0, repair: null, features: {extra: 0}, rule: 25},
  {adjust: false, cm: 10, changes: [[0, 0]], shifts: [0], sills: [0], extra: 0, repair: {walls: [0], guard55: true}, features: {extra: 0}, rule: 40},
  {adjust: true, cm: 10, changes: [[0, 0]], shifts: [5], sills: [0], extra: 0, repair: null, features: {extra: 0}, rule: 35},
 ];
 const newMenuDoc = {id: item.id, key: item.key, blocked: {}, baseline: 2, rows: newMenuRows};
 const newTestDoc = {
  ...structuredClone(newMenuDoc),
  base: structuredClone(base),
  rows: [
   failRow(newMenuRows[0], 'Потеря света'),
   failRow(newMenuRows[1], 'Нет места'),
   okRow(newMenuRows[2], 'h-new-2', 80),
   okRow(newMenuRows[3], 'h-new-3', 90),
  ],
 };
 const scores = [
  {ok: 0.3, decor: 0.2},
  {ok: 0.4, decor: 0.2},
  {ok: 0.8, decor: 0.05},
  {ok: 0.8, decor: 0.05},
 ];
 const order = {
  old: [1, 0],
  rule: [2, 3, 1, 0],
  net: [2, 3, 1, 0],
 };
 // controlScores: row 0 (0.95, fail) then row 3 (0.7, ok) -> tries [0, 3]!
 const controlScores = [
  {ok: 0.95, decor: 0.1},
  {ok: 0.2, decor: 0.3},
  {ok: 0.5, decor: 0.1},
  {ok: 0.7, decor: 0.05},
 ];
 const controlOrder = [0, 3, 2, 1];
 return {item, oldMenu, oldDoc, newMenuDoc, newTestDoc, scores, order, controlScores, controlOrder};
}

test('replays prior(2)+bestOld and (when prior fails) 2-until-ok from old/rule/net/controlOrder + bestNew', () => {
 const f = makeFixture();
 const replayedOld = [];
 const replayedNew = [];
 const res = auditHouse({
  ...f,
  menuFn: () => structuredClone(f.oldMenu),
  enrichFn: (_i, d) => d,
  propose32Fn: () => structuredClone(f.newMenuDoc),
  priorFn: (_rows, _labeled, budget) => {
   assert.equal(budget, 2);
   return [0, 1];
  },
  measureFn: (_item, subDoc) => {
   const isNew = Object.hasOwn(subDoc, 'baseline');
   const srcMenu = isNew ? f.newMenuDoc : f.oldMenu;
   const srcTest = isNew ? f.newTestDoc : f.oldDoc;
   const indices = subDoc.rows.map(r => srcMenu.rows.findIndex(m => m.rule === r.rule));
   (isNew ? replayedNew : replayedOld).push(indices);
   return {...subDoc, base: structuredClone(srcTest.base), rows: indices.map(i => structuredClone(srcTest.rows[i]))};
  },
  projectForFn: fakeProjectFor,
  findRoomFn: fakeFindRoom,
 });
 assert.deepEqual(res, {id: f.item.id, ok: true, replayed: 6});
 assert.deepEqual(replayedOld, [[0, 1]]);
 assert.deepEqual(replayedNew, [[1, 0, 2, 3]]);
});

test('when prior(2) succeeds, skips order.{old,rule,net} and controlOrder new probes', () => {
 const f = makeFixture();
 f.oldDoc.rows[0] = okRow(f.oldMenu.rows[0], 'h-old-0', 80);
 // Make newMenuDoc empty (typical when prior succeeded)
 f.newMenuDoc = {id: f.item.id, key: f.item.key, blocked: {}, baseline: 0, rows: []};
 f.newTestDoc = {...structuredClone(f.newMenuDoc), base: structuredClone(f.oldDoc.base)};
 f.scores = [];
 f.order = {old: [], rule: [], net: []};
 f.controlScores = [];
 f.controlOrder = [];
 const replayedOld = [];
 const res = auditHouse({
  ...f,
  menuFn: () => structuredClone(f.oldMenu),
  enrichFn: (_i, d) => d,
  propose32Fn: () => structuredClone(f.newMenuDoc),
  priorFn: () => [0],
  measureFn: (_item, subDoc) => {
   const indices = subDoc.rows.map(r => f.oldMenu.rows.findIndex(m => m.rule === r.rule));
   replayedOld.push(indices);
   return {...subDoc, base: structuredClone(f.oldDoc.base), rows: indices.map(i => structuredClone(f.oldDoc.rows[i]))};
  },
  projectForFn: fakeProjectFor,
  findRoomFn: fakeFindRoom,
 });
 assert.deepEqual(res, {id: f.item.id, ok: true, replayed: 1});
 assert.deepEqual(replayedOld, [[0]]);
});

test('rejects invalid baseline, bad order.old/net, bad controlOrder/controlScores, leaked labels, base mismatch, and replay mismatch', () => {
 const run = (f, extra = {}) =>
  auditHouse({
   ...f,
   menuFn: () => structuredClone(f.oldMenu),
   enrichFn: (_i, d) => d,
   propose32Fn: () => structuredClone(f.newMenuDoc),
   priorFn: () => [0, 1],
   measureFn: (_item, subDoc) => {
    const isNew = Object.hasOwn(subDoc, 'baseline');
    const srcMenu = isNew ? f.newMenuDoc : f.oldMenu;
    const srcTest = isNew ? f.newTestDoc : f.oldDoc;
    const indices = subDoc.rows.map(r => srcMenu.rows.findIndex(m => m.rule === r.rule));
    return {...subDoc, base: structuredClone(srcTest.base), rows: indices.map(i => structuredClone(srcTest.rows[i]))};
   },
   projectForFn: fakeProjectFor,
   findRoomFn: fakeFindRoom,
   ...extra,
  });

 // baseline > rows.length
 const badBaseLen = makeFixture();
 badBaseLen.newMenuDoc.baseline = 5;
 badBaseLen.newTestDoc.baseline = 5;
 assert.throws(() => run(badBaseLen));

 // order.old includes index >= baseline
 const badOldOrd = makeFixture();
 badOldOrd.order.old = [2, 1];
 assert.throws(() => run(badOldOrd));

 // bad net tie-break (row 2 rule 40 must beat row 3 rule 35)
 const badNetOrd = makeFixture();
 badNetOrd.order.net = [3, 2, 1, 0];
 assert.throws(() => run(badNetOrd));

 // bad controlOrder
 const badCtrlOrd = makeFixture();
 badCtrlOrd.controlOrder = [3, 0, 2, 1];
 assert.throws(() => run(badCtrlOrd));

 // missing controlScores
 const badCtrlScores = makeFixture();
 badCtrlScores.controlScores = badCtrlScores.controlScores.slice(0, 2);
 assert.throws(() => run(badCtrlScores));

 // leaked label in menuDoc
 const leak = makeFixture();
 leak.newMenuDoc.rows[0].ok = false;
 assert.throws(() => run(leak));

 // base mismatch
 const badBase = makeFixture();
 badBase.newTestDoc.base.rays = 9;
 assert.throws(() => run(badBase));

 // replay mismatch
 const badReplay = makeFixture();
 assert.throws(() =>
  run(badReplay, {
   measureFn: (_item, subDoc) => {
    const isNew = Object.hasOwn(subDoc, 'baseline');
    const srcMenu = isNew ? badReplay.newMenuDoc : badReplay.oldMenu;
    const srcTest = isNew ? badReplay.newTestDoc : badReplay.oldDoc;
    const indices = subDoc.rows.map(r => srcMenu.rows.findIndex(m => m.rule === r.rule));
    const rows = indices.map(i => structuredClone(srcTest.rows[i]));
    if (isNew) rows[2].hash = 'h-corrupt';
    return {...subDoc, base: structuredClone(srcTest.base), rows};
   },
  }),
 );
});
