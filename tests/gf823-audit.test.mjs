import test from 'node:test';
import assert from 'node:assert/strict';
import {roundMeters} from '../tools/hybrid/gf5/geometry.mjs';
import {auditHouse} from '../tools/hybrid/gf823/audit.mjs';

function makeBaseProject() {
  return {
    input: {
      level: 3,
      theme: 3,
      rooms: [
        {wall: 0, floor: 1, from: 0, to: 5, use: 'living'},
        {wall: 0, floor: 1, from: 5, to: 10, use: 'bedroom'},
        {wall: 1, floor: 1, from: 0, to: 8, use: 'bedroom'},
      ],
      fixed: [
        [
          {kind: 'door', u: 1.0, b: 0, t: 2.1, width: 1.0},
          {kind: 'window', u: 3.0, b: 0.9, t: 2.1, width: 1.2},
          {kind: 'window', u: 7.5, b: 0.9, t: 2.1, width: 1.0},
        ],
        [
          {kind: 'window', u: 4.0, b: 0.9, t: 2.1, width: 1.0},
        ],
      ],
    },
  };
}

function widenProject(project, changes) {
  const next = structuredClone(project);
  for (const [w, i] of changes) {
    next.input.fixed[w][i].width = roundMeters(next.input.fixed[w][i].width + 0.1);
  }
  return next;
}

function makeFixture(id = '601-h01') {
  const project = makeBaseProject();
  const oldBase = {ok: true, reason: '', s: 70, a: 75, hash: 'h-old', width: 50, loss: 0};
  const item = {id, key: 'k1', project};
  const doc822 = {id, key: 'k1', rows: [oldBase], picks: {base: 0, best: 0}, project};
  const old = {...oldBase, extra: 0};
  return {item, doc822, old};
}

test('passes prior and blocked without replaying and rejects mutated project or bad total', () => {
  const {item, doc822, old} = makeFixture();
  const failCall = () => { throw new Error('Should not replay'); };

  const priorDoc = {
    id: item.id, key: item.key, status: 'prior', old, best: old, local: old,
    total: 0, blocked: {}, rows: [], project: structuredClone(doc822.project),
  };
  assert.deepEqual(auditHouse({item, doc822, doc823: priorDoc, prepare: failCall, trial: failCall}), {
    id: item.id, ok: true, replayed: 0,
  });

  const blockedRow = {ok: false, reason: 'Потеря света', extra: 0, changes: [[0, 1]], remote: false};
  const blockedDoc = {
    id: item.id, key: item.key, status: 'blocked', old, best: old, local: old,
    total: 3, blocked: {'сетка': 2}, rows: [blockedRow], project: structuredClone(doc822.project),
  };
  assert.deepEqual(auditHouse({item, doc822, doc823: blockedDoc, prepare: failCall, trial: failCall}), {
    id: item.id, ok: true, replayed: 0,
  });

  const badTotal = structuredClone(blockedDoc);
  badTotal.total = 4;
  assert.throws(() => auditHouse({item, doc822, doc823: badTotal, prepare: failCall, trial: failCall}));

  const mutatedProj = structuredClone(blockedDoc);
  mutatedProj.project.input.theme = 4;
  assert.throws(() => auditHouse({item, doc822, doc823: mutatedProj, prepare: failCall, trial: failCall}));
});

test('replays best and distinct local on gain and verifies full project diff', () => {
  const {item, doc822, old} = makeFixture('601-h02');
  const localRow = {ok: true, reason: '', s: 85, a: 80, extra: 1, changes: [[0, 1], [0, 2]], remote: false, hash: 'h-local'};
  const bestRow = {ok: true, reason: '', s: 95, a: 82, extra: 2, changes: [[0, 1], [0, 2], [1, 0]], remote: true, hash: 'h-best'};
  const failRow = {ok: false, reason: 'Слишком близко', extra: 0, changes: [[0, 1]], remote: false};

  const doc823 = {
    id: item.id, key: item.key, status: 'gain', old, best: bestRow, local: localRow,
    total: 4, blocked: {'зазор': 1}, rows: [localRow, bestRow, failRow],
    project: widenProject(doc822.project, bestRow.changes),
  };

  const calls = [];
  const prepare = (it, d822) => ({it, d822});
  const trial = (_env, variant) => {
    calls.push(variant);
    const hit = doc823.rows.find(r => JSON.stringify(r.changes) === JSON.stringify(variant.changes));
    return {row: structuredClone(hit), project: widenProject(doc822.project, variant.changes)};
  };

  const res = auditHouse({item, doc822, doc823, prepare, trial});
  assert.deepEqual(res, {id: item.id, ok: true, replayed: 2});
  assert.equal(calls.length, 2);
});

