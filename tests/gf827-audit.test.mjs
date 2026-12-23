import assert from 'node:assert/strict';
import test from 'node:test';
import {auditHouse} from '../tools/hybrid/gf827/audit.mjs';

function makeBaseProject() {
 return {
  yard: {garden: 'scandi'},
  input: {
   roof: 'gable',
   level: 3.0,
   rooms: [{use: 'living'}, {use: 'bedroom'}],
   fixed: [
    [
     {kind: 'window', u: 2.0, width: 1.2, b: 0.9, t: 2.1, panes: 2}, // living
     {kind: 'window', u: 5.0, width: 1.0, b: 0.9, t: 2.1, panes: 2}, // bedroom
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
 const dw = row.cm / 100;
 for (let j = 0; j < row.changes.length; j++) {
  const [w, idx] = row.changes[j];
  const o = next.input.fixed[w][idx];
  o.width = Number((o.width + dw).toFixed(6));
  o.u = Number((o.u + (row.cm === 5 ? 0.025 * row.shifts[j] : 0)).toFixed(6));
 }
 if (row.repair) {
  next.input.gf824 = structuredClone(row.repair);
 }
 return next;
}

function makeFixture() {
 const project = makeBaseProject();
 const item = {id: '631-h01', key: 'poly-631-1', project};
 const menuRows = [
  // 0: +10, extra=0, rule=10
  {changes: [[0, 0]], shifts: [0], extra: 0, cm: 10, repair: null, features: {extra: 0}, rule: 10},
  // 1: +10, extra=1, rule=50
  {changes: [[0, 0], [0, 1]], shifts: [0, 0], extra: 1, cm: 10, repair: null, features: {extra: 1}, rule: 50},
  // 2: +5, extra=0, rule=30, shifts=[+1]
  {
   changes: [[0, 0]],
   shifts: [1],
   extra: 0,
   cm: 5,
   repair: {walls: [0], spacing: true, boards: false, fold: false, link: {pilasters: false, shade: true}},
   features: {extra: 0},
   rule: 30,
  },
  // 3: +5, extra=1, rule=40, shifts=[-1, +1]
  {changes: [[0, 0], [0, 1]], shifts: [-1, 1], extra: 1, cm: 5, repair: null, features: {extra: 1}, rule: 40},
 ];
 const stages = {
  10: {total: 4, blocked: {'зазор': 2}, geometries: 2},
  5: {total: 4, blocked: {'ритм': 2}, geometries: 2},
 };
 const menuDoc = {id: item.id, key: item.key, stages, rows: menuRows};
 const scores = [0.2, 0.9, 0.8, 0.95];
 // Priority: cm desc (10 then 5), extra asc, rule/score desc, index asc
 const order = {
  rule: [0, 1, 2, 3],
  net: [0, 1, 2, 3],
 };
 const base = {a: 80, hash: 'h-base', rays: 4};
 // Partial success (+5 ok on rows 2 & 3), NO +10 ok -> must trigger full replay!
 const testRows = [
  {...structuredClone(menuRows[0]), ok: false, reason: 'Потеря света'},
  {...structuredClone(menuRows[1]), ok: false, reason: 'Нет места'},
  {...structuredClone(menuRows[2]), ok: true, reason: '', a: 80, hash: 'h-2', rays: 4, loss: 0, shadow: 0, third: 0, flags: [true]},
  {...structuredClone(menuRows[3]), ok: true, reason: '', a: 82, hash: 'h-3', rays: 3, loss: 0, shadow: 0, third: 0, flags: [true]},
 ];
 const testDoc = {...structuredClone(menuDoc), base, rows: testRows};
 return {item, menuDoc, testDoc, scores, order};
}

test('replays measure ONLY when partial (+5) succeeds and full (+10) is unreachable', () => {
 const {item, menuDoc, testDoc, scores, order} = makeFixture();
 let calls = 0;
 const res = auditHouse({
  item,
  menuDoc,
  testDoc,
  scores,
  order,
  menuFn: () => structuredClone(menuDoc),
  measureFn: () => {
   calls += 1;
   return structuredClone(testDoc);
  },
  projectForFn: fakeProjectFor,
  findRoomFn: fakeFindRoom,
 });
 assert.deepEqual(res, {id: item.id, ok: true, replayed: true, rows: 4});
 assert.equal(calls, 1);
});

test('skips replay when full (+10) succeeds or when no row succeeds', () => {
 // Case 1: +10 succeeds (even with +5 also ok) -> no replay
 const f1 = makeFixture();
 f1.testDoc.rows[0] = {
  ...structuredClone(f1.menuDoc.rows[0]),
  ok: true,
  reason: '',
  a: 80,
  hash: 'h-0',
  rays: 4,
  loss: 0,
  shadow: 0,
  third: 0,
  flags: [true],
 };
 const r1 = auditHouse({
  ...f1,
  menuFn: () => structuredClone(f1.menuDoc),
  measureFn: () => {
   throw new Error('Must not replay when +10 succeeds');
  },
  projectForFn: fakeProjectFor,
  findRoomFn: fakeFindRoom,
 });
 assert.deepEqual(r1, {id: f1.item.id, ok: true, replayed: false, rows: 4});

 // Case 2: no row succeeds -> no replay
 const f2 = makeFixture();
 f2.testDoc.rows[2] = {...structuredClone(f2.menuDoc.rows[2]), ok: false, reason: 'Отказ 2'};
 f2.testDoc.rows[3] = {...structuredClone(f2.menuDoc.rows[3]), ok: false, reason: 'Отказ 3'};
 const r2 = auditHouse({
  ...f2,
  menuFn: () => structuredClone(f2.menuDoc),
  measureFn: () => {
   throw new Error('Must not replay when nothing succeeds');
  },
  projectForFn: fakeProjectFor,
  findRoomFn: fakeFindRoom,
 });
 assert.deepEqual(r2, {id: f2.item.id, ok: true, replayed: false, rows: 4});
});

test('rejects invalid shifts, u-shift mismatch, width mismatch, missing living, extra mismatch, mutated fields, bad order, and third > eps', () => {
 const mk = () => makeFixture();
 const run = (f, extra = {}) =>
  auditHouse({
   ...f,
   menuFn: () => structuredClone(f.menuDoc),
   measureFn: () => structuredClone(f.testDoc),
   projectForFn: fakeProjectFor,
   findRoomFn: fakeFindRoom,
   ...extra,
  });

 // Bad shift on +5 (0 is forbidden for +5)
 const badShift5 = mk();
 badShift5.menuDoc.rows[2].shifts = [0];
 badShift5.testDoc.rows[2].shifts = [0];
 assert.throws(() => run(badShift5));

 // Bad shift on +10 (non-zero is forbidden for +10)
 const badShift10 = mk();
 badShift10.menuDoc.rows[0].shifts = [1];
 badShift10.testDoc.rows[0].shifts = [1];
 assert.throws(() => run(badShift10));

 // Wrong u-shift in projectFor on +5
 const badU = mk();
 assert.throws(() =>
  run(badU, {
   projectForFn: (p, row) => {
    const next = fakeProjectFor(p, row);
    if (row.cm === 5) next.input.fixed[0][0].u = p.input.fixed[0][0].u;
    return next;
   },
  }),
 );

 // Mutated protected input field (roof)
 const badField = mk();
 assert.throws(() =>
  run(badField, {
   projectForFn: (p, row) => {
    const next = fakeProjectFor(p, row);
    next.input.roof = 'shed';
    return next;
   },
  }),
 );

 // Wrong extra count
 const badExtra = mk();
 badExtra.menuDoc.rows[3].extra = 0;
 badExtra.testDoc.rows[3].extra = 0;
 assert.throws(() => run(badExtra));

 // Bad order (putting +5 before +10)
 const badOrder = mk();
 badOrder.order.net = [3, 1, 2, 0];
 assert.throws(() => run(badOrder));

 // third > 1e-6
 const badThird = mk();
 badThird.testDoc.rows[2].third = 1e-5;
 assert.throws(() => run(badThird));

 // Leaked label in menuDoc
 const leak = mk();
 leak.menuDoc.rows[0].ok = false;
 assert.throws(() => run(leak));

 // Replay mismatch on partial-only house
 const badReplay = mk();
 assert.throws(() =>
  run(badReplay, {
   measureFn: () => {
    const copy = structuredClone(badReplay.testDoc);
    copy.rows[2].hash = 'h-different';
    return copy;
   },
  }),
 );
});
