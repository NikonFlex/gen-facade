import assert from 'node:assert/strict';
import test from 'node:test';
import {bundleHouse, rankCandidates} from '../tools/hybrid/gf8/linked/bundle.mjs';

function makeProject(overrides = {}) {
 return {
  input: {
   plan: 'bar',
   roof: 'gable',
   material: 'plaster',
   secondary: 'slats',
   finish: 'plain',
   fixed: [[{kind: 'window', u: 2, width: 1.2, b: 0.9, t: 2.3}]],
   ...overrides,
  },
  yard: {garden: '0'},
 };
}

test('rankCandidates enforces goals > score > fewer fields and skips refused', () => {
 const cands = [
  {ok: true, goals: 1, score: 3, fields: ['a']},
  {ok: true, goals: 2, score: 0, fields: ['a', 'b', 'c', 'd']},
  {ok: false, goals: 2, score: 3, fields: ['a']},
 ];
 assert.equal(rankCandidates(cands), 1, 'goals=2 score=0 must beat goals=1 score=3');

 const tied = [
  {ok: true, goals: 1, score: 1, fields: ['a']},
  {ok: true, goals: 1, score: 2, fields: ['a', 'b']},
 ];
 assert.equal(rankCandidates(tied), 1, 'higher recommendation score wins when goals tie');

 const allBad = [{ok: false, goals: 2, score: 3, fields: ['a']}];
 assert.equal(rankCandidates(allBad), null, 'refused candidates never win');
});

test('bundleHouse merges approved roof + wood, checks drain/effects, and picks winner', () => {
 const base = makeProject();
 const woodProj = makeProject({secondary: 'wood', finish: 'entry'});
 const hipProj = makeProject({roof: 'hip'});
 const baseHash = 'BASE';

 const linkedRow = {
  id: 'h01',
  base: {hash: baseHash, signals: {checks: [0, 0, 0]}},
  jobs: [
   {
    target: 'wood',
    winner: 0,
    project: woodProj,
    trials: [
     {
      name: 'wood_entry',
      ok: true,
      met: true,
      clean: true,
      hash: 'WOOD_H',
      signals: {checks: [0, 0, 0]},
      facts: {accentMainDelta: 0.25},
     },
    ],
   },
   {
    target: 'hip',
    winner: 0,
    project: hipProj,
    trials: [
     {
      name: 'direct',
      ok: true,
      met: true,
      clean: true,
      hash: 'HIP_H',
      signals: {checks: [0, 0, 0]},
      facts: {},
     },
    ],
   },
   {target: 'shed', winner: null, project: null, trials: []},
  ],
 };

 const mkGeom = proj => ({
  c: proj.input,
  planes: proj.input.roof === 'hip' ? [[0, 0, 1], [1, 0, 1]] : [[0, 0, 1]],
  blocks: [],
  roofForm: null,
  walls: [
   {
    index: 0,
    start: [0, 0],
    end: [6, 0],
    length: 6,
    top: [[0, 3], [6, 3]],
    openings: [{kind: 'entry', u: 3, width: 1.0, b: 0, t: 2.2}],
   },
  ],
  metrics: {
   finishes: {
    exposedMain: 10,
    walls: [{wall: 0, visible: {main: 5}}],
    zones:
     proj.input.secondary === 'wood' && proj.input.finish === 'entry'
      ? [
         {
          role: 'accent',
          material: 'wood',
          exposed: 4,
          wall: 0,
          from: 2,
          to: 4,
          bottom: 0,
          top: 3,
          main: {delta: 0.25},
         },
        ]
      : [],
   },
  },
 });

 const res = bundleHouse('h01', {
  ctx: {lib: {}, house: {id: 'h01', card: {style: 1, id: 'h01'}}, project: base, base: {hash: baseHash}},
  linkedRow,
  options: (_b, target) => [{name: target === 'wood' ? 'wood_entry' : 'direct', project: target === 'wood' ? woodProj : hipProj}],
  evaluate: (_ctx, proj) => ({
   ok: true,
   reason: '',
   changed: true,
   hash: `H:${proj.input.roof}:${proj.input.secondary}`,
   signals: {checks: [0, 0, 0]},
  }),
  corpusInspect: (_lib, proj) => ({observed: {geometry: mkGeom(proj)}}),
  check31: () => {},
  outletsFn: () => [{wall: 1}],
  roofAtFn: (_src, _x, y) => (y > 0 ? 4 : 3),
 });

 // Candidates: wood, hip, hip+wood.
 assert.equal(res.candidates.length, 3);
 assert.equal(res.winner, 2);
 const best = res.candidates[res.winner];
 assert.equal(best.roof, 'hip');
 assert.equal(best.wood, true);
 assert.equal(best.ok, true);
 assert.equal(best.goals, 2);
 assert.equal(best.score, 5);
 assert.equal(best.covered, true);
 assert.equal(res.project.input.roof, 'hip');
 assert.equal(res.project.input.secondary, 'wood');
 assert.equal(res.project.input.finish, 'entry');
});

