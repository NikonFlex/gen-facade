import test from 'node:test';
import assert from 'node:assert/strict';
import {changedDecorCodes, localizeHouseDoc} from '../tools/hybrid/gf83/local.mjs';

function makeDoc() {
 const project = {
  input: {
   roof: 'gable',
   colors: {main: '#eee', accent: '#ccc', trim: '#222', roof: '#111', plinth: '#777'},
  },
 };
 const t0 = {
  label: 'base',
  ok: true,
  hash: 'h-base',
  s: 50,
  a: 100,
  exception: 'none',
  fields: [],
  patch: {input: {set: {}, del: []}},
 };
 const t1 = {
  label: 'hip+wood',
  ok: true,
  hash: 'h-hip',
  s: 100,
  a: 90,
  exception: 'trim',
  fields: ['input.roof'],
  patch: {input: {set: {roof: 'hip'}, del: []}},
 };
 const t2 = {
  label: 'Вставка · Сосна',
  paint: 8,
  ok: true,
  hash: 'h-p8',
  s: 100,
  a: 100,
  exception: 'trim',
  fields: ['input.roof', 'input.colors'],
  patch: {input: {set: {roof: 'hip', colors: {...project.input.colors, accent: '#886644'}}, del: []}},
  facts: {contrast: true},
  signals: {checks: [0, 0, 0]},
  rules: [{id: 'contrast', pass: true}],
  parts: [{id: 'wood', score: 50}],
 };
 return {
  id: '471-h11',
  project,
  trials: [t0, t1, t2],
  picks: {strict: 0, flow: 0, trim: 1, color: 2},
 };
}

function mkGeom(accent, parts) {
 return {
  colors: {main: '#eee', accent, trim: '#222', roof: '#111', plinth: '#777'},
  walls: [{index: 0, openings: [{kind: 'entry', u: 2.0, width: 0.9, b: 0, t: 2.4}]}],
  decor: {parts},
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
      color: accent,
     },
    ],
   },
  },
 };
}

test('changedDecorCodes: находит затронутые коды деталей декора', () => {
 const before = [
  {id: 109, color: '#222', wall: 0},
  {id: 42, color: '#ccc', wall: 1},
 ];
 const after = [
  {id: 109, color: '#222', wall: 0},
  {id: 42, color: '#886644', wall: 1},
  {id: 71, color: '#886644', wall: 2},
 ];
 assert.deepEqual(changedDecorCodes(before, after), [42, 71]);
 assert.deepEqual(changedDecorCodes(before, structuredClone(before)), []);
});

test('localizeHouseDoc: отклоняет paint при задетом decor.parts и перевыбирает picks через rank', () => {
 const doc = makeDoc();
 const ctx = {lib: {}, project: doc.project};
 const deps = {
  applyPatch: (base, patch) => {
   const next = structuredClone(base);
   for (const [k, v] of Object.entries(patch.input?.set ?? {})) next.input[k] = structuredClone(v);
   return next;
  },
  generate: (_lib, input) =>
   input.colors?.accent === '#886644'
    ? mkGeom('#886644', [{id: 42, color: '#886644', wall: 1}])
    : mkGeom('#ccc', [{id: 42, color: '#ccc', wall: 1}]),
 };

 const {doc: out, rejected} = localizeHouseDoc(ctx, doc, deps);
 assert.equal(rejected, 1);
 assert.equal(out.trials.length, 3);
 const p = out.trials[2];
 assert.equal(p.label, 'Вставка · Сосна');
 assert.equal(p.paint, 8);
 assert.deepEqual(p.fields, ['input.roof', 'input.colors']);
 assert.equal(p.ok, false);
 assert.equal(p.reason, 'shared-accent');
 assert.equal(p.exception, 'none');
 assert.equal(p.strictReason, '');
 assert.equal(p.evidence.flow, null);
 assert.deepEqual(p.evidence.lost, []);
 assert.match(p.evidence.note, /42/);
 assert.deepEqual(p.issues, [p.evidence.note]);
 assert.equal(p.hash, '');
 assert.equal(p.s, null);
 assert.equal(p.a, null);
 assert.equal(p.facts, null);
 assert.equal(p.signals, null);
 assert.equal(p.patch, null);
 assert.deepEqual(p.rules, []);
 assert.deepEqual(p.parts, []);
 // picks.color fell back from 2 to 1 (hip+wood)!
 assert.equal(out.picks.color, 1);
});

test('localizeHouseDoc: оставляет paint ok при чистых decor.parts и изолированной зоне входа', () => {
 const doc = makeDoc();
 const ctx = {lib: {}, project: doc.project};
 const deps = {
  applyPatch: (base, patch) => {
   const next = structuredClone(base);
   for (const [k, v] of Object.entries(patch.input?.set ?? {})) next.input[k] = structuredClone(v);
   return next;
  },
  generate: (_lib, input) =>
   input.colors?.accent === '#886644'
    ? mkGeom('#886644', [{id: 109, color: '#222', wall: 0}])
    : mkGeom('#ccc', [{id: 109, color: '#222', wall: 0}]),
 };
 const {doc: out, rejected} = localizeHouseDoc(ctx, doc, deps);
 assert.equal(rejected, 0);
 assert.equal(out.trials[2].ok, true);
 assert.equal(out.picks.color, 2);
});
