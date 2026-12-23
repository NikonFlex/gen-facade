import assert from 'node:assert/strict';
import test from 'node:test';
import {summarize} from '../tools/hybrid/gf832/metrics.mjs';

function r(a, extra, shifts = [], sills = [], loss = 0, shadow = 0, third = 0) {
 return {a, extra, shifts, sills, loss, shadow, third};
}

test('summarize computes per-method metrics and paired common-cost comparisons', () => {
 const cases = [
  {
   id: 'h01',
   baseA: 80,
   methods: {
    old: {row: null, attempts: 1},
    rule: {row: r(85, 1, [0.1], [0], 0.001, 0, 0), attempts: 2},
    net: {row: r(90, 0, [0], [0], 0, 0, 0), attempts: 1},
    control: {row: r(88, 0, [0.05], [0.05], 0, 0, 0), attempts: 1},
    best: {row: r(90, 0, [0], [0], 0, 0, 0), attempts: 3},
   },
  },
  {
   id: 'h02',
   baseA: 70,
   methods: {
    old: {row: r(75, 0, [0], [0], 0, 0, 0), attempts: 1},
    rule: {row: null, attempts: 2},
    net: {row: r(80, 0, [0.1], [0.05], 0, 0.002, 0), attempts: 2},
    control: {row: r(80, 0, [0.1], [0.05], 0, 0, 0), attempts: 2},
    best: {row: r(80, 0, [0.1], [0.05], 0, 0, 0), attempts: 4},
   },
  },
  {
   id: 'h03',
   baseA: 60,
   methods: {
    old: {row: null, attempts: 1},
    rule: {row: null, attempts: 1},
    net: {row: null, attempts: 1},
    control: {row: null, attempts: 1},
    best: {row: null, attempts: 1},
   },
  },
 ];

 const out = summarize(cases);
 assert.equal(out.houses, 3);

 // net: 2 full (h01, h02); meanA = (90+80+60)/3; withoutAllThree = 1 (h01)
 assert.equal(out.methods.net.full, 2);
 assert.deepEqual(out.methods.net.fullIds, ['h01', 'h02']);
 assert.ok(Math.abs(out.methods.net.meanA - 230 / 3) < 1e-9);
 assert.equal(out.methods.net.extra, 0);
 assert.equal(out.methods.net.withoutExtra, 2);
 assert.equal(out.methods.net.withoutShift, 1);
 assert.equal(out.methods.net.withoutSill, 1);
 assert.equal(out.methods.net.withoutAllThree, 1);
 assert.equal(out.methods.net.attempts, 4);
 assert.equal(out.methods.net.maxLoss, 0.002);

 // netVsRule: h02 win, h01 tie (both ok, net cheaper), h03 tie (both null)
 assert.deepEqual(out.paired.netVsRule.wins, ['h02']);
 assert.deepEqual(out.paired.netVsRule.losses, []);
 assert.equal(out.paired.netVsRule.ties, 2);
 assert.equal(out.paired.netVsRule.common, 1);
 assert.equal(out.paired.netVsRule.costBetter, 1);
 assert.equal(out.paired.netVsRule.costEqual, 0);
 assert.equal(out.paired.netVsRule.costWorse, 0);

 // netVsControl: common h01 (net cheaper), h02 (equal)
 assert.equal(out.paired.netVsControl.common, 2);
 assert.equal(out.paired.netVsControl.costBetter, 1);
 assert.equal(out.paired.netVsControl.costEqual, 1);
 assert.equal(out.paired.netVsControl.costWorse, 0);
});
