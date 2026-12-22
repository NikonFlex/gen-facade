import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import {auditHouse, buildAudit} from '../tools/hybrid/gf8/linked/audit.mjs';

function makeProject(overrides = {}) {
 return {
  input: {
   plan: 'bar',
   roof: 'gable',
   material: 'plaster',
   secondary: 'slats',
   finish: 'plain',
   fixed: [[{kind: 'window', u: 2, width: 1.2, b: 0.9, t: 2.3}]],
   plot: {front: 0},
   ...overrides,
  },
  yard: {garden: '0'},
 };
}

function makeDeps(tmpDir, {tamperWinner = false, tamperLostCode = false, directRefusalReason = ''} = {}) {
 const base = makeProject();
 const gf8RowsDir = path.join(tmpDir, 'gf8-rows');
 const linkedRowsDir = path.join(tmpDir, 'linked-rows');
 fs.mkdirSync(gf8RowsDir, {recursive: true});
 fs.mkdirSync(linkedRowsDir, {recursive: true});

 const baseSignals = {living: 100, privateRays: 2, light: 90, outlets: 2, checks: [0, 0, 0], applied: [11]};
 const gf8Doc = {
  id: 'h01',
  base: {hash: 'BASE_H', signals: baseSignals},
  rows: [
   {id: 'roof_flat', family: 'roof', ok: true, changed: true, hash: 'FLAT_DIRECT'},
   {id: 'roof_shed', family: 'roof', ok: false, changed: false, hash: ''},
   {id: 'roof_hip', family: 'roof', ok: false, changed: false, hash: ''},
   {id: 'secondary_wood', family: 'secondary', ok: true, changed: true, hash: 'WOOD_DIRECT'},
  ],
 };
 fs.writeFileSync(path.join(gf8RowsDir, 'h01.json'), JSON.stringify(gf8Doc), 'utf8');

 const optList = target => {
  if (target === 'flat') return [{name: 'direct', project: makeProject({roof: 'flat'})}];
  if (target === 'wood') {
   return [
    {name: 'direct', project: makeProject({secondary: 'wood'})},
    {name: 'wood_entry', project: makeProject({secondary: 'wood', finish: 'entry'})},
   ];
  }
  return [
   {name: 'direct', project: makeProject({roof: target})},
   {name: 'compat', project: makeProject({roof: target, order: 'entry'})},
  ];
 };

 const makeInspect = (ctx, project, target) => {
  const isWood = target === 'wood';
  const isDirect = isWood ? project.input.finish === 'plain' : project.input.order !== 'entry';
  if (target === 'flat') {
   return {
    ok: !directRefusalReason,
    reason: directRefusalReason,
    met: !directRefusalReason,
    clean: !directRefusalReason,
    hash: directRefusalReason ? '' : 'FLAT_DIRECT',
    signals: directRefusalReason ? null : {...baseSignals},
    facts: {lostCodes: tamperLostCode ? [11] : []},
   };
  }
  if (isWood && isDirect) {
   return {ok: true, reason: '', met: false, clean: true, hash: 'WOOD_DIRECT', signals: {...baseSignals}, facts: {lostCodes: []}};
  }
  if (isWood && !isDirect) {
   return {ok: true, reason: '', met: true, clean: true, hash: 'WOOD_ENTRY', signals: {...baseSignals}, facts: {lostCodes: []}};
  }
  if (!isWood && isDirect) {
   return {ok: false, reason: 'ошибка крыши', met: false, clean: false, hash: '', signals: null, facts: null};
  }
  return {ok: true, reason: '', met: true, clean: true, hash: `${target.toUpperCase()}_COMPAT`, signals: {...baseSignals}, facts: {lostCodes: []}};
 };

 const linkedDoc = {
  id: 'h01',
  base: {hash: 'BASE_H', signals: baseSignals},
  jobs: ['flat', 'shed', 'hip', 'wood'].map(target => {
   const opts = optList(target);
   const trials = [];
   for (let i = 0; i < opts.length; i++) {
    const r = makeInspect(null, opts[i].project, target);
    trials.push({name: opts[i].name, ...r, changedFields: [`input.${target}`]});
    if (i === 0 && r.ok && r.met) break;
   }
   const winnerIdx = trials.findIndex(t => t.ok && t.met);
   const winner = winnerIdx >= 0 ? (tamperWinner && target === 'wood' ? 0 : winnerIdx) : null;
   return {target, trials, winner, project: winner === null ? null : opts[winner].project};
  }),
 };
 fs.writeFileSync(path.join(linkedRowsDir, 'h01.json'), JSON.stringify(linkedDoc), 'utf8');

 return {
  lib: {},
  house: {id: 'h01', project: base},
  gf8RowsDir,
  linkedRowsDir,
  createContext: () => ({project: base, base: {hash: 'BASE_H', signals: baseSignals}}),
  options: (_base, target) => optList(target),
  inspectOption: makeInspect,
 };
}