test('bundleHouse scores each zero check separately (0..5)', () => {
 const base = makeProject();
 const woodProj = makeProject({secondary: 'wood', finish: 'entry'});
 const baseHash = 'BASE';
 const linkedRow = {
  id: 'h01',
  base: {hash: baseHash, signals: {checks: [0, 1, 0]}},
  jobs: [
   {
    target: 'wood',
    winner: 0,
    project: woodProj,
    trials: [{name: 'wood_entry', ok: true, met: true, hash: 'W', signals: {checks: [0, 1, 0]}, facts: {accentMainDelta: 0.2}}],
   },
  ],
 };
 const res = bundleHouse('h01', {
  ctx: {lib: {}, house: {id: 'h01', card: {style: 1, id: 'h01'}}, project: base, base: {hash: baseHash}},
  linkedRow,
  options: () => [{name: 'wood_entry', project: woodProj}],
  evaluate: () => ({ok: true}),
  corpusInspect: () => ({
   observed: {
    geometry: {
     c: woodProj.input,
     planes: [[0, 0, 1]],
     blocks: [],
     walls: [{index: 0, start: [0, 0], end: [6, 0], length: 6, top: [[0, 3], [6, 3]], openings: [{kind: 'entry', u: 3, width: 1.0, b: 0, t: 2.2}]}],
     metrics: {
      finishes: {
       exposedMain: 10,
       walls: [{wall: 0, visible: {main: 5}}],
       zones: [{role: 'accent', material: 'wood', exposed: 4, wall: 0, from: 2, to: 4, bottom: 0, top: 3, main: {delta: 0.2}}],
      },
     },
    },
   },
  }),
  check31: () => {},
  outletsFn: () => [],
  roofAtFn: (_src, _x, y) => (y > 0 ? 4 : 3),
 });
 // 2 zero checks + 0 covered + 1 distinctAccent = 3 (out of 5).
 assert.equal(res.candidates[0].score, 3);
});

test('bundleHouse marks refused combo ok=false and selects valid single', () => {
 const base = makeProject();
 const woodProj = makeProject({secondary: 'wood', finish: 'entry'});
 const hipProj = makeProject({roof: 'hip'});
 const baseHash = 'BASE';
 const linkedRow = {
  id: 'h01',
  base: {hash: baseHash, signals: {checks: [0, 0, 0]}},
  jobs: [
   {
    target: 'wood',
    winner: 0,
    project: woodProj,
    trials: [{name: 'wood_entry', ok: true, met: true, hash: 'W', signals: {checks: [0, 0, 0]}, facts: {accentMainDelta: 0.2}}],
   },
   {
    target: 'hip',
    winner: 0,
    project: hipProj,
    trials: [{name: 'direct', ok: true, met: true, hash: 'H', signals: {checks: [0, 0, 0]}, facts: {}}],
   },
  ],
 };
 const res = bundleHouse('h01', {
  ctx: {lib: {}, house: {id: 'h01', card: {style: 1, id: 'h01'}}, project: base, base: {hash: baseHash}},
  linkedRow,
  options: (_b, target) => [{name: target === 'wood' ? 'wood_entry' : 'direct', project: target === 'wood' ? woodProj : hipProj}],
  evaluate: () => ({ok: false, reason: 'отказ проверки', changed: false, hash: '', signals: null}),
  corpusInspect: () => ({
   observed: {geometry: {c: base.input, planes: [[0, 0, 1]], blocks: [], walls: [{index: 0, start: [0, 0], end: [6, 0], length: 6, top: [[0, 3], [6, 3]], openings: []}], metrics: {finishes: {zones: []}}}},
  }),
  check31: () => {},
  outletsFn: () => [],
  roofAtFn: () => 3,
 });
 const combo = res.candidates.find(c => c.roof === 'hip' && c.wood);
 assert.equal(combo.ok, false);
 assert.equal(combo.reason, 'отказ проверки');
 assert.notEqual(res.winner, res.candidates.indexOf(combo));
});
