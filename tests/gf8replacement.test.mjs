import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, readFileSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {
 FAMILY_GROUP,
 analyzeHouse,
 classifyReplacement,
} from '../tools/hybrid/gf8/replacement.mjs';

test('FAMILY_GROUP: точное соответствие семейств группам catalog21', () => {
 assert.deepEqual(FAMILY_GROUP, {
  roof: 'roof',
  casing: 'trim',
  canopy: 'porch',
  deck: 'deck',
 });
});

test('classifyReplacement: проверяет группу catalog21, типы id, required и style codes', () => {
 const catalog = new Map([
  [10, 'roof'],
  [11, 'roof'],
  [20, 'trim'],
  [30, 'porch'],
  [40, 'deck'],
 ]);

 // Only roof id 10 lost on family='roof', not in required/style -> sameFamilyOnly=true
 const ok = classifyReplacement({
  family: 'roof',
  baseApplied: [10, 20],
  nextApplied: [20, 11],
  requiredIds: [],
  styleIds: [20],
  groupById: catalog,
 });
 assert.deepEqual(ok.lost, [10]);
 assert.deepEqual(ok.lostGroups, ['roof']);
 assert.equal(ok.sameFamilyOnly, true);

 // Lost id belongs to different group (trim lost during roof edit) -> false
 const wrongGroup = classifyReplacement({
  family: 'roof',
  baseApplied: [10, 20],
  nextApplied: [10, 11],
  requiredIds: [],
  styleIds: [],
  groupById: catalog,
 });
 assert.deepEqual(wrongGroup.lost, [20]);
 assert.deepEqual(wrongGroup.lostGroups, ['trim']);
 assert.equal(wrongGroup.sameFamilyOnly, false);

 // Lost id is in required -> false even if same group
 const lostReq = classifyReplacement({
  family: 'casing',
  baseApplied: [20],
  nextApplied: [],
  requiredIds: [20],
  styleIds: [],
  groupById: catalog,
 });
 assert.equal(lostReq.sameFamilyOnly, false);

 // Lost id is in style profile -> false even if same group
 const lostStyle = classifyReplacement({
  family: 'canopy',
  baseApplied: [30],
  nextApplied: [],
  requiredIds: [],
  styleIds: [30],
  groupById: catalog,
 });
 assert.equal(lostStyle.sameFamilyOnly, false);

 // Unknown id in catalog -> group 'unknown' -> false
 const unknownId = classifyReplacement({
  family: 'deck',
  baseApplied: [999],
  nextApplied: [],
  requiredIds: [],
  styleIds: [],
  groupById: catalog,
 });
 assert.deepEqual(unknownId.lostGroups, ['unknown']);
 assert.equal(unknownId.sameFamilyOnly, false);

 // String vs number id type check -> must throw TypeError (not silently miss!)
 assert.throws(
  () =>
   classifyReplacement({
    family: 'roof',
    baseApplied: ['10'],
    nextApplied: [],
    requiredIds: [],
    styleIds: [],
    groupById: catalog,
   }),
  TypeError,
 );
});

test('analyzeHouse: фильтрует строго reason==="applied" в 4 семействах и сверяет base.hash', () => {
 const tmp = mkdtempSync(join(tmpdir(), 'gf8-repl-'));
 try {
  const catalog = new Map([
   [10, 'roof'],
   [20, 'trim'],
  ]);
  const baseProj = {input: {decor: {required: []}}, card: {style: 1}};
  const house = {id: 'h01', card: {style: 1, id: 'h01'}, project: baseProj};
  const ctx = {
   lib: {},
   house,
   project: baseProj,
   base: {hash: 'base-h', signals: {applied: [10, 20]}},
  };
  const actions = [
   {id: 'a_roof', family: 'roof'},
   {id: 'a_roof_multi', family: 'roof'},
   {id: 'a_theme', family: 'theme'},
  ];
  const rowsData = {
   id: 'h01',
   base: {hash: 'base-h'},
   rows: [
    {id: 'a_roof', family: 'roof', ok: false, reason: 'applied'},
    {id: 'a_roof_multi', family: 'roof', ok: false, reason: 'applied; свет'},
    {id: 'a_theme', family: 'theme', ok: false, reason: 'applied'},
   ],
  };

  const outPath = join(tmp, 'h01.json');
  const res = analyzeHouse(
   'h01',
   {
    ctx,
    rowsData,
    actions,
    groupById: catalog,
    styleIds: [20],
    applyAction: (p, a) => ({...p, appliedId: a.id}),
    evaluate: () => ({ok: false, reason: 'applied', changed: false, hash: '', ms: 1, signals: null}),
    corpusInspect: () => ({row: {applied: [20]}, observed: {id: 'obs'}}),
    computeMaterialized: () => ({hash: 'next-h'}),
   },
   outPath,
  );

  const saved = JSON.parse(readFileSync(outPath, 'utf8'));
  assert.deepEqual(saved, res);
  assert.equal(res.rows.length, 1);
  assert.deepEqual(res.rows[0], {
   id: 'a_roof',
   family: 'roof',
   lost: [10],
   lostGroups: ['roof'],
   sameFamilyOnly: true,
   changed: true,
   hash: 'next-h',
  });

  // Base hash mismatch must throw AssertionError
  assert.throws(
   () =>
    analyzeHouse(
     'h01',
     {
      ctx,
      rowsData: {...rowsData, base: {hash: 'WRONG'}},
      actions,
      groupById: catalog,
      styleIds: [20],
      applyAction: p => p,
      evaluate: () => ({ok: false, reason: 'applied'}),
      corpusInspect: () => ({row: {applied: []}, observed: {}}),
      computeMaterialized: () => ({hash: 'next-h'}),
     },
     outPath,
    ),
   assert.AssertionError,
  );
 } finally {
  rmSync(tmp, {recursive: true, force: true});
 }
});
