import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, readFileSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {FAMILY_PAIRS, runPairsForHouse} from '../tools/hybrid/gf8/pairs.mjs';

function makeFakeDeps({rows, applyImpl, evalImpl}) {
 const base = {
  hash: 'base-hash',
  signals: {applied: [10], living: 300, privateRays: 2},
 };
 const project = {input: {theme: 0, material: 'brick', decor: {items: [10]}, fixed: []}, yard: {garden: '0'}};
 const actions = [
  {id: 't1', family: 'theme'},
  {id: 't2', family: 'theme'},
  {id: 'm1', family: 'material'},
  {id: 'w1', family: 'window'},
  {id: 'g1', family: 'garden'},
  {id: 's1', family: 'secondary'},
  {id: 'f1', family: 'finish'},
  {id: 'r1', family: 'roof'},
  {id: 'd1', family: 'decor'},
 ];
 return {
  actions,
  rowsData: {id: 'h01', base, rows},
  createContext: () => ({project, base}),
  applyAction: applyImpl,
  evaluate: evalImpl,
 };
}

test('FAMILY_PAIRS: ровно 4 заданные пары семейств', () => {
 assert.deepEqual(FAMILY_PAIRS, [
  ['theme', 'material'],
  ['window', 'garden'],
  ['secondary', 'finish'],
  ['roof', 'decor'],
 ]);
});

test('runPairsForHouse: совместимость, пропуск повторного evaluate при AB==BA, unavailable и decor check', () => {
 const tmp = mkdtempSync(join(tmpdir(), 'gf8-pairs-'));
 try {
  const rows = [
   {id: 't1', family: 'theme', ok: false, changed: false, hash: 'base-hash', signals: {applied: [10]}},
   {id: 't2', family: 'theme', ok: true, changed: true, hash: 'h-t2', signals: {applied: [10]}},
   {id: 'm1', family: 'material', ok: true, changed: true, hash: 'h-m1', signals: {applied: [10]}},
   // window+garden -> missing garden -> unavailable
   {id: 'w1', family: 'window', ok: true, changed: true, hash: 'h-w1', signals: {applied: [10]}},
   {id: 'g1', family: 'garden', ok: true, changed: false, hash: 'base-hash', signals: {applied: [10]}},
   // secondary+finish -> order-sensitive (different AB vs BA)
   {id: 's1', family: 'secondary', ok: true, changed: true, hash: 'h-s1', signals: {applied: [10]}},
   {id: 'f1', family: 'finish', ok: true, changed: true, hash: 'h-f1', signals: {applied: [10]}},
   // roof+decor -> decor adds code 42, joint drops 42 -> incompatible!
   {id: 'r1', family: 'roof', ok: true, changed: true, hash: 'h-r1', signals: {applied: [10]}},
   {id: 'd1', family: 'decor', ok: true, changed: true, hash: 'h-d1', signals: {applied: [10, 42]}},
  ];

  const evalCalls = [];
  const deps = makeFakeDeps({
   rows,
   applyImpl: (proj, action) => {
    const next = structuredClone(proj);
    next.input.log = [...(next.input.log ?? []), action.id];
    if (action.family === 'theme') next.input.theme = 1;
    if (action.family === 'material') next.input.material = 'stone';
    if (action.family === 'secondary') next.input.secondary = 'wood';
    if (action.family === 'finish') next.input.finish = 'bands';
    if (action.family === 'roof') next.input.roof = 'hip';
    if (action.family === 'decor') next.input.decor = {items: [10, 42]};
    // Remove order log for theme+material so AB and BA are deeply equal!
    if (action.family === 'theme' || action.family === 'material') delete next.input.log;
    return next;
   },
   evalImpl: (_ctx, proj, families) => {
    evalCalls.push(families.join('+'));
    if (families[0] === 'theme') {
     return {ok: true, reason: '', changed: true, hash: 'h-tm', ms: 1, signals: {applied: [10]}};
    }
    if (families[0] === 'secondary') {
     const first = proj.input.log[0];
     return {
      ok: true,
      reason: '',
      changed: true,
      hash: first === 's1' ? 'h-sf-ab' : 'h-sf-ba',
      ms: 2,
      signals: {applied: [10]},
     };
    }
    // roof+decor drops decor code 42
    return {ok: true, reason: '', changed: true, hash: 'h-rd', ms: 3, signals: {applied: [10]}};
   },
  });

  const outPath = join(tmp, 'h01.json');
  const result = runPairsForHouse('h01', deps, outPath);
  const saved = JSON.parse(readFileSync(outPath, 'utf8'));
  assert.deepEqual(saved, result);
  assert.equal(result.pairs.length, 4);

  // theme+material: picked t2 (first ok&&changed) and m1; AB==BA -> evaluated ONCE!
  const [tm, wg, sf, rd] = result.pairs;
  assert.equal(tm.actionA, 't2');
  assert.equal(tm.actionB, 'm1');
  assert.equal(tm.status, 'ok');
  assert.equal(tm.compatible, true);
  assert.equal(tm.differentOrder, false);
  assert.equal(tm.hash, 'h-tm');
  assert.equal(evalCalls.filter(x => x === 'theme+material').length, 1);

  // window+garden: unavailable (no ok&&changed garden)
  assert.equal(wg.status, 'unavailable');
  assert.equal(wg.compatible, false);
  assert.equal(wg.actionB, null);

  // secondary+finish: AB != BA -> evaluated twice, differentOrder=true
  assert.equal(sf.status, 'ok');
  assert.equal(sf.differentOrder, true);
  assert.equal(sf.compatible, true);
  assert.equal(evalCalls.filter(x => x === 'secondary+finish').length, 2);

  // roof+decor: ok:true and new hash, but dropped decor code 42 -> incompatible!
  assert.equal(rd.status, 'ok');
  assert.equal(rd.ok, true);
  assert.equal(rd.compatible, false);
  assert.match(rd.reason, /decor|42/i);
 } finally {
  rmSync(tmp, {recursive: true, force: true});
 }
});

