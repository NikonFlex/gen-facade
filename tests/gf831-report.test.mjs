import test from 'node:test';
import assert from 'node:assert/strict';
import { prepare as prepareGallery } from '../tools/hybrid/gf831/gallery.mjs';
import { assembleResults, buildFrame, pickBest } from '../tools/hybrid/gf831/report.mjs';

const PNG_A =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2ioAAAAASUVORK5CYII=';
const PNG_B =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';

function makeProject() {
  return {
    version: '2.5',
    input: {
      level: 0,
      rooms: [],
      fixed: [[{ kind: 'window', x: 1, y: 1, width: 1.2 }]],
    },
  };
}

test('pickBest chooses max a, then min extra, then min |shifts|+|sills|, then earliest index', () => {
  const oldRows = [
    { ok: true, a: 86, extra: 0, changes: [[0, 0]], shifts: [0], hash: 'o0' },
  ];
  const newRows = [
    { ok: true, a: 90, extra: 1, changes: [[0, 0]], shifts: [5], sills: [-10], hash: 'n0' },
    { ok: true, a: 90, extra: 1, changes: [[0, 0]], shifts: [5], sills: [0], hash: 'n1' },
    { ok: true, a: 90, extra: 0, changes: [[0, 0]], shifts: [10], sills: [0], hash: 'n2' },
  ];
  const best = pickBest(oldRows, newRows);
  assert.equal(best.source, 'new');
  assert.equal(best.idx, 2); // same a=90, lower extra=0 beats extra=1

  const tieExtra = pickBest([], newRows.slice(0, 2));
  assert.equal(tieExtra.idx, 1); // same a=90, extra=1, |5|+|0|=5 < |5|+|-10|=15
});

test('buildFrame deduplicates renders, keeps old win when prior(2) succeeds, and assembleResults builds valid gallery + results', () => {
  const renderCalls = [];
  const fakeRender = (id, _oldProj, nextProj) => {
    renderCalls.push(`${id}:${nextProj.tag || 'source'}`);
    return [{ wall: 1, old: PNG_A, best: nextProj.tag ? PNG_B : PNG_A }];
  };
  const fakeProjectFor = (proj, row) => ({ ...proj, tag: row.hash });
  const fakeCollectDetails = (items, getDoc) => {
    const out = {};
    for (const it of items) {
      const d = getDoc(it);
      out[it.id] = d.rows.map((r, index) => ({ index, reason: r.reason || '', lost: [], added: [], geometry: [] }));
    }
    return out;
  };
  const fakePrior = (_clean, labeled, budget) => {
    const out = [];
    for (let i = 0; i < labeled.length && out.length < budget; i++) {
      out.push(i);
      if (labeled[i].ok) break;
    }
    return out;
  };
  const fakeFindRoom = () => ({ use: 'living' });

  // House 1: old fails in 2, succeeds in 4 (old4); net succeeds in new menu with shift=5, sill=0; rule fails
  const item1 = { id: '671-h01', key: 'k1', project: makeProject() };
  const oldDoc1 = {
    id: '671-h01',
    base: { a: 80 },
    blocked: {},
    rows: [
      { ok: false, reason: 'applied', extra: 0, a: null, changes: [[0, 0]], hash: 'o0', repair: null },
      { ok: false, reason: 'свет', extra: 0, a: null, changes: [[0, 0]], hash: 'o1', repair: null },
      { ok: true, reason: '', extra: 0, a: 85, changes: [[0, 0]], hash: 'o2', repair: null },
    ],
  };
  const newDoc1 = {
    id: '671-h01',
    key: 'k1',
    base: { a: 80 },
    blocked: {},
    rows: [
      { ok: false, reason: 'свет', extra: 0, a: null, cm: 10, changes: [[0, 0]], shifts: [5], sills: [0], hash: 'n0', repair: null },
      { ok: true, reason: '', extra: 0, a: 90, cm: 10, changes: [[0, 0]], shifts: [5], sills: [0], hash: 'n1', repair: null },
    ],
  };

  const frame1 = buildFrame(item1, {
    oldLabeled: oldDoc1,
    cleanRows: oldDoc1.rows,
    newDoc: newDoc1,
    order: { rule: [0], net: [1, 0] },
    renderFn: fakeRender,
    projectForFn: fakeProjectFor,
    collectDetailsFn: fakeCollectDetails,
    priorFn: fakePrior,
    findRoomFn: fakeFindRoom,
  });

  assert.equal(frame1.caseData.methods.old.ok, false);
  assert.equal(frame1.caseData.methods.rule.ok, false);
  assert.equal(frame1.caseData.methods.net.ok, true);
  assert.equal(frame1.caseData.methods.best.ok, true);
  assert.equal(frame1.metrics.old4.ok, true);
  assert.equal(frame1.caseData.methods.net.changes[0].shift, 5);
  assert.equal(frame1.caseData.methods.net.changes[0].sill, 0);
  // net and best share hash 'n1', old and rule share source -> only 2 render calls!
  assert.equal(renderCalls.length, 2);

  // House 2: old succeeds on 1st try -> kept for rule & net
  const item2 = { id: '671-h02', key: 'k2', project: makeProject() };
  const oldDoc2 = {
    id: '671-h02',
    base: { a: 82 },
    blocked: {},
    rows: [{ ok: true, reason: '', extra: 0, a: 88, changes: [[0, 0]], hash: 'h2o0', repair: null }],
  };
  const newDoc2 = { id: '671-h02', key: 'k2', base: { a: 82 }, blocked: {}, rows: [] };
  const frame2 = buildFrame(item2, {
    oldLabeled: oldDoc2,
    cleanRows: oldDoc2.rows,
    newDoc: newDoc2,
    order: { rule: [], net: [] },
    renderFn: fakeRender,
    projectForFn: fakeProjectFor,
    collectDetailsFn: fakeCollectDetails,
    priorFn: fakePrior,
    findRoomFn: fakeFindRoom,
  });

  const { gallery, results } = assembleResults([frame1, frame2]);
  // Verify gallery compatibility with GF8.31 gallery.mjs
  const prep = prepareGallery(gallery);
  assert.equal(prep.cases.length, 2);

  assert.equal(results.count, 2);
  assert.equal(results.oldPossible, 2);
  assert.equal(results.possible, 2);
  assert.equal(results.methods.old.full, 1);
  assert.equal(results.methods.old4.full, 2);
  assert.equal(results.methods.rule.full, 1);
  assert.equal(results.methods.net.full, 2);
  assert.equal(results.methods.best.full, 2);
  assert.equal(results.methods.net.withoutAllThree, 1); // only h02 has no extra, no shift, no sill
  assert.deepEqual(results.paired.netVsRule.wins, ['671-h01']);
  assert.deepEqual(results.paired.netVsOld.wins, ['671-h01']);
});

