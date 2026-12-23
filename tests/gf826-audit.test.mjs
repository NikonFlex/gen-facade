import assert from 'node:assert/strict';
import test from 'node:test';
import {auditHouse} from '../tools/hybrid/gf826/audit.mjs';

function makeFixture() {
 const item = {id: '621-h01', key: 'poly-621-1'};
 const menuRows = [
  {changes: [[0, 0]], extra: 0, repair: null, features: {extra: 0}, rule: 5},
  {
   changes: [[0, 0]],
   extra: 0,
   repair: {walls: [0], spacing: false, boards: false, fold: false, link: {pilasters: true, shade: false}},
   features: {extra: 0},
   rule: 15,
  },
  {changes: [[0, 0], [0, 1]], extra: 1, repair: null, features: {extra: 1}, rule: 50},
  {
   changes: [[0, 0], [0, 1]],
   extra: 1,
   repair: {walls: [0], spacing: true, boards: false, fold: false, link: {pilasters: false, shade: true}},
   features: {extra: 1},
   rule: 15,
  },
 ];
 const menuDoc = {id: item.id, key: item.key, total: 6, blocked: {'зазор': 2}, geometries: 2, rows: menuRows};
 // scores: row 2 has highest raw score (0.95), but extra=1; among extra=0, row 1 (0.7) > row 0 (0.3)
 // among extra=1, row 2 (0.95) > row 3 (0.7)
 const scores = [0.3, 0.7, 0.95, 0.7];
 const order = {
  direct: [0, 1, 2, 3],
  rule: [1, 0, 2, 3], // extra=0: 1(15), 0(5); extra=1: 2(50), 3(15)
  net: [1, 0, 2, 3], // extra=0: 1(0.7), 0(0.3); extra=1: 2(0.95), 3(0.7)
  raw: [2, 1, 3, 0], // max score then index: 2(0.95), 1(0.7), 3(0.7), 0(0.3)
 };
 const base = {a: 80, hash: 'h-base', rays: 4};
 const testRows = [
  {...structuredClone(menuRows[0]), ok: false, reason: 'Потеря света'},
  {...structuredClone(menuRows[1]), ok: false, reason: 'Нет места'},
  {...structuredClone(menuRows[2]), ok: false, reason: 'Отказ 2'},
  {...structuredClone(menuRows[3]), ok: true, reason: '', a: 80, hash: 'h-3', rays: 4, loss: 0, shadow: 0, third: 0, flags: [true]},
 ];
 const testDoc = {...menuDoc, base, rows: testRows};
 return {item, menuDoc, testDoc, scores, order};
}

test('replays measure whenever ANY row is ok (even outside top-2)', () => {
 const {item, menuDoc, testDoc, scores, order} = makeFixture();
 // Row 3 is rank 3 (last) in rule & net, rank 2 in raw, yet must trigger full replay!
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
 });
 assert.deepEqual(res, {id: item.id, ok: true, replayed: true, rows: 4});
 assert.equal(calls, 1);
});

test('skips measure when no row is ok', () => {
 const {item, menuDoc, testDoc, scores, order} = makeFixture();
 testDoc.rows[3] = {...menuDoc.rows[3], ok: false, reason: 'Отказ 3'};
 const res = auditHouse({
  item,
  menuDoc,
  testDoc,
  scores,
  order,
  menuFn: () => structuredClone(menuDoc),
  measureFn: () => {
   throw new Error('Should not replay when no row is ok');
  },
 });
 assert.deepEqual(res, {id: item.id, ok: true, replayed: false, rows: 4});
});

test('rejects leaked labels (including third), wrong orders, third > eps, missing third, bad repair.link, and replay mismatch', () => {
 const mk = () => makeFixture();
 const run = (f, extra = {}) =>
  auditHouse({
   ...f,
   menuFn: () => structuredClone(f.menuDoc),
   measureFn: () => structuredClone(f.testDoc),
   ...extra,
  });

 // Leaked third in menuDoc
 const leakThird = mk();
 leakThird.menuDoc.rows[0].third = 0;
 assert.throws(() => run(leakThird));

 // Leaked base in menuDoc
 const leakBase = mk();
 leakBase.menuDoc.base = {a: 80};
 assert.throws(() => run(leakBase));

 // Wrong rule order (ignoring min extra)
 const badRule = mk();
 badRule.order.rule = [2, 1, 3, 0];
 assert.throws(() => run(badRule));

 // Wrong net order (ignoring min extra)
 const badNet = mk();
 badNet.order.net = [2, 1, 3, 0];
 assert.throws(() => run(badNet));

 // Wrong raw order (bad tie-break)
 const badRaw = mk();
 badRaw.order.raw = [2, 3, 1, 0];
 assert.throws(() => run(badRaw));

 // third > 1e-6 on ok row
 const badThird = mk();
 badThird.testDoc.rows[3].third = 1e-5;
 assert.throws(() => run(badThird));

 // Missing / non-number third on ok row
 const missingThird = mk();
 delete missingThird.testDoc.rows[3].third;
 assert.throws(() => run(missingThird));

 // repair.link drifted between menuDoc and testDoc
 const badLink = mk();
 badLink.testDoc.rows[3].repair.link.shade = false;
 assert.throws(() => run(badLink));

 // Replay mismatch
 const badReplay = mk();
 assert.throws(() =>
  run(badReplay, {
   measureFn: () => {
    const copy = structuredClone(badReplay.testDoc);
    copy.rows[3].third = 5e-7;
    return copy;
   },
  }),
 );
});
