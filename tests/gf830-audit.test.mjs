import assert from 'node:assert/strict';
import test from 'node:test';
import {auditHouse, classifyReason, DECOR_REASON} from '../tools/hybrid/gf830/audit.mjs';

function makeFlags(passCount = 8) {
 return Array.from({length: 12}, (_, i) => (i < 10 ? i < passCount : null));
}

function makeFixture() {
 const item = {id: '651-h01', key: 'poly-651-1'};
 const menuRows = [
  // 0: extra=0, rule=20 -> FIRST! geom=[[0,0]], mount=[false,false,false,false,false]
  {
   changes: [[0, 0]],
   shifts: [0],
   cm: 10,
   extra: 0,
   repair: null,
   features: {extra: 0},
   rule: 20,
  },
  // 1: extra=0, rule=15 -> STATIC (2nd in baseOrder)! SAME geom, SAME 5 mount flags (only sites differs)
  {
   changes: [[0, 0]],
   shifts: [0],
   cm: 10,
   extra: 0,
   repair: {walls: [], sites: [[45, 0, 0]]},
   features: {extra: 0},
   rule: 15,
  },
  // 2: extra=0, rule=10 -> SAME geom, DIFFERENT mount (fold=true) -> preferred by rule for 'decor'!
  {
   changes: [[0, 0]],
   shifts: [0],
   cm: 10,
   extra: 0,
   repair: {walls: [0], spacing: false, boards: false, fold: true},
   features: {extra: 0},
   rule: 10,
  },
  // 3: extra=1, rule=50 -> DIFFERENT geom -> preferred by rule for 'light'/'privacy'/'geometry'!
  {
   changes: [[0, 0], [0, 1]],
   shifts: [0, 0],
   cm: 10,
   extra: 1,
   repair: null,
   features: {extra: 1},
   rule: 50,
  },
 ];
 const menuDoc = {id: item.id, key: item.key, total: 4, blocked: {}, geometries: 2, rows: menuRows};
 // blind logits: tie between row 1 (0.5) and row 2 (0.5), row 3 (0.1) -> tie-break picks row 1 (rule 15 > 10)!
 // feedback logits:
 //   decor: row 2 (0.9) wins
 //   light: row 3 (0.8) wins
 //   privacy: tie between row 2 (0.7) and row 3 (0.7) -> extra 0 < extra 1 => row 2 wins!
 //   geometry: row 1 (0.4) wins
 //   other: row 3 (0.6) wins
 const scores = {
  first: 0,
  blind: [0.99, 0.5, 0.5, 0.1],
  feedback: {
   decor: [0.99, 0.2, 0.9, 0.1],
   light: [0.99, 0.1, 0.2, 0.8],
   privacy: [0.99, 0.1, 0.7, 0.7],
   geometry: [0.99, 0.4, 0.2, 0.1],
   other: [0.99, 0.1, 0.2, 0.6],
  },
 };
 const order = {
  first: 0,
  second: {
   decor: {static: 1, rule: 2, blind: 1, feedback: 2},
   light: {static: 1, rule: 3, blind: 1, feedback: 3},
   privacy: {static: 1, rule: 3, blind: 1, feedback: 2},
   geometry: {static: 1, rule: 3, blind: 1, feedback: 1},
   other: {static: 1, rule: 1, blind: 1, feedback: 3},
  },
 };
 const base = {a: 80, hash: 'h-base', rays: 4};
 const okRow = (row, hash, a = 80) => ({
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
 });
 const failRow = (row, reason) => ({...structuredClone(row), ok: false, reason});
 // First row fails with DECOR_REASON -> actual second indices for decor are {1, 2} -> replay [0, 1, 2] (NOT 3!)
 const testRows = [
  failRow(menuRows[0], DECOR_REASON),
  failRow(menuRows[1], 'Потеря света'),
  okRow(menuRows[2], 'h-2', 80),
  okRow(menuRows[3], 'h-3', 90),
 ];
 const testDoc = {...structuredClone(menuDoc), base, rows: testRows};
 return {item, menuDoc, testDoc, scores, order};
}

test('classifyReason maps all 5 categories per protocol', () => {
 assert.equal(classifyReason(DECOR_REASON), 'decor');
 assert.equal(classifyReason('Изменился состав прежнего декора (доп)'), 'other');
 assert.equal(classifyReason('Снижение света в комнате 1-1'), 'light');
 assert.equal(classifyReason('Тени новых семейств снизили показатель'), 'light');
 assert.equal(classifyReason('обзор; геометрия; лучи комнаты 1-4'), 'privacy');
 assert.equal(classifyReason('Ухудшилась приватность'), 'privacy');
 assert.equal(classifyReason('геометрия'), 'geometry');
 assert.equal(classifyReason('Неизвестный отказ'), 'other');
});

