import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import test from 'node:test';
import {auditHouseDoc} from '../tools/hybrid/gf84/audit.mjs';

function makePatch(set = {}, del = []) {
 return {input: {set: structuredClone(set), del: [...del]}};
}

function applyPatch(project, patch) {
 const next = structuredClone(project);
 for (const k of patch?.input?.del ?? []) delete next.input[k];
 for (const [k, v] of Object.entries(patch?.input?.set ?? {})) next.input[k] = structuredClone(v);
 return next;
}

function computePatch(base, next) {
 const set = {};
 const del = [];
 for (const k of Object.keys(base.input)) {
  if (!(k in next.input)) del.push(k);
 }
 for (const [k, v] of Object.entries(next.input)) {
  if (JSON.stringify(base.input[k]) !== JSON.stringify(v)) set[k] = structuredClone(v);
 }
 return {input: {set, del}};
}

function makeFixture({vent = true, tint = true, roof = 'flat', withPriorAccent = false} = {}) {
 const baseColors = {main: '#d8d0c8', accent: '#c0a080', plinth: '#606060', trim: '#202020', roof: '#303030'};
 const priorColors = withPriorAccent ? {...baseColors, accent: '#c29864'} : baseColors;
 const ctx = {
  lib: {
   themes: {
    8: {colors: {accent: '#c29864'}},
    9: {colors: {accent: '#b07c45'}},
   },
  },
  project: {
   input: {
    roof,
    rise: 0.4,
    finish: 'entry',
    secondary: 'wood',
    colors: structuredClone(baseColors),
    decor: {items: [127, 128]},
   },
  },
  base: {signals: {living: 300}},
  baseCtx: {rec: {applied: [127, 128], codes: []}},
 };

 const priorPatch = withPriorAccent ? makePatch({colors: priorColors}) : makePatch({});
 const priorDoc = {
  id: '471-h01',
  picks: {color: 0},
  trials: [{ok: true, hash: 'h-prior', patch: priorPatch}],
 };

 const trials = [
  {
   phase: 'base',
   ok: true,
   hash: 'h-base',
   s: 0,
   a: 80,
   fields: [],
   patch: makePatch({}),
   facts: {roofChanged: false, wood: false},
   signals: {outlets: 2},
   exception: 'none',
  },
  {
   phase: 'prior',
   ok: true,
   hash: 'h-prior',
   s: 50,
   a: 80,
   fields: withPriorAccent ? ['input.colors'] : [],
   patch: priorPatch,
   facts: {roofChanged: false, wood: true},
   signals: {outlets: 2},
   exception: 'none',
  },
 ];

 if (vent) {
  trials.push({
   phase: 'vent',
   ok: true,
   hash: 'h-vent',
   s: 100,
   a: 85,
   fields: ['input.roof', 'input.rise', 'input.gf84Vent'],
   patch: makePatch({roof: 'gable', rise: 1.3, gf84Vent: true}),
   facts: {roofChanged: true, wood: true},
   signals: {outlets: 2},
   exception: 'vent',
   evidence: {
    originalException: 'flow',
    vents: {ok: true, reason: ''},
    flow: {ok: true, reason: ''},
   },
  });
 }
 if (tint) {
  const tintSet = vent
   ? {roof: 'gable', rise: 1.3, gf84Vent: true, gf84Tint: 9}
   : {gf84Tint: 9};
  trials.push({
   phase: 'tint',
   ok: true,
   hash: 'h-tint',
   s: 100,
   a: 95,
   fields: Object.keys(tintSet).map(k => 'input.' + k),
   patch: makePatch(tintSet),
   facts: {roofChanged: vent, wood: true},
   signals: {outlets: 2},
   exception: vent ? 'vent' : 'none',
   evidence: vent
    ? {
       originalException: 'flow',
       vents: {ok: true, reason: ''},
       flow: {ok: true, reason: ''},
       tint: {ok: true, reason: '', before: 0.06, after: 0.25},
      }
    : {
       tint: {ok: true, reason: '', before: 0.06, after: 0.25},
      },
  });
 }

 const picks = {
  prior: 1,
  rise: 1,
  vent: vent ? 2 : 1,
  tint: tint ? (vent ? 3 : 2) : (vent ? 2 : 1),
 };

 const doc = {id: '471-h01', project: structuredClone(ctx.project), trials, picks};

 const byHash = new Map(trials.map(t => [t.hash, t]));
 const seenCheckCtx = [];
 const deps = {
  applyPatch,
  computePatch,
  generate: (_lib, input) => ({input, decor: {parts: []}, metrics: {finishes: {zones: []}}}),
  check31: h => ({applied: h.input.gf84Vent ? [109, 111, 116, 117, 118, 119, 128] : [127, 128]}),
  gate: (rec, _decor, applied) => (rec.applied.includes(127) && applied.includes(128) ? '' : 'gate fail'),
  flow: () => ({ok: true, reason: ''}),
  verifyVents: () => ({ok: true, reason: ''}),
  verifyTint: () => ({ok: true, reason: '', before: 0.06, after: 0.25}),
  check: (checkCtx, project) => {
   seenCheckCtx.push(structuredClone(checkCtx));
   const key = project.input.gf84Tint
    ? 'h-tint'
    : project.input.gf84Vent
     ? 'h-vent'
     : 'h-prior';
   const t = byHash.get(key) ?? trials[1];
   return {
    ok: true,
    reason: '',
    hash: t.hash,
    facts: structuredClone(t.facts),
    signals: structuredClone(t.signals),
    exception: t.phase === 'vent' || (t.phase === 'tint' && vent) ? 'flow' : t.exception,
   };
  },
  score: (_jobId, raw) => {
   const t = byHash.get(raw.hash);
   return {s: t.s, a: t.a};
  },
 };

 return {ctx, doc, priorDoc, deps, seenCheckCtx};
}

