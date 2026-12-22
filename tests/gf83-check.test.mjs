import assert from 'node:assert/strict';
import test from 'node:test';
import {check} from '../tools/hybrid/gf83/check.mjs';

function makeCtx(roof = 'gable') {
 return {
  lib: {},
  project: {input: {roof, decor: {required: [11]}}},
  base: {hash: 'BASE'},
  baseCtx: {
   rec: {
    applied: [11, 109, 110, 111, 112],
    codes: [11],
    outlets: 4,
   },
  },
 };
}

test('check returns strict pass with exception=none when measure succeeds', () => {
 const ctx = makeCtx('gable');
 const res = check(ctx, {input: {roof: 'shed'}}, {
  measure: () => ({ok: true, reason: '', hash: 'OK', signals: {}, facts: {}}),
 });
 assert.equal(res.ok, true);
 assert.equal(res.strictReason, '');
 assert.equal(res.exception, 'none');
 assert.deepEqual(res.evidence.lost, []);
});

test('check allows flow exception for outlets-only refusal without mutating ctx', () => {
 const ctx = makeCtx('gable');
 const origRec = structuredClone(ctx.baseCtx.rec);
 let call = 0;
 const res = check(ctx, {input: {roof: 'shed'}}, {
  measure: c => {
   call++;
   if (call === 1) return {ok: false, reason: 'outlets', hash: '', signals: null, facts: null};
   assert.equal(c.baseCtx.rec.outlets, 2);
   return {ok: true, reason: '', hash: 'FLOW_OK', signals: {outlets: 2}, facts: {}};
  },
  generate: () => ({c: {roof: 'shed'}, walls: []}),
  flow: () => ({ok: true, reason: '', paths: [{plane: 0, walls: [1]}], missingWalls: [], lowWalls: [1], outlets: 2}),
  inspectDrain: () => ({covered: true, lowWalls: [1], missingWalls: [], outlets: [{wall: 1}, {wall: 2}]}),
  check31: () => ({applied: [11, 109, 110, 111, 112]}),
  outlets: () => [],
  roofAt: () => 3,
 });
 assert.equal(res.ok, true);
 assert.equal(res.strictReason, 'outlets');
 assert.equal(res.exception, 'flow');
 assert.deepEqual(ctx.baseCtx.rec, origRec, 'must not mutate original ctx.baseCtx.rec');
});

test('check allows trim and both exceptions only for gable->hip losing 110/112 with 109/111 present', () => {
 const ctx = makeCtx('gable');
 let call = 0;
 const flatWalls = [{top: [[0, 3], [6, 3]]}, {top: [[0, 3], [4, 3]]}];
 const res = check(ctx, {input: {roof: 'hip'}}, {
  measure: c => {
   call++;
   if (call === 1) return {ok: false, reason: 'outlets; applied', hash: '', signals: null, facts: null};
   assert.deepEqual(c.baseCtx.rec.applied, [11, 109, 111]);
   assert.equal(c.baseCtx.rec.outlets, 2);
   return {ok: true, reason: '', hash: 'BOTH_OK', signals: {outlets: 2}, facts: {}};
  },
  generate: () => ({c: {roof: 'hip'}, walls: flatWalls}),
  check31: () => ({applied: [11, 109, 111]}),
  flow: () => ({ok: true, reason: '', paths: [{plane: 0, walls: [1]}], missingWalls: [], lowWalls: [1], outlets: 2}),
  inspectDrain: () => ({covered: true, lowWalls: [1], missingWalls: [], outlets: [{wall: 1}, {wall: 2}]}),
  outlets: () => [],
  roofAt: () => 3,
 });
 assert.equal(res.ok, true);
 assert.equal(res.exception, 'both');
 assert.deepEqual(res.evidence.lost, [110, 112]);

 // Non-horizontal wall top (residual gable) must be rejected.
 const gableWall = check(makeCtx('gable'), {input: {roof: 'hip'}}, {
  measure: () => ({ok: false, reason: 'applied', hash: '', signals: null, facts: null}),
  generate: () => ({c: {roof: 'hip'}, walls: [{top: [[0, 3], [3, 4.5], [6, 3]]}]}),
  check31: () => ({applied: [11, 109, 111]}),
 });
 assert.equal(gableWall.ok, false);
 assert.equal(gableWall.exception, 'none');
 assert.deepEqual(gableWall.evidence.lost, [110, 112]);

 // Wrong roof transition (flat -> gable) losing 128 must still report lost=[128].
 const flatCtx = makeCtx('flat');
 flatCtx.baseCtx.rec.applied = [11, 128];
 const lost128 = check(flatCtx, {input: {roof: 'gable'}}, {
  measure: () => ({ok: false, reason: 'applied', hash: '', signals: null, facts: null}),
  generate: () => ({c: {roof: 'gable'}, walls: flatWalls}),
  check31: () => ({applied: [11]}),
 });
 assert.equal(lost128.ok, false);
 assert.deepEqual(lost128.evidence.lost, [128]);
 assert.match(lost128.evidence.note, /128/);

 // Losing code 109 must be rejected!
 const badTrim = check(makeCtx('gable'), {input: {roof: 'hip'}}, {
  measure: () => ({ok: false, reason: 'applied', hash: '', signals: null, facts: null}),
  generate: () => ({c: {roof: 'hip'}, walls: flatWalls}),
  check31: () => ({applied: [11, 111]}),
  inspectDrain: () => ({covered: true, lowWalls: [1], missingWalls: [], outlets: []}),
  outlets: () => [],
  roofAt: () => 3,
 });
 assert.equal(badTrim.ok, false);
 assert.equal(badTrim.exception, 'none');
 assert.equal(badTrim.reason, 'applied');
 assert.ok(badTrim.evidence.note.length > 0);
});

test('check rejects non-whitelisted refusal reasons untouched', () => {
 const res = check(makeCtx('gable'), {input: {roof: 'hip'}}, {
  measure: () => ({ok: false, reason: 'свет комнаты 1-2', hash: '', signals: null, facts: null}),
 });
 assert.equal(res.ok, false);
 assert.equal(res.reason, 'свет комнаты 1-2');
 assert.equal(res.exception, 'none');
});
