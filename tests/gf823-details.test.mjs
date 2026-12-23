import assert from 'node:assert/strict';
import {mkdtempSync, mkdirSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import test from 'node:test';
import {diffDecorParts, diagnoseDirs, diagnoseTrial, TARGET_REASON} from '../tools/hybrid/gf823/details.mjs';

test('diffDecorParts computes multiset delta with 1-based wall/opening, null opening, catalog21 labels, and log reasons', () => {
 const beforeDecor = {
  parts: [
   {wall: 0, opening: 1, id: 45},
   {wall: 0, opening: 1, id: 45},
   {wall: 0, opening: 1, id: 45},
   {wall: 2, id: 109},
   {wall: 1, opening: 0, id: 54},
  ],
  log: [],
 };
 const afterDecor = {
  parts: [
   {wall: 0, opening: 1, id: 45},
   {wall: 1, opening: 0, id: 54},
   {wall: 1, opening: 0, id: 54},
  ],
  log: [
   {id: 109, wall: 2, status: 'skip', reason: 'Пересечение с 45-0', count: 0},
   {id: 45, wall: 0, status: 'applied', reason: 'Размещено', count: 1},
  ],
 };

 const res = diffDecorParts(beforeDecor, afterDecor);
 assert.deepEqual(res.lost, [
  {wall: 1, opening: 2, code: 45, label: 'Филёнчатые ставни', count: 2},
  {wall: 3, opening: null, code: 109, label: 'Карнизные свесы', count: 1},
 ]);
 assert.deepEqual(res.added, [
  {wall: 2, opening: 1, code: 54, label: 'Цветочницы под окнами', count: 1},
 ]);
 assert.match(res.note, /Уменьшилось/);
 assert.match(res.note, /Добавилось/);
 assert.match(res.note, /Пересечение с 45-0/);
 assert.doesNotMatch(res.note, /полностью потерян/i);
});

test('diagnoseTrial rejects empty diff and passes expanded project to generateFn', () => {
 const priorProject = {
  input: {
   fixed: [[{kind: 'window', u: 2, width: 1.2, b: 0.9, t: 2.1, panes: 2}]],
  },
 };
 const sameParts = {parts: [{wall: 0, opening: 0, id: 45}], log: []};
 assert.throws(
  () => diagnoseTrial({
   id: '601-h01',
   index: 0,
   priorProject,
   changes: [[0, 0]],
   generateFn: () => ({decor: sameParts}),
  }),
  /пуст/i,
 );

 const seenWidths = [];
 const out = diagnoseTrial({
  id: '601-h01',
  index: 3,
  priorProject,
  changes: [[0, 0]],
  generateFn: input => {
   const w = input.fixed[0][0].width;
   seenWidths.push(w);
   return {
    decor: {
     parts: w > 1.25 ? [] : [{wall: 0, opening: 0, id: 45}],
     log: w > 1.25 ? [{id: 45, wall: 0, status: 'skip', reason: 'Нет места', count: 0}] : [],
    },
   };
  },
 });
 assert.deepEqual(seenWidths, [1.2, 1.3]);
 assert.equal(out.id, '601-h01');
 assert.equal(out.index, 3);
 assert.deepEqual(out.lost, [{wall: 1, opening: 1, code: 45, label: 'Филёнчатые ставни', count: 1}]);
 assert.deepEqual(out.added, []);
 assert.match(out.note, /Нет места/);
});

test('diagnoseDirs filters only target decor-composition refusals and preserves doc.rows index', () => {
 const root = mkdtempSync(join(tmpdir(), 'gf823-details-'));
 try {
  const dir822 = join(root, '822');
  const dir823 = join(root, '823');
  mkdirSync(dir822, {recursive: true});
  mkdirSync(dir823, {recursive: true});

  const priorProject = {
   input: {
    fixed: [[{kind: 'window', u: 2, width: 1.0, b: 0.9, t: 2.1, panes: 2}]],
   },
  };
  writeFileSync(join(dir822, '601-h01.json'), JSON.stringify({id: '601-h01', project: priorProject}));
  writeFileSync(
   join(dir823, '601-h01.json'),
   JSON.stringify({
    id: '601-h01',
    rows: [
     {ok: true, reason: '', changes: [[0, 0]]},
     {ok: false, reason: 'Другая причина', changes: [[0, 0]]},
     {ok: false, reason: TARGET_REASON, changes: [[0, 0]]},
    ],
   }),
  );

  const report = diagnoseDirs({
   rows823Dir: dir823,
   rows822Dir: dir822,
   generateFn: input => ({
    decor: {
     parts: input.fixed[0][0].width > 1.05 ? [{wall: 0, opening: 0, id: 47}] : [{wall: 0, opening: 0, id: 47}, {wall: 0, opening: 0, id: 47}],
     log: [],
    },
   }),
  });
  assert.equal(report.total, 1);
  assert.equal(report.houses, 1);
  assert.equal(report.rows.length, 1);
  assert.equal(report.rows[0].id, '601-h01');
  assert.equal(report.rows[0].index, 2);
  assert.deepEqual(report.rows[0].lost, [{wall: 1, opening: 1, code: 47, label: 'Дощатые ставни', count: 1}]);
  assert.deepEqual(report.rows[0].added, []);
 } finally {
  rmSync(root, {recursive: true, force: true});
 }
});
