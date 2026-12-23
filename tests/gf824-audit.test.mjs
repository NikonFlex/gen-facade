import assert from 'node:assert/strict';
import test from 'node:test';
import {auditHouse} from '../tools/hybrid/gf824/audit.mjs';

function makeFixture({status = 'gain', width = 0, withRows = true} = {}) {
 const item = {id: '611-h01'};
 const prevProject = {
  input: {
   roof: 'gable',
   theme: 3,
   fixed: [
    [
     {kind: 'window', u: 2, b: 0.9, t: 2.1, width: 1.0},
     {kind: 'entry', u: 4, b: 0, t: 2.1, width: 0.9},
    ],
    [{kind: 'window', u: 2, b: 0.9, t: 2.1, width: 1.0}],
   ],
  },
  yard: {garden: 'none'},
 };
 const oldBest = {s: width === 100 ? 100 : 66.6667, a: 85, width, finish: 100, shutters: 100, loss: 0, hash: 'h-old'};
 const prevRows = [
  {ok: false, reason: 'lost', changes: [[0, 0], [1, 0]], extra: 1},
 ];
 const prev = {id: item.id, best: structuredClone(oldBest), rows: prevRows, project: prevProject};

 if (status === 'prior') {
  const doc = {
   id: item.id,
   status: 'prior',
   old: structuredClone(oldBest),
   rows: [],
   best: structuredClone(oldBest),
   project: structuredClone(prevProject),
  };
  return {item, doc, prev, deps: {run: () => assert.fail('must not replay prior')}};
 }

 if (status === 'blocked') {
  const rows = withRows ? [{ok: false, reason: 'no fit', source: 0, changes: [[0, 0], [1, 0]], extra: 1}] : [];
  const doc = {
   id: item.id,
   status: 'blocked',
   old: structuredClone(oldBest),
   rows,
   best: structuredClone(oldBest),
   project: structuredClone(prevProject),
  };
  return {item, doc, prev, deps: {run: () => structuredClone(doc)}};
 }

 const nextProject = structuredClone(prevProject);
 nextProject.input.fixed[0][0].width = 1.1;
 nextProject.input.fixed[1][0].width = 1.1;
 nextProject.input.gf824 = {fold: true, walls: [0, 1], original: [[0, 0, 1.0], [1, 0, 1.0]]};
 const winnerRow = {
  ok: true,
  reason: '',
  source: 0,
  changes: [[0, 0], [1, 0]],
  extra: 1,
  repair: 'fold',
  s: 100,
  a: 90,
  width: 100,
  finish: 100,
  shutters: 100,
  loss: 0,
  priorLoss: 0,
  hash: 'h-new',
 };
 const doc = {
  id: item.id,
  status: 'gain',
  old: structuredClone(oldBest),
  rows: [winnerRow],
  best: {
   s: 100,
   a: 90,
   width: 100,
   finish: 100,
   shutters: 100,
   loss: 0,
   priorLoss: 0,
   hash: 'h-new',
   extra: 1,
  },
  project: nextProject,
 };
 const replayed = structuredClone(doc);
 replayed.best.loss = -0;
 return {item, doc, prev, deps: {run: () => replayed}};
}

test('auditHouse accepts prior without replay, blocked with replay, and gain with -0 normalization', () => {
 {
  const {item, doc, prev, deps} = makeFixture({status: 'prior', width: 100});
  assert.deepEqual(auditHouse(item, doc, prev, deps), {id: '611-h01', status: 'prior', replayed: false, ok: true});
 }
 {
  const {item, doc, prev, deps} = makeFixture({status: 'blocked'});
  assert.deepEqual(auditHouse(item, doc, prev, deps), {id: '611-h01', status: 'blocked', replayed: true, ok: true});
 }
 {
  const {item, doc, prev, deps} = makeFixture({status: 'gain'});
  assert.deepEqual(auditHouse(item, doc, prev, deps), {id: '611-h01', status: 'gain', replayed: true, ok: true});
 }
});

test('auditHouse rejects old mismatch, forbidden field change, bad source/changes, loss>1e-6, and replay mismatch', () => {
 // old != prev.best
 {
  const {item, doc, prev, deps} = makeFixture({status: 'gain'});
  doc.old.s = 50;
  assert.throws(() => auditHouse(item, doc, prev, deps), /old/i);
 }
 // prior with non-empty rows
 {
  const {item, doc, prev, deps} = makeFixture({status: 'prior', width: 100});
  doc.rows.push({ok: false, reason: 'x'});
  assert.throws(() => auditHouse(item, doc, prev, deps), /prior/i);
 }
 // forbidden input field changed
 {
  const {item, doc, prev, deps} = makeFixture({status: 'gain'});
  doc.project.input.theme = 4;
  assert.throws(() => auditHouse(item, doc, prev, deps), /поле|allow|недопуст/i);
 }
 // bad width delta (not +0.1)
 {
  const {item, doc, prev, deps} = makeFixture({status: 'gain'});
  doc.project.input.fixed[0][0].width = 1.2;
  assert.throws(() => auditHouse(item, doc, prev, deps), /width|ширин/i);
 }
 // changes mismatch vs prev.rows[source]
 {
  const {item, doc, prev, deps} = makeFixture({status: 'gain'});
  doc.rows[0].changes = [[0, 0]];
  assert.throws(() => auditHouse(item, doc, prev, deps), /changes/i);
 }
 // priorLoss > 1e-6
 {
  const {item, doc, prev, deps} = makeFixture({status: 'gain'});
  doc.rows[0].priorLoss = 0.01;
  assert.throws(() => auditHouse(item, doc, prev, deps), /priorLoss/i);
 }
 // replay mismatch
 {
  const {item, doc, prev, deps} = makeFixture({status: 'gain'});
  deps.run = () => ({...structuredClone(doc), status: 'blocked'});
  assert.throws(() => auditHouse(item, doc, prev, deps), /повтор|mismatch/i);
 }
});
