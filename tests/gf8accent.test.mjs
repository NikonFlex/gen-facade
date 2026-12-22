import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import {checkAccentHouse} from '../tools/hybrid/gf8/accent.mjs';

function makeDeps(tmpDir, {finishEntryOk = true, finishBaseOk = true, baseHash = 'BASE', jointHash = 'AB'} = {}) {
 const rowsDir = path.join(tmpDir, 'rows');
 const outDir = path.join(tmpDir, 'accent');
 fs.mkdirSync(rowsDir, {recursive: true});
 const actions = [
  {id: 'secondary_brick', family: 'secondary', value: 'brick'},
  {id: 'finish_plain', family: 'finish', value: 'plain'},
  {id: 'finish_base', family: 'finish', value: 'base'},
  {id: 'finish_entry', family: 'finish', value: 'entry'},
 ];
 const doc = {
  id: 'h01',
  base: {hash: 'BASE', signals: {}},
  rows: [
   {id: 'secondary_brick', family: 'secondary', ok: true, changed: true, hash: 'S1'},
   {id: 'finish_plain', family: 'finish', ok: true, changed: true, hash: 'F_PLAIN'},
   {id: 'finish_base', family: 'finish', ok: finishBaseOk, changed: finishBaseOk, hash: finishBaseOk ? 'F_BASE' : ''},
   {id: 'finish_entry', family: 'finish', ok: finishEntryOk, changed: finishEntryOk, hash: finishEntryOk ? 'F_ENTRY' : ''},
  ],
 };
 fs.writeFileSync(path.join(rowsDir, 'h01.json'), JSON.stringify(doc), 'utf8');
 return {
  lib: {},
  house: {id: 'h01', project: {input: {secondary: 'slats', finish: 'plain'}}},
  rowsDir,
  outDir,
  actions,
  applyAction: (p, a) => ({...p, input: {...p.input, [a.family]: a.value}}),
  createContext: () => ({project: {input: {secondary: 'slats', finish: 'plain'}}, base: {hash: baseHash, signals: {}}}),
  evaluate: (_ctx, proj) => ({
   ok: true,
   reason: '',
   changed: true,
   hash: `${jointHash}:${proj.input.secondary}:${proj.input.finish}`,
   ms: 1,
   signals: {},
  }),
 };
}

test('accent prefers finish_entry over finish_plain and finish_base', () => {
 const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8acc-'));
 const res = checkAccentHouse('h01', makeDeps(tmp));
 assert.equal(res.status, 'ok');
 assert.equal(res.actionA, 'secondary_brick');
 assert.equal(res.actionB, 'finish_entry');
 assert.equal(res.compatible, true);
 assert.equal(res.differentOrder, false);
 const saved = JSON.parse(fs.readFileSync(path.join(tmp, 'accent', 'h01.json'), 'utf8'));
 assert.equal(saved.actionB, 'finish_entry');
 fs.rmSync(tmp, {recursive: true, force: true});
});

test('accent falls back to finish_base and marks unavailable when neither works', () => {
 const tmp1 = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8acc-'));
 const r1 = checkAccentHouse('h01', makeDeps(tmp1, {finishEntryOk: false, finishBaseOk: true}));
 assert.equal(r1.status, 'ok');
 assert.equal(r1.actionB, 'finish_base');
 fs.rmSync(tmp1, {recursive: true, force: true});

 const tmp2 = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8acc-'));
 const r2 = checkAccentHouse('h01', makeDeps(tmp2, {finishEntryOk: false, finishBaseOk: false}));
 assert.equal(r2.status, 'unavailable');
 assert.equal(r2.compatible, false);
 assert.equal(r2.actionB, null);
 fs.rmSync(tmp2, {recursive: true, force: true});
});

test('accent detects base hash mismatch', () => {
 const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8acc-'));
 assert.throws(() => checkAccentHouse('h01', makeDeps(tmp, {baseHash: 'WRONG'})), /hash/i);
 fs.rmSync(tmp, {recursive: true, force: true});
});
