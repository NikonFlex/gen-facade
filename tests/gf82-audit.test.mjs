import assert from 'node:assert/strict';
import test from 'node:test';
import {auditDoc} from '../tools/hybrid/gf82/audit.mjs';

function makeProject(overrides = {}) {
 return {
  input: {
   plan: 'bar',
   roof: 'gable',
   material: 'plaster',
   secondary: 'slats',
   finish: 'plain',
   theme: 0,
   fixed: [[{kind: 'window', u: 2, width: 1.2, b: 0.9, t: 2.3}]],
   ...overrides,
  },
  yard: {garden: '0'},
 };
}

function makeFixture({badCustomer = false, missingField = false, forbiddenField = false} = {}) {
 const base = makeProject();
 const redProj = makeProject({theme: 7});
 const roofProj = makeProject({roof: forbiddenField ? 'hip' : 'gable', theme: 7});
 const baseSig = {living: 100, privateRays: 2, light: 90, outlets: 2, checks: [0, 0, 0], applied: [11]};
 const baseFacts = {roofChanged: false, wood: false, red: false, japanese: false};

 const patchFor = id => {
  if (forbiddenField && id === 'color') return {input: {set: {roof: 'hip', theme: 7}, del: []}};
  if (id === 'roof') return {input: {set: {roof: 'hip'}, del: []}};
  if (id === 'color') return {input: {set: {theme: 7}, del: []}};
  return {yard: {set: {garden: '3'}, del: []}};
 };
 const fieldsFor = id => {
  if (forbiddenField && id === 'color') return ['input.roof', 'input.theme'];
  if (id === 'roof') return ['input.roof'];
  if (id === 'color') return ['input.theme'];
  return ['yard.garden'];
 };

 const mkJob = (id, sBest = 50, aBest = 80) => {
  const trials = [
   {
    label: 'Исходник',
    ok: true,
    hash: 'BASE_H',
    fields: [],
    patch: {},
    signals: baseSig,
    facts: baseFacts,
    s: 0,
    a: 60,
   },
   {
    label: 'Правка',
    ok: true,
    hash: 'EDIT_H',
    fields: fieldsFor(id),
    patch: patchFor(id),
    signals: baseSig,
    facts: {...baseFacts, red: true},
    s: missingField ? undefined : sBest,
    a: aBest,
   },
  ];
  const picks = {
   direct: 1,
   customer: badCustomer ? 0 : 1,
   weighted: 1,
   pareto: 1,
  };
  return {id, text: `req ${id}`, trials, picks};
 };

 const ctx = {project: base, base: {hash: 'BASE_H', signals: baseSig}};
 const doc = {
  id: '471-h01',
  project: base,
  jobs: [mkJob('roof'), mkJob('color'), mkJob('garden')],
 };
 const deps = {
  measure: (_ctx, proj) => {
   const isEdit = proj.input.theme === 7 || proj.input.roof === 'hip' || proj.yard.garden === '3';
   return {
    ok: true,
    reason: '',
    hash: isEdit ? 'EDIT_H' : 'BASE_H',
    signals: baseSig,
    facts: isEdit ? {...baseFacts, red: true} : baseFacts,
   };
  },
  score: (_job, raw) => (raw.hash === 'EDIT_H' ? {s: 50, a: 80} : {s: 0, a: 60}),
  applyPatch: (b, p) => {
   const next = structuredClone(b);
   for (const [sec, diff] of Object.entries(p)) {
    for (const [k, v] of Object.entries(diff.set ?? {})) next[sec][k] = v;
    for (const k of diff.del ?? []) delete next[sec][k];
   }
   return next;
  },
  computePatch: (b, n) => {
   const out = {};
   for (const sec of ['input', 'yard']) {
    const set = {};
    const del = [];
    for (const k of new Set([...Object.keys(b[sec]), ...Object.keys(n[sec])])) {
     if (!(k in n[sec])) del.push(k);
     else if (JSON.stringify(b[sec][k]) !== JSON.stringify(n[sec][k])) set[k] = n[sec][k];
    }
    if (Object.keys(set).length || del.length) out[sec] = {set, del};
   }
   return out;
  },
 };
 return {doc, ctx, deps, redProj, roofProj};
}

test('auditDoc passes valid 3-job 4-method doc and counts unique replayed', () => {
 const {doc, ctx, deps} = makeFixture();
 const res = auditDoc(doc, ctx, deps);
 assert.deepEqual(res, {id: '471-h01', selected: 12, replayed: 3, ok: true});
});

test('auditDoc rejects suboptimal customer, missing fields, and forbidden fields', () => {
 const f1 = makeFixture({badCustomer: true});
 assert.throws(() => auditDoc(f1.doc, f1.ctx, f1.deps), /customer/i);

 const f2 = makeFixture({missingField: true});
 assert.throws(() => auditDoc(f2.doc, f2.ctx, f2.deps), /missing|s/i);

 const f3 = makeFixture({forbiddenField: true});
 assert.throws(() => auditDoc(f3.doc, f3.ctx, f3.deps), /forbidden|запрещ/i);
});
