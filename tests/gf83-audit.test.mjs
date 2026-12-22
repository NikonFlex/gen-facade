import test from 'node:test';
import assert from 'node:assert/strict';
import {auditHouseDoc} from '../tools/hybrid/gf83/audit.mjs';

function makeBase() {
 const project = {
  input: {
   roof: 'gable',
   colors: {main: '#eeeeee', accent: '#cccccc', trim: '#222222', roof: '#111111', plinth: '#777777'},
   decor: {items: [109, 110, 111, 112, 128], required: [109]},
  },
  yard: {garden: '0'},
 };
 const rec = {outlets: 2, applied: [109, 110, 111, 112, 128], codes: [109]};
 const ctx = {
  lib: {themes: {8: {colors: {accent: '#886644'}}, 9: {colors: {accent: '#aa7733'}}}},
  project,
  base: {hash: 'base-h', signals: {checks: [0, 0, 0], outlets: 2}},
  baseCtx: {rec},
 };
 return ctx;
}

function makeFakeDeps(overrides = {}) {
 return {
  generate: (_lib, input) => ({
   c: {roof: input.roof},
   colors: {...input.colors},
   walls: [{index: 0, openings: [{kind: 'entry', u: 2.0, width: 0.9, b: 0, t: 2.4}]}],
   metrics: {
    finishes: {
     zones: [
      {
       wall: 0,
       from: 1.0,
       to: 3.0,
       bottom: 0,
       top: 3.0,
       role: 'accent',
       material: 'wood',
       exposed: 2.0,
       color: input.colors?.accent ?? '#cccccc',
      },
     ],
    },
   },
  }),
  check31: () => ({applied: [109, 111, 128]}),
  inspectDrain: () => ({covered: true, missingWalls: [], outlets: [{wall: 1, u: 1}]}),
  flow: () => ({ok: true, reason: '', missingWalls: []}),
  score: (_job, raw) => ({s: raw.facts.roofChanged ? 100 : 50, a: 100, rules: [], parts: []}),
  check: (_ctx, proj) => ({
   ok: true,
   reason: '',
   hash: proj.input.colors?.accent === '#886644' ? 'h-paint' : proj.input.roof === 'hip' ? 'h-hip' : 'h-base',
   facts: {roofChanged: proj.input.roof === 'hip', wood: true, contrast: proj.input.colors?.accent === '#886644'},
   signals: {checks: [0, 0, 0], outlets: 2},
   exception: proj.input.roof === 'hip' ? 'trim' : 'none',
  }),
  applyPatch: (base, patch) => {
   const next = structuredClone(base);
   for (const [k, v] of Object.entries(patch.input?.set ?? {})) next.input[k] = structuredClone(v);
   for (const k of patch.input?.del ?? []) delete next.input[k];
   return next;
  },
  computePatch: (base, next) => {
   const set = {};
   for (const k of Object.keys(next.input)) {
    if (JSON.stringify(base.input[k]) !== JSON.stringify(next.input[k])) set[k] = structuredClone(next.input[k]);
   }
   return {input: {set, del: []}};
  },
  ...overrides,
 };
}

function makeDocs(ctx) {
 const t0 = {
  label: 'base',
  ok: true,
  hash: 'h-base',
  facts: {roofChanged: false, wood: true, contrast: false},
  signals: {checks: [0, 0, 0], outlets: 2},
  exception: 'none',
  s: 50,
  a: 100,
  fields: [],
  patch: {input: {set: {}, del: []}},
 };
 const t1 = {
  label: 'hip+wood',
  ok: true,
  hash: 'h-hip',
  facts: {roofChanged: true, wood: true, contrast: false},
  signals: {checks: [0, 0, 0], outlets: 2},
  exception: 'trim',
  s: 100,
  a: 100,
  fields: ['input.roof'],
  patch: {input: {set: {roof: 'hip'}, del: []}},
 };
 const t2 = {
  label: 'paint 8',
  paint: 8,
  ok: true,
  hash: 'h-paint',
  facts: {roofChanged: true, wood: true, contrast: true},
  signals: {checks: [0, 0, 0], outlets: 2},
  exception: 'trim',
  s: 100,
  a: 100,
  fields: ['input.roof', 'input.colors'],
  patch: {
   input: {
    set: {
     roof: 'hip',
     colors: {...ctx.project.input.colors, accent: '#886644'},
    },
    del: [],
   },
  },
 };
 const doc = {
  id: '471-h01',
  project: structuredClone(ctx.project),
  trials: [t0, t1, t2],
  picks: {strict: 0, flow: 0, trim: 1, color: 1},
 };
 const prior = {
  project: structuredClone(ctx.project),
  jobs: [{id: 'roof', trials: [{hash: 'h-base'}], picks: {customer: 0}}],
 };
 return {doc, prior};
}