test('replays only unique actually selected first + second for actual failure category, or only first if ok', () => {
 const f = makeFixture();
 const seenReplays = [];
 const res = auditHouse({
  ...f,
  menuFn: () => structuredClone(f.menuDoc),
  enrichFn: (_item, d) => d,
  measureFn: (_item, subDoc) => {
   const indices = subDoc.rows.map(r => f.menuDoc.rows.findIndex(m => m.rule === r.rule));
   seenReplays.push(indices);
   return {...subDoc, base: structuredClone(f.testDoc.base), rows: indices.map(i => structuredClone(f.testDoc.rows[i]))};
  },
 });
 assert.deepEqual(res, {id: f.item.id, ok: true, replayed: 3});
 assert.deepEqual(seenReplays, [[0, 1, 2]]);

 // When first row succeeds -> replay ONLY [0]
 const fOk = makeFixture();
 fOk.testDoc.rows[0] = {
  ...structuredClone(fOk.menuDoc.rows[0]),
  ok: true,
  reason: '',
  a: 80,
  hash: 'h-0',
  rays: 4,
  loss: 0,
  shadow: 0,
  third: 0,
  flags: makeFlags(8),
 };
 const seenOk = [];
 const resOk = auditHouse({
  ...fOk,
  menuFn: () => structuredClone(fOk.menuDoc),
  enrichFn: (_item, d) => d,
  measureFn: (_item, subDoc) => {
   const indices = subDoc.rows.map(r => fOk.menuDoc.rows.findIndex(m => m.rule === r.rule));
   seenOk.push(indices);
   return {...subDoc, base: structuredClone(fOk.testDoc.base), rows: indices.map(i => structuredClone(fOk.testDoc.rows[i]))};
  },
 });
 assert.deepEqual(resOk, {id: fOk.item.id, ok: true, replayed: 1});
 assert.deepEqual(seenOk, [[0]]);
});

test('handles empty menu and rejects leaked labels, bad order, bad constraints, and replay mismatch', () => {
 // Empty menu
 const emptyItem = {id: '651-h02', key: 'poly-empty'};
 const emptyMenu = {id: emptyItem.id, key: emptyItem.key, total: 0, blocked: {остекление: 2}, geometries: 0, rows: []};
 const emptyTest = {...structuredClone(emptyMenu), base: {a: 70, hash: 'h-e', rays: 2}};
 const emptyScores = {first: -1, blind: [], feedback: {decor: [], light: [], privacy: [], geometry: [], other: []}};
 const emptyOrder = {
  first: -1,
  second: {
   decor: {static: -1, rule: -1, blind: -1, feedback: -1},
   light: {static: -1, rule: -1, blind: -1, feedback: -1},
   privacy: {static: -1, rule: -1, blind: -1, feedback: -1},
   geometry: {static: -1, rule: -1, blind: -1, feedback: -1},
   other: {static: -1, rule: -1, blind: -1, feedback: -1},
  },
 };
 const rEmpty = auditHouse({
  item: emptyItem,
  menuDoc: emptyMenu,
  testDoc: emptyTest,
  scores: emptyScores,
  order: emptyOrder,
  menuFn: () => structuredClone(emptyMenu),
  enrichFn: (_item, d) => d,
  measureFn: () => {
   throw new Error('Should not replay empty menu');
  },
 });
 assert.deepEqual(rEmpty, {id: emptyItem.id, ok: true, replayed: 0});

 const run = (f, extra = {}) =>
  auditHouse({
   ...f,
   menuFn: () => structuredClone(f.menuDoc),
   enrichFn: (_item, d) => d,
   measureFn: (_item, subDoc) => {
    const indices = subDoc.rows.map(r => f.menuDoc.rows.findIndex(m => m.rule === r.rule));
    return {...subDoc, base: structuredClone(f.testDoc.base), rows: indices.map(i => structuredClone(f.testDoc.rows[i]))};
   },
   ...extra,
  });

 // Leaked label in menuDoc
 const leak = makeFixture();
 leak.menuDoc.rows[0].ok = false;
 assert.throws(() => run(leak));

 // Wrong order (decor rule should be 2, not 1)
 const badRule = makeFixture();
 badRule.order.second.decor.rule = 1;
 assert.throws(() => run(badRule));

 // Wrong tie-break on privacy feedback (should be 2, not 3)
 const badTie = makeFixture();
 badTie.order.second.privacy.feedback = 3;
 assert.throws(() => run(badTie));

 // third > 1e-6 on ok row
 const badThird = makeFixture();
 badThird.testDoc.rows[2].third = 1e-5;
 assert.throws(() => run(badThird));

 // Replay mismatch on replayed row
 const badReplay = makeFixture();
 assert.throws(() =>
  run(badReplay, {
   measureFn: (_item, subDoc) => {
    const indices = subDoc.rows.map(r => badReplay.menuDoc.rows.findIndex(m => m.rule === r.rule));
    const rows = indices.map(i => structuredClone(badReplay.testDoc.rows[i]));
    rows[2].hash = 'h-corrupt';
    return {...subDoc, base: structuredClone(badReplay.testDoc.base), rows};
   },
  }),
 );
});
