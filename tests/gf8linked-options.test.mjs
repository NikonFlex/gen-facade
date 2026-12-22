import assert from 'node:assert/strict';
import test from 'node:test';
import {options} from '../tools/hybrid/gf8/linked/options.mjs';

function makeProject(overrides = {}) {
 return {
  input: {
   plan: 'wing',
   width: 12,
   depth: 8,
   floors: 2,
   level: 3.2,
   roof: 'gable',
   gableForm: 'compound',
   rise: 2.0,
   order: 'gable',
   fold: 0.2,
   secondary: 'slats',
   finish: 'plain',
   decor: {items: [11], required: [11], forbid: [110, 114, 127]},
   ...overrides,
  },
  yard: {garden: '0'},
 };
}

test('wood returns direct and secondary_wood + finish_entry without mutating base', () => {
 const base = makeProject({roof: 'gable', gableForm: null, order: 'entry', fold: 0});
 const snap = JSON.stringify(base);
 const list = options(base, 'wood');
 assert.equal(JSON.stringify(base), snap);
 assert.equal(list[0].name, 'direct');
 assert.equal(list[0].project.input.secondary, 'wood');
 assert.equal(list[0].project.input.finish, 'plain');
 assert.equal(list.length, 2);
 assert.equal(list[1].project.input.secondary, 'wood');
 assert.equal(list[1].project.input.finish, 'entry');
});

test('hip on complex plan removes stale order=gable, offers compound, respects forbid', () => {
 const base = makeProject({plan: 'wing', roof: 'gable', gableForm: 'compound', order: 'gable', rise: 0});
 const list = options(base, 'hip');
 assert.ok(list.length >= 2 && list.length <= 5);
 assert.equal(list[0].name, 'direct');
 assert.equal(list[0].project.input.roof, 'hip');
 assert.ok(list.some(v => v.project.input.gableForm === 'compound' && v.project.input.rise > 0));
 assert.ok(list.some(v => v.project.input.order === 'entry'));
 for (const v of list) {
  assert.deepEqual(v.project.input.decor.forbid, [110, 114, 127]);
  assert.deepEqual(v.project.input.decor.required, [11]);
  assert.ok(v.project.input.decor.items.includes(11));
  assert.ok(!v.project.input.decor.items.includes(114), 'never add chimney without request');
  assert.ok(!v.project.input.decor.items.includes(110), 'never add forbidden code');
 }
});

test('gable clears stale compound and flat switches order away from gable without forbidden decor', () => {
 const baseGable = makeProject({roof: 'hip', gableForm: 'compound', order: 'entry', rise: 0});
 const gableOpts = options(baseGable, 'gable');
 assert.equal(gableOpts[0].name, 'direct');
 assert.ok(gableOpts.length <= 5);
 assert.ok(gableOpts.some(v => v.project.input.gableForm === undefined && v.project.input.rise > 0));
 const decorOpt = gableOpts.find(v => v.name === 'compat_decor');
 assert.ok(decorOpt);
 for (const code of [116, 117, 118, 119]) {
  assert.ok(decorOpt.project.input.decor.items.includes(code), `missing drainage code ${code}`);
 }

 // Complex plan detected by input.points length > 4 even when plan === 'bar'.
 const ptsComplex = makeProject({
  plan: 'bar',
  points: [[0, 0], [1, 0], [1, 0.5], [0.5, 0.5], [0.5, 1], [0, 1]],
  roof: 'gable',
  gableForm: null,
  order: 'entry',
 });
 const hipOpts = options(ptsComplex, 'hip');
 assert.ok(hipOpts.some(v => v.project.input.gableForm === 'compound'));

 // From flat roof with unused rise=0.4, coupled options must set DEFAULT_RISE=1.6.
 const fromFlat = makeProject({
  plan: 'wing',
  roof: 'flat',
  gableForm: null,
  rise: 0.4,
  order: 'entry',
  fold: 0.2,
 });
 const flatToHip = options(fromFlat, 'hip');
 assert.equal(flatToHip[0].name, 'direct');
 const cnf = flatToHip.find(v => v.name === 'compound_no_fold');
 const cd = flatToHip.find(v => v.name === 'compat_decor');
 assert.ok(cnf && cd);
 assert.equal(cnf.project.input.rise, 1.6);
 assert.equal(cd.project.input.rise, 1.6);
 assert.equal(cd.project.input.fold, 0);
 assert.equal(cd.project.input.gableForm, 'compound');

 const baseFlat = makeProject({roof: 'gable', order: 'gable', decor: {items: [11], forbid: [127]}});
 const flatOpts = options(baseFlat, 'flat');
 assert.equal(flatOpts[0].name, 'direct');
 assert.ok(flatOpts.some(v => v.project.input.order === 'entry'));
 for (const v of flatOpts) {
  assert.ok(!v.project.input.decor.items.includes(127), 'must respect forbid=127');
 }
});

test('options deduplicates, rejects unknown target, and caps at 5', () => {
 const base = makeProject();
 assert.throws(() => options(base, 'pyramid'), Error);
 const list = options(base, 'shed');
 const seen = new Set(list.map(x => JSON.stringify(x.project)));
 assert.equal(seen.size, list.length);
 assert.ok(list.length <= 5);
});