test('auditHouseDoc: проверяет strict/flow/trim/color, paint=8 и неизменность baseCtx.rec', () => {
 const ctx = makeBase();
 const {doc, prior} = makeDocs(ctx);
 const res = auditHouseDoc(ctx, doc, prior, makeFakeDeps());
 assert.deepEqual(res, {id: '471-h01', selected: 4, replayed: 2, ok: true});

 // Now include paint 8 as color winner -> replayed becomes 3
 doc.picks.color = 2;
 const t2Tie = {...doc.trials[2], fields: ['input.roof']};
 const doc2 = {...doc, trials: [doc.trials[0], {...doc.trials[1], fields: ['input.roof', 'input.z']}, t2Tie]};
 const deps2 = makeFakeDeps();
 const res2 = auditHouseDoc(ctx, doc2, prior, deps2);
 assert.deepEqual(res2, {id: '471-h01', selected: 4, replayed: 3, ok: true});
});

test('auditHouseDoc: ловит потерю кода 128, несовпадение gf82 strict и мутацию baseCtx.rec', () => {
 const ctx = makeBase();
 const {doc, prior} = makeDocs(ctx);

 // Lost code 128 on trim exception -> must throw!
 assert.throws(
  () => auditHouseDoc(ctx, doc, prior, makeFakeDeps({check31: () => ({applied: [109, 111]})})),
  /128/,
 );

 // Strict winner hash mismatch with gf82 -> must throw!
 const badPrior = structuredClone(prior);
 badPrior.jobs[0].trials[0].hash = 'OTHER';
 assert.throws(() => auditHouseDoc(ctx, doc, badPrior, makeFakeDeps()), /strict|gf82/i);

 // check mutating ctx.baseCtx.rec -> must throw!
 assert.throws(
  () =>
   auditHouseDoc(
    ctx,
    doc,
    prior,
    makeFakeDeps({
     check: (c, proj) => {
      c.baseCtx.rec.outlets = 999;
      return makeFakeDeps().check(c, proj);
     },
    }),
   ),
  /rec|мутир/i,
 );

 // Non-optimal picks -> must throw!
 const badPicks = structuredClone(doc);
 badPicks.picks.trim = 0;
 assert.throws(() => auditHouseDoc(ctx, badPicks, prior, makeFakeDeps()), /picks|оптим/i);

 // exception='both' must run flow() check and fail if flow fails
 const bothDoc = {
  ...doc,
  trials: [
   doc.trials[0],
   {...doc.trials[1], exception: 'both'},
   doc.trials[2],
  ],
 };
 assert.throws(
  () =>
   auditHouseDoc(
    ctx,
    bothDoc,
    prior,
    makeFakeDeps({
     check: (_c, proj) => ({
      ...makeFakeDeps().check(_c, proj),
      exception: proj.input.roof === 'hip' ? 'both' : 'none',
     }),
     flow: () => ({ok: false, reason: 'нет выпуска'}),
    }),
   ),
  /flow/,
 );

 // Changing decor.parts during paint must throw!
 const paintDoc = {
  ...doc,
  trials: [doc.trials[0], {...doc.trials[1], fields: ['input.roof', 'input.z']}, {...doc.trials[2], fields: ['input.roof']}],
  picks: {strict: 0, flow: 0, trim: 1, color: 2},
 };
 assert.throws(
  () =>
   auditHouseDoc(
    ctx,
    paintDoc,
    prior,
    makeFakeDeps({
     generate: (_lib, input) => ({
      ...makeFakeDeps().generate(_lib, input),
      decor: {parts: [{id: 42, color: input.colors?.accent ?? '#ccc'}]},
     }),
    }),
   ),
  /decor\.parts/,
 );
});