test('audit.mjs has only install as static import', () => {
 const src = readFileSync(resolve('tools/hybrid/gf84/audit.mjs'), 'utf8');
 const staticImports = src.match(/^\s*import\s+.+$/gm) ?? [];
 assert.deepEqual(staticImports, ["import {install} from './install.mjs';"]);
});

test('auditHouseDoc replays unique winners with vent and tint invariants without mutating ctx', () => {
 const {ctx, doc, priorDoc, deps, seenCheckCtx} = makeFixture({vent: true, tint: true, withPriorAccent: false});
 const origRec = structuredClone(ctx.baseCtx.rec);
 const out = auditHouseDoc(ctx, doc, priorDoc, deps);
 assert.deepEqual(out, {id: '471-h01', selected: 4, replayed: 3, ok: true});
 assert.deepEqual(ctx.baseCtx.rec, origRec);
 // Vent and tint trials run with rec.applied excluding 127
 assert.ok(seenCheckCtx.some(c => !c.baseCtx.rec.applied.includes(127)));
 // Prior trial keeps 127
 assert.ok(seenCheckCtx.some(c => c.baseCtx.rec.applied.includes(127)));
});

test('auditHouseDoc accepts gf83 prior accent color when matching prior', () => {
 const {ctx, doc, priorDoc, deps} = makeFixture({vent: false, tint: false, withPriorAccent: true});
 const out = auditHouseDoc(ctx, doc, priorDoc, deps);
 assert.deepEqual(out, {id: '471-h01', selected: 4, replayed: 1, ok: true});
});

