import test from 'node:test';
import assert from 'node:assert/strict';
import {findRoom, roundMeters} from '../tools/hybrid/gf5/geometry.mjs';
import {auditHouse} from '../tools/hybrid/gf828/audit.mjs';

function makeProject() {
  return {
    meta: {tag: 'v1'},
    input: {
      level: 3,
      theme: 3,
      rooms: [
        {wall: 0, floor: 1, from: 0, to: 5, use: 'living'},
        {wall: 0, floor: 1, from: 5, to: 10, use: 'bedroom'},
      ],
      fixed: [[
        {kind: 'door', u: 1.0, b: 0, t: 2.1, width: 1.0},
        {kind: 'window', u: 3.0, b: 0.9, t: 2.1, width: 1.2},
        {kind: 'window', u: 7.5, b: 0.9, t: 2.1, width: 1.0},
      ]],
    },
  };
}

function fakeProjectFor(baseProject, row) {
  const next = structuredClone(baseProject);
  const dw = row.cm / 100;
  for (let j = 0; j < row.changes.length; j++) {
    const [w, i] = row.changes[j];
    const o = next.input.fixed[w][i];
    o.width = roundMeters(o.width + dw);
    if (row.cm === 5) o.u = roundMeters(o.u + 0.025 * row.shifts[j]);
  }
  if (row.repair) next.input.gf824 = {...row.repair};
  return next;
}

function makeFixture(id = '621-h01') {
  const project = makeProject();
  const item = {id, key: 'k1', project};
  const base = {a: 80, hash: 'h-base', rays: 4};
  const r0 = {cm: 10, changes: [[0, 1]], shifts: [0], extra: 0, repair: null, ok: false, reason: 'Потеря света'};
  const doc827 = {id, key: 'k1', base, rows: [r0]};
  return {item, base, r0, doc827};
}

test('passes when no valid rows exist (picks -1/-1) without calling measure', () => {
  const {item, base, r0, doc827} = makeFixture();
  const doc828 = {id: item.id, key: item.key, base, rows: [structuredClone(r0)], picks: {minimal: -1, quality: -1}};
  const res = auditHouse({
    item, doc827, doc828,
    projectForFn: fakeProjectFor,
    measureFn: () => { throw new Error('Should not replay'); },
    findRoomFn: findRoom,
  });
  assert.deepEqual(res, {id: item.id, ok: true, replayed: 0});
});

test('verifies distinct minimal and quality picks, project diffs, and replays both', () => {
  const {item, base, r0, doc827} = makeFixture('621-h02');
  const rMin = {
    cm: 10, changes: [[0, 1]], shifts: [0], extra: 0, repair: {spacing: true},
    ok: true, reason: '', a: 82, hash: 'h-min', rays: 4, loss: 0, shadow: 0, third: 0,
  };
  const rQual = {
    cm: 10, changes: [[0, 1], [0, 2]], shifts: [0, 0], extra: 1, repair: null,
    ok: true, reason: '', a: 90, hash: 'h-qual', rays: 3, loss: 0, shadow: 0, third: 0,
  };
  const rHalf = {
    cm: 5, changes: [[0, 1]], shifts: [-1], extra: 0, repair: null,
    ok: true, reason: '', a: 95, hash: 'h-half', rays: 3, loss: 0, shadow: 0, third: 0,
  };
  const doc828 = {
    id: item.id, key: item.key, base,
    rows: [structuredClone(r0), rMin, rQual, rHalf],
    picks: {minimal: 1, quality: 2},
  };

  let replayedRows = null;
  const res = auditHouse({
    item, doc827, doc828,
    projectForFn: fakeProjectFor,
    measureFn: (_it, subDoc) => {
      replayedRows = subDoc.rows;
      return {base: structuredClone(base), rows: structuredClone(subDoc.rows)};
    },
    findRoomFn: findRoom,
  });
  assert.deepEqual(res, {id: item.id, ok: true, replayed: 2});
  assert.equal(replayedRows.length, 2);
});

test('verifies +5cm shift +-0.025 and replays once when minimal equals quality', () => {
  const {item, base, r0, doc827} = makeFixture('621-h03');
  const rHalf = {
    cm: 5, changes: [[0, 1]], shifts: [1], extra: 0, repair: null,
    ok: true, reason: '', a: 84, hash: 'h-half', rays: 4, loss: 0, shadow: 0, third: 0,
  };
  const doc828 = {
    id: item.id, key: item.key, base,
    rows: [structuredClone(r0), rHalf],
    picks: {minimal: 1, quality: 1},
  };
  const res = auditHouse({
    item, doc827, doc828,
    projectForFn: fakeProjectFor,
    measureFn: (_it, subDoc) => ({base: structuredClone(base), rows: structuredClone(subDoc.rows)}),
    findRoomFn: findRoom,
  });
  assert.deepEqual(res, {id: item.id, ok: true, replayed: 1});
});

test('rejects broken gf827 prefix, wrong picks, mutated input, bad shift, and replay mismatch', () => {
  const {item, base, r0, doc827} = makeFixture('621-h04');
  const r1 = {
    cm: 5, changes: [[0, 1]], shifts: [-1], extra: 0, repair: null,
    ok: true, reason: '', a: 85, hash: 'h-1', rays: 4, loss: 0, shadow: 0, third: 0,
  };
  const valid828 = {id: item.id, key: item.key, base, rows: [structuredClone(r0), r1], picks: {minimal: 1, quality: 1}};
  const okMeasure = (_it, subDoc) => ({base: structuredClone(base), rows: structuredClone(subDoc.rows)});

  // Broken gf827 prefix
  const badPrefix = structuredClone(valid828);
  badPrefix.rows[0].reason = 'Другая причина';
  assert.throws(() => auditHouse({item, doc827, doc828: badPrefix, projectForFn: fakeProjectFor, measureFn: okMeasure, findRoomFn: findRoom}));

  // Wrong pick
  const badPick = structuredClone(valid828);
  badPick.picks = {minimal: -1, quality: 1};
  assert.throws(() => auditHouse({item, doc827, doc828: badPick, projectForFn: fakeProjectFor, measureFn: okMeasure, findRoomFn: findRoom}));

  // Forbidden field mutation in projectFor
  const mutatingProjectFor = (p, row) => {
    const next = fakeProjectFor(p, row);
    next.input.theme = 9;
    return next;
  };
  assert.throws(() => auditHouse({item, doc827, doc828: valid828, projectForFn: mutatingProjectFor, measureFn: okMeasure, findRoomFn: findRoom}));

  // Wrong +5cm center shift (0 instead of -0.025)
  const badShiftProjectFor = (p, row) => {
    const next = fakeProjectFor(p, row);
    next.input.fixed[0][1].u = p.input.fixed[0][1].u;
    return next;
  };
  assert.throws(() => auditHouse({item, doc827, doc828: valid828, projectForFn: badShiftProjectFor, measureFn: okMeasure, findRoomFn: findRoom}));

  // Replay mismatch
  const badMeasure = (_it, subDoc) => {
    const copy = structuredClone(subDoc.rows);
    copy[0].hash = 'h-wrong';
    return {base: structuredClone(base), rows: copy};
  };
  assert.throws(() => auditHouse({item, doc827, doc828: valid828, projectForFn: fakeProjectFor, measureFn: badMeasure, findRoomFn: findRoom}));
});