test('replays once when gain best equals local', () => {
  const {item, doc822, old} = makeFixture('601-h03');
  const bestRow = {ok: true, reason: '', s: 90, a: 80, extra: 0, changes: [[0, 1]], remote: false, hash: 'h-best'};
  const tieWorseExtra = {ok: true, reason: '', s: 90, a: 80, extra: 1, changes: [[0, 1], [0, 2]], remote: false, hash: 'h-tie'};

  const doc823 = {
    id: item.id, key: item.key, status: 'gain', old, best: bestRow, local: bestRow,
    total: 2, blocked: {}, rows: [tieWorseExtra, bestRow],
    project: widenProject(doc822.project, bestRow.changes),
  };
  const prepare = () => ({});
  const trial = (_env, variant) => ({
    row: structuredClone(bestRow),
    project: widenProject(doc822.project, variant.changes),
  });

  const res = auditHouse({item, doc822, doc823, prepare, trial});
  assert.deepEqual(res, {id: item.id, ok: true, replayed: 1});
});

test('rejects wrong ranking, wrong remote/extra, missing living window, forbidden edits, and replay mismatch', () => {
  const {item, doc822, old} = makeFixture('601-h04');
  const localRow = {ok: true, reason: '', s: 85, a: 80, extra: 0, changes: [[0, 1]], remote: false, hash: 'h-local'};
  const remoteRow = {ok: true, reason: '', s: 95, a: 80, extra: 1, changes: [[0, 1], [1, 0]], remote: true, hash: 'h-remote'};
  const validDoc = {
    id: item.id, key: item.key, status: 'gain', old, best: remoteRow, local: localRow,
    total: 2, blocked: {}, rows: [localRow, remoteRow],
    project: widenProject(doc822.project, remoteRow.changes),
  };
  const prepare = () => ({});
  const okTrial = (_env, variant) => {
    const hit = validDoc.rows.find(r => JSON.stringify(r.changes) === JSON.stringify(variant.changes));
    return {row: structuredClone(hit), project: widenProject(doc822.project, variant.changes)};
  };

  // Wrong local (remote row chosen as local)
  const badLocal = structuredClone(validDoc);
  badLocal.local = remoteRow;
  assert.throws(() => auditHouse({item, doc822, doc823: badLocal, prepare, trial: okTrial}));

  // Wrong remote flag
  const badRemote = structuredClone(validDoc);
  badRemote.rows[1].remote = false;
  badRemote.best.remote = false;
  assert.throws(() => auditHouse({item, doc822, doc823: badRemote, prepare, trial: okTrial}));

  // Wrong extra count
  const badExtra = structuredClone(validDoc);
  badExtra.rows[1].extra = 0;
  badExtra.best.extra = 0;
  assert.throws(() => auditHouse({item, doc822, doc823: badExtra, prepare, trial: okTrial}));

  // Missing mandatory living window
  const missingLiving = structuredClone(validDoc);
  missingLiving.rows[0].changes = [[0, 2]];
  missingLiving.rows[0].extra = 1;
  missingLiving.local = missingLiving.rows[0];
  assert.throws(() => auditHouse({item, doc822, doc823: missingLiving, prepare, trial: okTrial}));

  // Forbidden edit in project (theme changed)
  const badProj = structuredClone(validDoc);
  badProj.project.input.theme = 4;
  assert.throws(() => auditHouse({item, doc822, doc823: badProj, prepare, trial: okTrial}));

  // Wrong width delta (+0.05 instead of +0.10)
  const badDelta = structuredClone(validDoc);
  badDelta.project.input.fixed[0][1].width = 1.25;
  assert.throws(() => auditHouse({item, doc822, doc823: badDelta, prepare, trial: okTrial}));

  // Replay hash mismatch
  const badReplay = (_env, variant) => {
    const res = okTrial(_env, variant);
    res.row.hash = 'h-different';
    return res;
  };
  assert.throws(() => auditHouse({item, doc822, doc823: validDoc, prepare, trial: badReplay}));
});