test('auditHouse passes clean linked house and counts direct vs linked successes', () => {
 const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8aud-'));
 const res = auditHouse('h01', makeDeps(tmp));
 assert.equal(res.jobs.length, 4);
 const flat = res.jobs.find(j => j.target === 'flat');
 assert.equal(flat.directMet, true);
 assert.equal(flat.linkedMet, true);
 const wood = res.jobs.find(j => j.target === 'wood');
 assert.equal(wood.directMet, false);
 assert.equal(wood.linkedMet, true);
 assert.equal(wood.newSuccess, true);
 fs.rmSync(tmp, {recursive: true, force: true});
});

test('auditHouse rejects tampered winner and lostCodes invariant violation', () => {
 const tmp1 = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8aud-'));
 assert.throws(() => auditHouse('h01', makeDeps(tmp1, {tamperWinner: true})), /winner/i);
 fs.rmSync(tmp1, {recursive: true, force: true});

 const tmp2 = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8aud-'));
 assert.throws(() => auditHouse('h01', makeDeps(tmp2, {tamperLostCode: true})), /lostCodes/i);
 fs.rmSync(tmp2, {recursive: true, force: true});
});

test('auditHouse rejects id mismatch, truncated trials, and direct ok vs gf8 !ok', () => {
 const tmp1 = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8aud-'));
 const d1 = makeDeps(tmp1);
 const l1 = JSON.parse(fs.readFileSync(path.join(d1.linkedRowsDir, 'h01.json'), 'utf8'));
 l1.id = 'h02';
 fs.writeFileSync(path.join(d1.linkedRowsDir, 'h01.json'), JSON.stringify(l1), 'utf8');
 assert.throws(() => auditHouse('h01', d1), /id mismatch/i);
 fs.rmSync(tmp1, {recursive: true, force: true});

 const tmp2 = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8aud-'));
 const d2 = makeDeps(tmp2);
 const l2 = JSON.parse(fs.readFileSync(path.join(d2.linkedRowsDir, 'h01.json'), 'utf8'));
 l2.jobs.find(j => j.target === 'wood').trials.pop();
 fs.writeFileSync(path.join(d2.linkedRowsDir, 'h01.json'), JSON.stringify(l2), 'utf8');
 assert.throws(() => auditHouse('h01', d2), /trials length/i);
 fs.rmSync(tmp2, {recursive: true, force: true});

 const tmp3 = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8aud-'));
 const d3 = makeDeps(tmp3);
 const g3 = JSON.parse(fs.readFileSync(path.join(d3.gf8RowsDir, 'h01.json'), 'utf8'));
 g3.rows[0].ok = false;
 fs.writeFileSync(path.join(d3.gf8RowsDir, 'h01.json'), JSON.stringify(g3), 'utf8');
 assert.throws(() => auditHouse('h01', d3), /gf8/i);
 fs.rmSync(tmp3, {recursive: true, force: true});
});

test('buildAudit aggregates totals and byTarget across houses and writes audit.json', () => {
 const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8aud-'));
 const deps = makeDeps(tmp);
 const outPath = path.join(tmp, 'audit.json');
 const summary = buildAudit(['h01'], {...deps, outPath});
 assert.equal(summary.housesCount, 1);
 assert.equal(summary.totals.jobs, 4);
 assert.equal(summary.totals.directMet, 1);
 assert.equal(summary.totals.linkedMet, 4);
 assert.equal(summary.totals.newSuccesses, 3);
 assert.ok(fs.existsSync(outPath));
 fs.rmSync(tmp, {recursive: true, force: true});
});