test('buildFrame propagates findRoom errors, asserts !living===extra, and reports failed 1st new probe even when 2nd succeeds', () => {
  const fakeRender = () => [{ wall: 1, old: PNG_A, best: PNG_B }];
  const fakeProjectFor = (proj, row) => ({ ...proj, tag: row.hash });
  const fakeCollectDetails = (items, getDoc) => {
    const out = {};
    for (const it of items) {
      const d = getDoc(it);
      out[it.id] = d.rows.map((r, index) => ({ index, reason: r.reason || '', lost: [], added: [], geometry: [] }));
    }
    return out;
  };
  const fakePrior = () => [0];

  const baseItem = { id: '671-h03', key: 'k3', project: makeProject() };
  const failedOld = {
    id: '671-h03',
    base: { a: 80 },
    blocked: {},
    rows: [{ ok: false, reason: 'applied', extra: 0, a: null, changes: [[0, 0]], hash: 'o0', repair: null }],
  };

  // 1) findRoom error must not be swallowed
  const okNew = {
    id: '671-h03',
    key: 'k3',
    base: { a: 80 },
    blocked: {},
    rows: [{ ok: true, reason: '', extra: 0, a: 90, cm: 10, changes: [[0, 0]], shifts: [0], sills: [0], hash: 'n0', repair: null }],
  };
  assert.throws(
    () =>
      buildFrame(baseItem, {
        oldLabeled: failedOld,
        cleanRows: failedOld.rows,
        newDoc: okNew,
        order: { rule: [0], net: [0] },
        renderFn: fakeRender,
        projectForFn: fakeProjectFor,
        collectDetailsFn: fakeCollectDetails,
        priorFn: fakePrior,
        findRoomFn: () => {
          throw new Error('findRoom boom');
        },
      }),
    /findRoom boom/
  );

  // 2) !living count mismatch vs row.extra must throw
  assert.throws(
    () =>
      buildFrame(baseItem, {
        oldLabeled: failedOld,
        cleanRows: failedOld.rows,
        newDoc: {
          ...okNew,
          rows: [{ ...okNew.rows[0], extra: 1 }],
        },
        order: { rule: [0], net: [0] },
        renderFn: fakeRender,
        projectForFn: fakeProjectFor,
        collectDetailsFn: fakeCollectDetails,
        priorFn: fakePrior,
        findRoomFn: () => ({ use: 'living' }),
      }),
    /extra|living/i
  );

  // 3) Both rule and net succeed on 1st new probe -> no "Новое меню" issue
  const cleanWin = buildFrame(baseItem, {
    oldLabeled: failedOld,
    cleanRows: failedOld.rows,
    newDoc: okNew,
    order: { rule: [0], net: [0] },
    renderFn: fakeRender,
    projectForFn: fakeProjectFor,
    collectDetailsFn: fakeCollectDetails,
    priorFn: fakePrior,
    findRoomFn: () => ({ use: 'living' }),
  });
  assert.ok(!cleanWin.caseData.issues.some((t) => /Новое меню/.test(t)), `unexpected issue: ${cleanWin.caseData.issues}`);

  // 4) Failed 1st new probe + successful 2nd new probe -> failed 1st reason MUST appear in issues
  const secondWinDoc = {
    id: '671-h03',
    key: 'k3',
    base: { a: 80 },
    blocked: {},
    rows: [
      { ok: false, reason: 'свет', extra: 0, a: null, cm: 10, changes: [[0, 0]], shifts: [0], sills: [0], hash: 'n0', repair: null },
      { ok: true, reason: '', extra: 0, a: 90, cm: 10, changes: [[0, 0]], shifts: [5], sills: [0], hash: 'n1', repair: null },
    ],
  };
  const recovered = buildFrame(baseItem, {
    oldLabeled: failedOld,
    cleanRows: failedOld.rows,
    newDoc: secondWinDoc,
    order: { rule: [0, 1], net: [0, 1] },
    renderFn: fakeRender,
    projectForFn: fakeProjectFor,
    collectDetailsFn: fakeCollectDetails,
    priorFn: fakePrior,
    findRoomFn: () => ({ use: 'living' }),
  });
  assert.ok(
    recovered.caseData.issues.some((t) => /Новое меню/.test(t) && /свет/.test(t)),
    `missing failed 1st new probe reason: ${recovered.caseData.issues}`
  );
});