test('runPairsForHouse: не глотает инструментальные ошибки (TypeError)', () => {
 const deps = makeFakeDeps({
  rows: [
   {id: 't1', family: 'theme', ok: true, changed: true, hash: 'h-t1', signals: {applied: [10]}},
   {id: 'm1', family: 'material', ok: true, changed: true, hash: 'h-m1', signals: {applied: [10]}},
  ],
  applyImpl: () => {
   throw new TypeError('bug in applyAction');
  },
  evalImpl: () => {
   throw new Error('should not be called');
  },
 });
 const tmp = mkdtempSync(join(tmpdir(), 'gf8-pairs-err-'));
 try {
  assert.throws(() => runPairsForHouse('h01', deps, join(tmp, 'h01.json')), TypeError);
 } finally {
  rmSync(tmp, {recursive: true, force: true});
 }
});

test('runPairsForHouse: совпадающий с одиночным hash считается несовместимым', () => {
 const deps = makeFakeDeps({
  rows: [
   {id: 't1', family: 'theme', ok: true, changed: true, hash: 'h-t1', signals: {applied: [10]}},
   {id: 'm1', family: 'material', ok: true, changed: true, hash: 'h-m1', signals: {applied: [10]}},
  ],
  applyImpl: (proj, action) => {
   const next = structuredClone(proj);
   if (action.family === 'theme') next.input.theme = 1;
   if (action.family === 'material') next.input.material = 'stone';
   return next;
  },
  evalImpl: () => ({ok: true, reason: '', changed: true, hash: 'h-t1', ms: 1, signals: {applied: [10]}}),
 });
 const tmp = mkdtempSync(join(tmpdir(), 'gf8-pairs-same-'));
 try {
  const res = runPairsForHouse('h01', deps, join(tmp, 'h01.json'));
  assert.equal(res.pairs[0].compatible, false);
  assert.match(res.pairs[0].reason, /одиноч/i);
 } finally {
  rmSync(tmp, {recursive: true, force: true});
 }
});
