import test from 'node:test';
import assert from 'node:assert/strict';
import {auditHouse} from '../tools/hybrid/gf825/audit.mjs';

function makeFixture() {
  const item = {id: '611-h01', key: 'poly-1'};
  const menuRows = [
    {changes: [[0, 0]], extra: 0, repair: null, features: {extra: 0}, rule: 10},
    {changes: [[0, 0]], extra: 0, repair: {walls: [0], spacing: true, boards: false, fold: false}, features: {extra: 0}, rule: 5},
    {changes: [[0, 0], [0, 1]], extra: 1, repair: null, features: {extra: 1}, rule: 20},
  ];
  const menuDoc = {id: item.id, key: item.key, total: 4, blocked: {'зазор': 1}, geometries: 2, rows: menuRows};
  const scores = [0.2, 0.9, 0.5];
  // direct: [0,1,2], rule: [2(20), 0(10), 1(5)], net: [1(0.9), 2(0.5), 0(0.2)]
  const order = {direct: [0, 1, 2], rule: [2, 0, 1], net: [1, 2, 0]};
  const base = {a: 80, hash: 'h-base', rays: 4};
  const testRows = [
    {...menuRows[0], ok: false, reason: 'Потеря света'},
    {...menuRows[1], ok: true, reason: '', a: 82, hash: 'h-1', rays: 4, loss: 0, shadow: 0, flags: [true]},
    {...menuRows[2], ok: false, reason: 'Слишком близко'},
  ];
  const testDoc = {...menuDoc, base, rows: testRows};
  return {item, menuDoc, testDoc, scores, order};
}

test('replays measure when an ok row appears in top-2 of rule or net', () => {
  const {item, menuDoc, testDoc, scores, order} = makeFixture();
  let calls = 0;
  const res = auditHouse({
    item, menuDoc, testDoc, scores, order,
    menuFn: () => structuredClone(menuDoc),
    measureFn: () => { calls += 1; return structuredClone(testDoc); },
  });
  assert.deepEqual(res, {id: item.id, ok: true, rows: 3, replayed: true});
  assert.equal(calls, 1);
});

test('skips measure when neither rule nor net has ok in top-2', () => {
  const {item, menuDoc, testDoc, scores, order} = makeFixture();
  // Top-2 of rule = [2, 0], top-2 of net = [1, 2]. Make only row 0 ok, and adjust order so row 0 is rank 2 in both!
  const scores2 = [0.1, 0.9, 0.5];
  menuDoc.rows[0].rule = 1;
  menuDoc.rows[1].rule = 20;
  menuDoc.rows[2].rule = 10;
  const order2 = {direct: [0, 1, 2], rule: [1, 2, 0], net: [1, 2, 0]};
  testDoc.rows[0] = {...menuDoc.rows[0], ok: true, reason: '', a: 80, hash: 'h-0', rays: 3, loss: 0, shadow: 0, flags: [true]};
  testDoc.rows[1] = {...menuDoc.rows[1], ok: false, reason: 'Отказ 1'};
  testDoc.rows[2] = {...menuDoc.rows[2], ok: false, reason: 'Отказ 2'};

  const res = auditHouse({
    item, menuDoc, testDoc, scores: scores2, order: order2,
    menuFn: () => structuredClone(menuDoc),
    measureFn: () => { throw new Error('Should not replay'); },
  });
  assert.deepEqual(res, {id: item.id, ok: true, rows: 3, replayed: false});
});

test('rejects leaked labels in menu, bad order, bad constraints, empty failure reason, and replay mismatch', () => {
  const mk = () => makeFixture();
  const run = (f, extra = {}) => auditHouse({
    ...f,
    menuFn: () => structuredClone(f.menuDoc),
    measureFn: () => structuredClone(f.testDoc),
    ...extra,
  });

  // Label leaked into menu row
  const leakRow = mk();
  leakRow.menuDoc.rows[0].ok = false;
  assert.throws(() => run(leakRow));

  // Label leaked into menuDoc root (base)
  const leakBase = mk();
  leakBase.menuDoc.base = {a: 80};
  assert.throws(() => run(leakBase));

  // Menu mismatch vs menuFn
  const menuMismatch = mk();
  assert.throws(() => run(menuMismatch, {menuFn: () => ({...structuredClone(menuMismatch.menuDoc), total: 99})}));

  // Wrong net order
  const badOrder = mk();
  badOrder.order.net = [0, 1, 2];
  assert.throws(() => run(badOrder));

  // ID/key mismatch
  const badKey = mk();
  badKey.testDoc.key = 'wrong';
  assert.throws(() => run(badKey));

  // Light loss > eps on ok row
  const badLoss = mk();
  badLoss.testDoc.rows[1].loss = 0.01;
  assert.throws(() => run(badLoss));

  // Shadow loss > eps on ok row
  const badShadow = mk();
  badShadow.testDoc.rows[1].shadow = 0.01;
  assert.throws(() => run(badShadow));

  // Privacy regression on ok row
  const badRays = mk();
  badRays.testDoc.rows[1].rays = 5;
  assert.throws(() => run(badRays));

  // Quality A regression on ok row
  const badA = mk();
  badA.testDoc.rows[1].a = 79.9;
  assert.throws(() => run(badA));

  // Empty reason on failed row
  const noReason = mk();
  noReason.testDoc.rows[0].reason = '';
  assert.throws(() => run(noReason));

  // Replay mismatch
  const badReplay = mk();
  assert.throws(() => run(badReplay, {
    measureFn: () => {
      const copy = structuredClone(badReplay.testDoc);
      copy.rows[1].hash = 'h-diff';
      return copy;
    },
  }));
});
