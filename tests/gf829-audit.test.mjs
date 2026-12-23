import test from 'node:test';
import assert from 'node:assert/strict';
import {auditHouse} from '../tools/hybrid/gf829/audit.mjs';

function makeFixture(id = '641-h01') {
  const item = {id, key: 'poly-641'};
  const menuRows = [
    {cm: 10, changes: [[0, 0]], shifts: [0], extra: 0, repair: null, features: {extra: 0, risk_has_sites: 0}, rule: 20},
    {cm: 10, changes: [[0, 0]], shifts: [0], extra: 0, repair: {walls: [0], spacing: true}, features: {extra: 0, risk_has_sites: 0}, rule: 10},
    {cm: 10, changes: [[0, 0], [0, 1]], shifts: [0, 0], extra: 1, repair: null, features: {extra: 1, risk_has_sites: 0}, rule: 50},
  ];
  const menuDoc = {id, key: item.key, total: 4, blocked: {'зазор': 1}, geometries: 2, rows: menuRows};
  // extra asc, then rule desc -> [0 (e0,r20), 1 (e0,r10), 2 (e1,r50)]
  // extra asc, then scores.ok desc -> [1 (e0,0.9), 0 (e0,0.3), 2 (e1,0.99)]
  const scores = [{ok: 0.3, decor: 0.7}, {ok: 0.9, decor: 0.1}, {ok: 0.99, decor: 0.01}];
  const order = {rule: [0, 1, 2], net: [1, 0, 2]};
  const base = {a: 80, hash: 'h-base', rays: 4};
  const testRows = [
    {...menuRows[0], ok: false, reason: 'Потеря света'},
    {...menuRows[1], ok: true, reason: '', a: 90, hash: 'h-1', rays: 4, loss: 0, shadow: 0, third: 0, flags: [...Array(9).fill(true), false, null, null]},
    {...menuRows[2], ok: true, reason: '', a: 90, hash: 'h-2', rays: 3, loss: 0, shadow: 0, third: 0, flags: [...Array(9).fill(true), false, null, null]},
  ];
  const testDoc = {...menuDoc, base, rows: testRows};
  return {item, menuDoc, testDoc, scores, order};
}

test('replays unique top-1 of rule (fail) and net (ok) using clean menu rows', () => {
  const {item, menuDoc, testDoc, scores, order} = makeFixture();
  let seenInputRows = null;
  const res = auditHouse({
    item, menuDoc, testDoc, scores, order,
    menuFn: () => structuredClone(menuDoc),
    enrichFn: (_it, d) => d,
    measureFn: (_it, subDoc) => {
      seenInputRows = structuredClone(subDoc.rows);
      // Verify clean rows (no ok/reason) passed to measure
      for (const r of subDoc.rows) {
        assert.equal('ok' in r, false);
        assert.equal('reason' in r, false);
      }
      return {base: structuredClone(testDoc.base), rows: [structuredClone(testDoc.rows[0]), structuredClone(testDoc.rows[1])]};
    },
  });
  assert.deepEqual(res, {id: item.id, ok: true, replayed: 2});
  assert.equal(seenInputRows.length, 2);
});

test('replays once when rule and net share top-1, and zero times for empty menu', () => {
  const f = makeFixture('641-h02');
  f.scores[0].ok = 0.95;
  f.order.net = [0, 1, 2];
  let calls = 0;
  const res = auditHouse({
    ...f,
    menuFn: () => structuredClone(f.menuDoc),
    enrichFn: (_it, d) => d,
    measureFn: () => {
      calls += 1;
      return {base: structuredClone(f.testDoc.base), rows: [structuredClone(f.testDoc.rows[0])]};
    },
  });
  assert.deepEqual(res, {id: f.item.id, ok: true, replayed: 1});
  assert.equal(calls, 1);

  const empty = {
    item: {id: '641-h03', key: 'k3'},
    menuDoc: {id: '641-h03', key: 'k3', total: 0, blocked: {}, geometries: 0, rows: []},
    testDoc: {id: '641-h03', key: 'k3', total: 0, blocked: {}, geometries: 0, base: {a: 80, hash: 'h-b', rays: 2}, rows: []},
    scores: [],
    order: {rule: [], net: []},
  };
  const resEmpty = auditHouse({
    ...empty,
    menuFn: () => structuredClone(empty.menuDoc),
    enrichFn: (_it, d) => d,
    measureFn: () => { throw new Error('Should not replay empty'); },
  });
  assert.deepEqual(resEmpty, {id: '641-h03', ok: true, replayed: 0});
});

test('rejects leaked labels, bad order/scores, violated constraints, missing reason, and replay mismatch', () => {
  const run = (f, overrides = {}) => auditHouse({
    ...f,
    menuFn: () => structuredClone(f.menuDoc),
    enrichFn: (_it, d) => d,
    measureFn: () => ({base: structuredClone(f.testDoc.base), rows: [structuredClone(f.testDoc.rows[0]), structuredClone(f.testDoc.rows[1])]}),
    ...overrides,
  });

  // Leaked label in menuDoc
  const leak = makeFixture();
  leak.menuDoc.rows[0].ok = false;
  assert.throws(() => run(leak));

  // enrich(item, menu(item)) mismatch
  const badEnrich = makeFixture();
  assert.throws(() => run(badEnrich, {enrichFn: (_it, d) => ({...d, total: 99})}));

  // Wrong net order (ignored extra asc)
  const badOrder = makeFixture();
  badOrder.order.net = [2, 1, 0];
  assert.throws(() => run(badOrder));

  // Invalid score probability
  const badScore = makeFixture();
  badScore.scores[0].decor = NaN;
  assert.throws(() => run(badScore));

  // Violated third light loss
  const badThird = makeFixture();
  badThird.testDoc.rows[1].third = 0.02;
  assert.throws(() => run(badThird));

  // Missing flags on ok row
  const badFlags = makeFixture();
  badFlags.testDoc.rows[1].flags = [];
  assert.throws(() => run(badFlags));

  const badFirst = makeFixture();
  badFirst.testDoc.rows[1].flags[0] = null;
  assert.throws(() => run(badFirst));
  const badGrade = makeFixture();
  badGrade.testDoc.rows[1].a = 95;
  assert.throws(() => run(badGrade));

  // Empty reason on failed row
  const noReason = makeFixture();
  noReason.testDoc.rows[0].reason = '   ';
  assert.throws(() => run(noReason));

  // Replay mismatch on failed top-1
  const badReplay = makeFixture();
  assert.throws(() => run(badReplay, {
    measureFn: () => ({
      base: structuredClone(badReplay.testDoc.base),
      rows: [{...structuredClone(badReplay.testDoc.rows[0]), reason: 'Другая причина'}, structuredClone(badReplay.testDoc.rows[1])],
    }),
  }));
});