test('auditHouseDoc rejects bad rank, bad prior hash, bad vent gate/flow, bad tint, and forbidden fields', () => {
 // Bad rank
 {
  const {ctx, doc, priorDoc, deps} = makeFixture({vent: true, tint: true});
  doc.picks.tint = 1;
  assert.throws(() => auditHouseDoc(ctx, doc, priorDoc, deps), /picks/);
 }
 // Bad prior hash
 {
  const {ctx, doc, priorDoc, deps} = makeFixture({vent: false, tint: false});
  priorDoc.trials[0].hash = 'wrong-hash';
  assert.throws(() => auditHouseDoc(ctx, doc, priorDoc, deps), /prior/);
 }
 // Vent on non-flat roof
 {
  const {ctx, doc, priorDoc, deps} = makeFixture({vent: true, tint: false, roof: 'gable'});
  assert.throws(() => auditHouseDoc(ctx, doc, priorDoc, deps), /плоск|flat/i);
 }
 // Gate failure on vent
 {
  const {ctx, doc, priorDoc, deps} = makeFixture({vent: true, tint: false});
  deps.gate = () => 'Парапет обязателен';
  assert.throws(() => auditHouseDoc(ctx, doc, priorDoc, deps), /Парапет/);
 }
 // Flow failure on vent
 {
  const {ctx, doc, priorDoc, deps} = makeFixture({vent: true, tint: false});
  deps.flow = () => ({ok: false, reason: 'нет стока'});
  assert.throws(() => auditHouseDoc(ctx, doc, priorDoc, deps), /flow|сток/i);
 }
 // verifyVents failure
 {
  const {ctx, doc, priorDoc, deps} = makeFixture({vent: true, tint: false});
  deps.verifyVents = () => ({ok: false, reason: 'разрыв'});
  assert.throws(() => auditHouseDoc(ctx, doc, priorDoc, deps), /разрыв/);
 }
 // verifyTint failure
 {
  const {ctx, doc, priorDoc, deps} = makeFixture({vent: true, tint: true});
  deps.verifyTint = () => ({ok: false, reason: 'лишняя зона'});
  assert.throws(() => auditHouseDoc(ctx, doc, priorDoc, deps), /лишняя зона/);
 }
 // Forbidden extra field changed by tint
 {
  const {ctx, doc, priorDoc, deps} = makeFixture({vent: true, tint: true});
  doc.trials[3].patch.input.set.rise = 1.6;
  assert.throws(() => auditHouseDoc(ctx, doc, priorDoc, deps), /gf84Tint|tint|родител/i);
 }
 // Forbidden arbitrary colors change not matching prior
 {
  const {ctx, doc, priorDoc, deps} = makeFixture({vent: true, tint: false});
  doc.trials[2].patch.input.set.colors = {...ctx.project.input.colors, accent: '#111111'};
  assert.throws(() => auditHouseDoc(ctx, doc, priorDoc, deps), /colors|акцент/i);
 }
 // Outer exception on vent must be 'vent'
 {
  const {ctx, doc, priorDoc, deps} = makeFixture({vent: true, tint: false});
  doc.trials[2].exception = 'flow';
  assert.throws(() => auditHouseDoc(ctx, doc, priorDoc, deps), /vent/i);
 }
 // Inner originalException mismatch on vent
 {
  const {ctx, doc, priorDoc, deps} = makeFixture({vent: true, tint: false});
  doc.trials[2].evidence.originalException = 'none';
  assert.throws(() => auditHouseDoc(ctx, doc, priorDoc, deps), /originalException/i);
 }
 // evidence.vents mismatch
 {
  const {ctx, doc, priorDoc, deps} = makeFixture({vent: true, tint: false});
  doc.trials[2].evidence.vents = {ok: true, reason: 'different'};
  assert.throws(() => auditHouseDoc(ctx, doc, priorDoc, deps), /evidence\.vents/i);
 }
 // evidence.flow mismatch
 {
  const {ctx, doc, priorDoc, deps} = makeFixture({vent: true, tint: false});
  doc.trials[2].evidence.flow = {ok: true, reason: 'different'};
  assert.throws(() => auditHouseDoc(ctx, doc, priorDoc, deps), /evidence\.flow/i);
 }
 // evidence.tint mismatch
 {
  const {ctx, doc, priorDoc, deps} = makeFixture({vent: true, tint: true});
  doc.trials[3].evidence.tint = {ok: true, reason: '', before: 0.01, after: 0.99};
  assert.throws(() => auditHouseDoc(ctx, doc, priorDoc, deps), /evidence\.tint/i);
 }
 // phase=rise re-checks flow
 {
  const {ctx, doc, priorDoc, deps} = makeFixture({vent: false, tint: false});
  doc.trials.push({
   phase: 'rise',
   ok: true,
   hash: 'h-rise',
   s: 100,
   a: 80,
   fields: ['input.roof', 'input.rise'],
   patch: makePatch({roof: 'gable', rise: 1.3}),
   facts: {roofChanged: true, wood: true},
   signals: {outlets: 2},
   exception: 'flow',
   evidence: {flow: {ok: true, reason: ''}},
  });
  doc.picks = {prior: 1, rise: 2, vent: 2, tint: 2};
  const origCheck = deps.check;
  deps.check = (c, p) => (p.input.roof === 'gable' ? {
   ok: true, reason: '', hash: 'h-rise', facts: {roofChanged: true, wood: true}, signals: {outlets: 2}, exception: 'flow',
  } : origCheck(c, p));
  const origScore = deps.score;
  deps.score = (j, r) => (r.hash === 'h-rise' ? {s: 100, a: 80} : origScore(j, r));
  deps.flow = () => ({ok: false, reason: 'нет стока на rise'});
  assert.throws(() => auditHouseDoc(ctx, doc, priorDoc, deps), /flow|сток/i);
 }
});
