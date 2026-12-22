import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import test from 'node:test';
import {auditHouse} from '../tools/hybrid/gf822/audit.mjs';
import {menu} from '../tools/hybrid/gf822/menu.mjs';
import {choose} from '../tools/hybrid/gf822/run.mjs';

function makeFixture() {
 const item = {
  id: '591-h01',
  key: 'k1',
  project: {input: {roof: 'gable'}, yard: {garden: 'none'}},
 };
 const opts = menu(item.project);
 const rows = opts.map(option => {
  const unchanged = !option.cm && !option.theme && !option.code;
  const isBase = unchanged;
  const isSolo = option.cm === 10 && !option.group && option.theme === 3 && option.code === 45 && option.scale === 1 && !option.fold;
  const isWidth = option.cm === 10 && !option.group && !option.theme && !option.code;
  const isTheme = !option.cm && option.theme === 3 && !option.code;
  const isShutter = !option.cm && !option.theme && option.code === 45 && option.scale === 1 && !option.fold;
  const ok = isBase || isSolo || isWidth || isTheme || isShutter;
  if (!ok) return {ok: false, reason: 'Отказ', option};
  const width = option.cm === 10 ? 100 : 0;
  const finish = option.theme === 3 ? 100 : 0;
  const shutters = option.code === 45 ? 100 : 0;
  const s = (width + shutters + finish) / 3;
  return {
   ok: true,
   reason: '',
   label: 'ok',
   s,
   a: 90,
   flags: [],
   loss: 0,
   room: null,
   light: {r1: 300},
   width,
   shutters,
   finish,
   finishIssue: '',
   selected: option.code ? [1] : [],
   area: option.code ? 0.1 : 0,
   hash: `h-${width}-${finish}-${shutters}`,
   edits: Number(Boolean(option.cm)) + Number(Boolean(option.theme)) + Number(Boolean(option.code)),
   option,
  };
 });
 const {picks, attempts} = choose(rows);
 const winnerProject = structuredClone(item.project);
 winnerProject.input.theme = 3;
 const replayedWinner = structuredClone(winnerProject);
 const doc = {id: item.id, key: item.key, rows, picks, attempts, project: winnerProject};
 const state = {ctx: {base: {hash: 'h-0-0-0'}}, base: {a: 90}};
 const replayCalls = [];
 const deps = {
  menu,
  choose,
  start: () => state,
  trial: (_st, opt) => {
   replayCalls.push(opt);
   const idx = rows.findIndex(r => JSON.stringify(r.option) === JSON.stringify(opt));
   const project = idx === picks.best ? structuredClone(replayedWinner) : structuredClone(item.project);
   return {row: structuredClone(rows[idx]), project};
  },
 };
 return {item, doc, deps, replayCalls};
}

test('audit.mjs imports run.mjs first and uses no static simulator imports', () => {
 const src = readFileSync(resolve('tools/hybrid/gf822/audit.mjs'), 'utf8');
 const staticImports = src.match(/^\s*import\s+.+$/gm) ?? [];
 assert.ok(staticImports.length >= 1);
 assert.match(staticImports[0], /from '\.\/run\.mjs'/);
 assert.deepEqual(
  staticImports.slice(1).filter(line => !line.includes("'node:")),
  [],
 );
});

test('auditHouse verifies menu, solo/winner picks, fresh replays without cache, and yard invariance', () => {
 const {item, doc, deps, replayCalls} = makeFixture();
 const out = auditHouse(item, doc, deps);
 const uniqueCount = new Set(Object.values(doc.picks)).size;
 assert.deepEqual(out, {id: '591-h01', selected: 4, replayed: uniqueCount, ok: true});
 assert.equal(replayCalls.length, uniqueCount);
});

test('auditHouse normalizes -0 and 0 after JSON serialization', () => {
 const {item, doc, deps} = makeFixture();
 const origTrial = deps.trial;
 deps.trial = (st, opt) => {
  const r = origTrial(st, opt);
  if (r.row.ok) r.row.loss = -0;
  return r;
 };
 doc.rows[doc.picks.base].loss = 0;
 const out = auditHouse(item, doc, deps);
 assert.equal(out.ok, true);
});

test('auditHouse catches bad best and solo even when deps.choose is spoofed', () => {
 // Spoofed choose agrees with tampered picks.best
 {
  const {item, doc, deps} = makeFixture();
  const baseIdx = doc.picks.base;
  doc.picks.best = baseIdx;
  deps.choose = () => ({attempts: structuredClone(doc.attempts), picks: structuredClone(doc.picks)});
  assert.throws(() => auditHouse(item, doc, deps), /picks\.best|независим/i);
 }
 // Spoofed choose agrees with tampered attempts.solo
 {
  const {item, doc, deps} = makeFixture();
  doc.attempts.solo = doc.picks.base;
  deps.choose = () => ({attempts: structuredClone(doc.attempts), picks: structuredClone(doc.picks)});
  assert.throws(() => auditHouse(item, doc, deps), /attempts\.solo|независим/i);
 }
});

test('auditHouse rejects missing refusal reason, bad menu, bad attempts/picks, hash mismatch, and yard change', () => {
 // Missing refusal reason
 {
  const {item, doc, deps} = makeFixture();
  const failIdx = doc.rows.findIndex(r => !r.ok);
  doc.rows[failIdx].reason = '  ';
  assert.throws(() => auditHouse(item, doc, deps), /причин/i);
 }
 // Bad menu length
 {
  const {item, doc, deps} = makeFixture();
  doc.rows.pop();
  assert.throws(() => auditHouse(item, doc, deps), /меню/i);
 }
 // Bad attempts.solo
 {
  const {item, doc, deps} = makeFixture();
  doc.attempts.solo = doc.picks.base;
  assert.throws(() => auditHouse(item, doc, deps), /attempts|picks/i);
 }
 // Changed yard
 {
  const {item, doc, deps} = makeFixture();
  const origTrial = deps.trial;
  deps.trial = (st, opt) => {
   const r = origTrial(st, opt);
   r.project.yard = {garden: 'modern'};
   return r;
  };
  assert.throws(() => auditHouse(item, doc, deps), /yard/i);
 }
 // Hash mismatch on replay
 {
  const {item, doc, deps} = makeFixture();
  const origTrial = deps.trial;
  deps.trial = (st, opt) => {
   const r = origTrial(st, opt);
   r.row.hash = 'bad-hash';
   return r;
  };
  assert.throws(() => auditHouse(item, doc, deps), /mismatch|несовпаден/i);
 }
 // Winner project mismatch
 {
  const {item, doc, deps} = makeFixture();
  doc.project.input.theme = 4;
  assert.throws(() => auditHouse(item, doc, deps), /project|победител/i);
 }
});
