import test from 'node:test';
import assert from 'node:assert/strict';
import {buildSummary} from '../tools/hybrid/gf8/linked/summary.mjs';

function makeFixture() {
 const ids = ['h01', 'h02'];
 const rowsMap = {
  h01: {
   id: 'h01',
   jobs: [
    {
     target: 'gable',
     winner: 0,
     trials: [{name: 'direct', ok: true, met: true, clean: true, changedFields: ['input.roof']}],
    },
    {
     target: 'hip',
     winner: null,
     trials: [
      {name: 'direct', ok: false, met: false, clean: false, reason: 'свет', changedFields: []},
      {name: 'opt1', ok: false, met: false, clean: false, reason: 'outlets', changedFields: []},
      {name: 'opt2', ok: false, met: false, clean: false, reason: 'outlets', changedFields: []},
     ],
    },
    {
     target: 'wood',
     winner: 0,
     trials: [{name: 'direct', ok: true, met: true, clean: false, changedFields: ['input.finish']}],
    },
   ],
  },
  h02: {
   id: 'h02',
   jobs: [
    {
     target: 'gable',
     winner: null,
     trials: [{name: 'direct', ok: false, met: false, clean: false, reason: 'applied', changedFields: []}],
    },
   ],
  },
 };

 const drainMap = {
  h01: {
   id: 'h01',
   rows: [
    {
     target: 'hip',
     index: 1,
     before: {covered: true, outlets: [{wall: 1, u: 2}]},
     after: {covered: false, outlets: []},
    },
   ],
  },
  h02: {id: 'h02', rows: []},
 };

 const bundleMap = {
  h01: {
   id: 'h01',
   winner: 2,
   candidates: [
    {roof: null, wood: true, ok: true, goals: 1, score: 3, checks: [0, 0, 0], covered: false, fields: ['a']},
    {roof: 'gable', wood: false, ok: true, goals: 1, score: 4, checks: [0, 0, 0], covered: true, fields: ['b']},
    {roof: 'gable', wood: true, ok: true, goals: 2, score: 5, checks: [0, 0, 0], covered: true, fields: ['a', 'b', 'c']},
    {roof: 'hip', wood: true, ok: true, goals: 2, score: 3, checks: [1, 0, 0], covered: false, fields: ['a']},
   ],
  },
  h02: {
   id: 'h02',
   winner: 0,
   candidates: [
    {roof: 'gable', wood: false, ok: true, goals: 1, score: 4, checks: [0, 0, 0], covered: true, fields: ['a']},
   ],
  },
 };

 const audit = {
  housesCount: 2,
  totals: {jobs: 4, directMet: 2, linkedMet: 2, clean: 1, trials: 6, newSuccesses: 0, refusals: 4},
  byTarget: {
   flat: {jobs: 0, directMet: 0, linkedMet: 0, clean: 0, trials: 0, newSuccesses: 0, refusals: 0},
   shed: {jobs: 0, directMet: 0, linkedMet: 0, clean: 0, trials: 0, newSuccesses: 0, refusals: 0},
   hip: {jobs: 1, directMet: 0, linkedMet: 0, clean: 0, trials: 3, newSuccesses: 0, refusals: 3},
   gable: {jobs: 2, directMet: 1, linkedMet: 1, clean: 1, trials: 2, newSuccesses: 0, refusals: 1},
   wood: {jobs: 1, directMet: 1, linkedMet: 1, clean: 0, trials: 1, newSuccesses: 0, refusals: 0},
  },
  houses: [{id: 'h01'}, {id: 'h02'}],
 };

 return {ids, rowsMap, drainMap, bundleMap, audit};
}

test('buildSummary: сверяет audit, drain, bundle и пересчитывает без score', () => {
 const fx = makeFixture();
 const s = buildSummary(fx);
 assert.equal(s.housesCount, 2);
 assert.equal(s.linked.totals.directMet, 2);
 assert.equal(s.linked.totals.linkedMet, 2);
 assert.equal(s.linked.totals.directClean, 1);
 assert.equal(s.linked.totals.clean, 1);

 // Drain
 assert.equal(s.drain.expectedJobs, 1);
 assert.equal(s.drain.checkedRows, 1);
 assert.equal(s.drain.beforeCovered, 1);
 assert.equal(s.drain.afterCovered, 0);
 assert.equal(s.drain.zeroOutletsBefore, 0);
 assert.equal(s.drain.zeroOutletsAfter, 1);
 assert.equal(s.drain.byTarget.hip.checkedRows, 1);

 // Bundle: h01 picks candidate 2 (goals=2, score=5, 3 fields); WITHOUT score picks candidate 3 (goals=2, 1 field)!
 assert.equal(s.bundle.full, 1);
 assert.equal(s.bundle.partial, 1);
 assert.equal(s.bundle.none, 0);
 assert.equal(s.bundle.goalsAchieved, 3);
 assert.equal(s.bundle.goalsPossible, 4);
 assert.equal(s.bundle.combosTotal, 2);
 assert.equal(s.bundle.combosOk, 2);
 assert.equal(s.bundle.changedWithoutScore, 1);
 assert.equal(s.bundle.fullClean, 1);
 assert.equal(s.bundle.fullCleanCovered, 1);
 assert.equal(s.bundle.cleanCoveredAll, 2);
 assert.deepEqual(s.bundle.fullIds, ['h01']);
});

test('buildSummary: ловит несовпадение audit, неверный индекс drain и плохой winner bundle', () => {
 // Mismatched audit totals
 const fx1 = makeFixture();
 fx1.audit.totals.linkedMet = 99;
 assert.throws(() => buildSummary(fx1), /audit/i);

 // Drain pointing to wrong trial index (2 instead of first 'outlets' = 1)
 const fx2 = makeFixture();
 fx2.drainMap.h01.rows[0].index = 2;
 assert.throws(() => buildSummary(fx2), /drain|index/i);

 // Bundle winner does not match rankCandidates
 const fx3 = makeFixture();
 fx3.bundleMap.h01.winner = 0;
 assert.throws(() => buildSummary(fx3), /winner/i);

 // Bundle winner pointing to rejected candidate
 const fx4 = makeFixture();
 fx4.bundleMap.h01.candidates[2].ok = false;
 assert.throws(() => buildSummary(fx4), /winner/i);
});
