import assert from 'node:assert/strict';
import test from 'node:test';
import {summarize} from '../tools/hybrid/gf827/report.mjs';

function makeDocsAndOrders() {
 const docs = [
  // h01: +10 works on row 1 (not row 0), +5 works on row 2
  // rule tries [0, 1, 2] -> B=1 misses +10 and falls back to +5 (budget loss!), B=2 hits +10!
  // net tries [1, 0, 2] -> B=1 hits +10 immediately!
  {
   id: '621-h01',
   base: {a: 80},
   rows: [
    {cm: 10, ok: false, a: 80, extra: 0},
    {cm: 10, ok: true, a: 90, extra: 1},
    {cm: 5, ok: true, a: 85, extra: 0},
   ],
  },
  // h02: no +10 works, only +5 works on row 1
  {
   id: '621-h02',
   base: {a: 75},
   rows: [
    {cm: 10, ok: false, a: 75, extra: 0},
    {cm: 5, ok: true, a: 82, extra: 1},
   ],
  },
  // h03: nothing works -> rollback
  {
   id: '621-h03',
   base: {a: 70},
   rows: [
    {cm: 10, ok: false, a: 70, extra: 0},
    {cm: 5, ok: false, a: 70, extra: 0},
   ],
  },
 ];
 const orders = {
  '621-h01': {rule: [0, 1, 2], net: [1, 0, 2]},
  '621-h02': {rule: [0, 1], net: [0, 1]},
  '621-h03': {rule: [0, 1], net: [0, 1]},
 };
 return {docs, orders};
}

test('summarize computes full, rule/net B=1 and B=2, fallbacks, budget losses, probes, and paired S', () => {
 const {docs, orders} = makeDocsAndOrders();
 const res = summarize(docs, orders);

 assert.equal(res.houses, 3);
 assert.equal(res.full.full, 1);
 assert.equal(res.full.partial, 1);
 assert.equal(res.full.rollback, 1);
 assert.equal(res.full.meanS, 50);
 assert.ok(Math.abs(res.full.shareAbove0 - 2 / 3) < 1e-9);
 assert.equal(res.full.probes10, 4);
 assert.equal(res.full.probes5, 2);

 // B=1: rule falls back to +5 on h01, net gets +10!
 assert.equal(res.rule_1.full, 0);
 assert.equal(res.rule_1.partial, 2);
 assert.equal(res.rule_1.fallback5When10Existed, 1);
 assert.equal(res.rule_1.budgetLosses.length, 1);
 assert.equal(res.rule_1.budgetLosses[0].id, '621-h01');
 assert.equal(res.rule_1.probes10, 3);
 assert.equal(res.rule_1.probes5, 3);

 assert.equal(res.net_1.full, 1);
 assert.equal(res.net_1.partial, 1);
 assert.equal(res.net_1.fallback5When10Existed, 0);
 assert.equal(res.net_1.budgetLosses.length, 0);
 assert.equal(res.net_1.probes10, 3);
 assert.equal(res.net_1.probes5, 2);

 // B=2: both hit +10 on h01
 assert.equal(res.rule_2.full, 1);
 assert.equal(res.net_2.full, 1);

 // Paired net vs rule by S
 assert.deepEqual(res.paired.b1, {wins: 1, losses: 0, ties: 2, meanDiff: 50 / 3});
 assert.deepEqual(res.paired.b2, {wins: 0, losses: 0, ties: 3, meanDiff: 0});
});
