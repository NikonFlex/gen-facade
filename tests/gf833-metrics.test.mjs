import assert from 'node:assert/strict';
import test from 'node:test';
import {reliability, summarize} from '../tools/hybrid/gf833/metrics.mjs';

const okRow = (a, extra = 0, shifts = [], sills = []) => ({
 ok: true,
 a,
 extra,
 shifts,
 sills,
 loss: 0,
 shadow: 0,
 third: 0,
});
const failRow = () => ({ok: false});

test('summarize reuses gf832, adds controlVsOld, and computes second-stage metrics', () => {
 const cases = [
  {
   id: 'h01',
   baseA: 80,
   methods: {
    old: {row: null, attempts: 2, second: [failRow()]},
    rule: {row: null, attempts: 2, second: [failRow()]},
    control: {row: okRow(85, 0), attempts: 2, second: [okRow(85, 0)]},
    net: {row: okRow(90, 0), attempts: 2, second: [okRow(90, 0)]},
    best: {row: okRow(90, 0), attempts: 3, second: []},
   },
  },
  {
   id: 'h02',
   baseA: 70,
   methods: {
    old: {row: okRow(75, 0), attempts: 1, second: []},
    rule: {row: okRow(75, 0), attempts: 1, second: []},
    control: {row: okRow(75, 0), attempts: 1, second: []},
    net: {row: okRow(75, 0), attempts: 1, second: []},
    best: {row: okRow(75, 0), attempts: 1, second: []},
   },
  },
  {
   id: 'h03',
   baseA: 60,
   methods: {
    old: {row: null, attempts: 2, second: [failRow()]},
    rule: {row: okRow(65, 1), attempts: 2, second: [okRow(65, 1)]},
    control: {row: null, attempts: 2, second: [failRow()]},
    net: {row: okRow(70, 0), attempts: 2, second: [okRow(70, 0)]},
    best: {row: okRow(70, 0), attempts: 2, second: []},
   },
  },
 ];

 const out = summarize(cases);
 assert.equal(out.houses, 3);
 // controlVsOld: h01 win, h02/h03 ties
 assert.deepEqual(out.paired.controlVsOld.wins, ['h01']);
 assert.deepEqual(out.paired.controlVsOld.losses, []);
 assert.equal(out.paired.controlVsOld.ties, 2);

 // secondStage netVsControl: affected h01 and h03; firstExtra wins on h03
 const sc = out.secondStage.netVsControl;
 assert.deepEqual(sc.affectedIds, ['h01', 'h03']);
 assert.equal(sc.firstExtra.houses, 2);
 assert.deepEqual(sc.firstExtra.wins, ['h03']);
 assert.deepEqual(sc.firstExtra.losses, []);
 assert.equal(sc.firstExtra.bothOk, 1);
 assert.equal(sc.firstExtra.neitherOk, 0);
});

test('reliability computes row-weighted and house-weighted Brier scores', () => {
 const docs = [
  {id: 'h1', rows: [{ok: true}, {ok: false}]},
  {id: 'h2', rows: [{ok: true}]},
  {id: 'h3', rows: []},
 ];
 const scores = {
  h1: [{ok: 0.8}, {ok: 0.2}], // errors: 0.04, 0.04 -> mean 0.04
  h2: [{ok: 0.5}], // error: 0.25 -> mean 0.25
  h3: [],
 };
 const rel = reliability(docs, scores);
 assert.equal(rel.rows, 3);
 assert.equal(rel.houses, 2);
 assert.ok(Math.abs(rel.rowBrier - (0.04 + 0.04 + 0.25) / 3) < 1e-12);
 assert.ok(Math.abs(rel.houseBrier - (0.04 + 0.25) / 2) < 1e-12);

 // Reject length mismatch
 assert.throws(() => reliability([{id: 'h1', rows: [{ok: true}]}], {h1: []}), /несовпаден|длин/i);
});
