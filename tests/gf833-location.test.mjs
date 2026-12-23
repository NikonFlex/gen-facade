import test from 'node:test';
import assert from 'node:assert/strict';
import {location} from '../tools/hybrid/gf833/location.mjs';

function rectPts(x0, x1, y0, y1) {
  return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]];
}

function makeHouse({openings, parts = [], items = []}) {
  return {
    c: {floors: 1, level: 3, decor: {items}},
    walls: [{index: 0, length: 8, top: [[0, 4], [8, 4]], openings}],
    decor: {parts},
    metrics: {details: [{items: openings.map(o => ({outer: {...o}}))}]},
  };
}

test('location returns <=28 fixed finite loc_* numeric keys and does not mutate inputs', () => {
  const h = makeHouse({
    openings: [{kind: 'window', u: 2.0, b: 0.9, t: 2.1, width: 1.2}],
    parts: [{wall: 0, id: 13, points: rectPts(0.2, 0.3, 0.2, 2.8)}],
  });
  const row = {cm: 10, changes: [[0, 0]], shifts: [0], sills: [0], extra: 0, repair: null};
  const attempts = [{
    row: {cm: 10, changes: [[0, 0]], shifts: [0], extra: 0, repair: null},
    reason: 'Изменился состав прежнего декора',
    detail: {lost: [{code: 13, wall: 1, opening: null}], added: []},
  }];
  const snapH = structuredClone(h);
  const snapR = structuredClone(row);
  const snapA = structuredClone(attempts);

  const f0 = location(h, row, []);
  const f1 = location(h, row, attempts);
  assert.deepEqual(h, snapH);
  assert.deepEqual(row, snapR);
  assert.deepEqual(attempts, snapA);

  const keys0 = Object.keys(f0);
  const keys1 = Object.keys(f1);
  assert.deepEqual(keys0, keys1);
  assert.ok(keys0.length > 0 && keys0.length <= 28, `Expected <=28 keys, got ${keys0.length}`);
  for (const k of keys0) {
    assert.ok(k.startsWith('loc_'), `Key ${k} must start with loc_`);
    assert.equal(typeof f1[k], 'number');
    assert.ok(Number.isFinite(f1[k]));
  }
  assert.equal(f0.loc_attempts_count, 0);
  assert.equal(f1.loc_attempts_count, 1);
  assert.equal(f1.loc_lost_count, 1);
  assert.equal(f1.loc_lost_wall_hit, 1);
});

test('tracks edge movement away from lost part and physical clearance to unrelated parts', () => {
  const h = makeHouse({
    openings: [{kind: 'window', u: 2.0, b: 0.9, t: 2.1, width: 1.2}],
    parts: [{wall: 0, id: 5, points: rectPts(2.62, 2.97, 0.25, 2.75)}],
  });
  const attempts = [{
    row: {cm: 10, changes: [[0, 0]], shifts: [0], extra: 0, repair: null},
    reason: 'Изменился состав прежнего декора',
    detail: {lost: [{code: 5, wall: 1, opening: null}], added: []},
  }];

  const centered = {cm: 10, adjust: true, changes: [[0, 0]], shifts: [0], sills: [0], extra: 0, repair: null};
  const shiftedLeft = {cm: 10, adjust: true, changes: [[0, 0]], shifts: [-10], sills: [0], extra: 0, repair: null};

  const fCent = location(h, centered, attempts);
  const fLeft = location(h, shiftedLeft, attempts);

  assert.equal(fCent.loc_other_part_hits, 1);
  assert.equal(fCent.loc_conflict_moved_away, 0);
  assert.ok(fCent.loc_conflict_gap_delta_min < 0);

  assert.equal(fLeft.loc_other_part_hits, 0);
  assert.equal(fLeft.loc_conflict_moved_away, 1);
  assert.ok(fLeft.loc_conflict_gap_delta_min > 0);
  assert.equal(fLeft.loc_shifted_on_conflict, 1);
});

test('tracks local32 fold/sites/rail coverage and code 183 shield risk', () => {
  const h = makeHouse({
    openings: [
      {kind: 'window', u: 2.0, b: 0.9, t: 2.1, width: 1.2},
      {kind: 'window', u: 5.5, b: 0.9, t: 2.1, width: 1.2},
    ],
    parts: [
      {wall: 0, opening: 0, id: 45, points: rectPts(0.74, 1.34, 0.9, 2.1)},
      {wall: 0, opening: 0, id: 55, points: rectPts(1.3, 2.7, 0.1, 1.0)},
    ],
    items: [45, 55, 183],
  });
  const attempts = [{
    row: {cm: 10, changes: [[0, 0]], shifts: [0], extra: 0, repair: null},
    reason: 'Изменился состав прежнего декора',
    detail: {
      lost: [
        {code: 45, wall: 1, opening: 1},
        {code: 55, wall: 1, opening: 1},
      ],
      added: [
        {code: 183, wall: 1, opening: null},
        {code: 45, wall: 1, opening: 2},
      ],
    },
  }];

  const plain = {cm: 10, adjust: true, changes: [[0, 0]], shifts: [0], sills: [10], extra: 0, repair: null};
  const withLocal = {
    cm: 10, adjust: true, changes: [[0, 0]], shifts: [0], sills: [10], extra: 0,
    repair: {
      walls: [0],
      local32: {rail: true, walls: [0], fold: [[45, 0, 0]], sites: [[45, 0, 0], [55, 0, 0]]},
    },
  };

  const fPlain = location(h, plain, attempts);
  const fLocal = location(h, withLocal, attempts);

  assert.equal(fPlain.loc_shield_added_before, 1);
  assert.equal(fPlain.loc_shield_risk, 1);
  assert.equal(fPlain.loc_local32_fold_covered, 0);
  assert.equal(fPlain.loc_local32_rail_covered, 0);
  assert.equal(fPlain.loc_local32_sites_covered, 0);
  assert.equal(fPlain.loc_uncovered_decor_conflicts, 4);

  assert.equal(fLocal.loc_has_local32, 1);
  assert.equal(fLocal.loc_local32_fold_covered, 1);
  assert.equal(fLocal.loc_local32_rail_covered, 1);
  assert.equal(fLocal.loc_local32_sites_covered, 1);
  assert.equal(fLocal.loc_uncovered_decor_conflicts, 1);
});

test('rejects invalid inputs or >2 attempts', () => {
  const h = makeHouse({openings: [{kind: 'window', u: 2.0, b: 0.9, t: 2.1, width: 1.2}]});
  const row = {cm: 10, changes: [[0, 0]], shifts: [0], extra: 0, repair: null};
  assert.throws(() => location(null, row, []));
  assert.throws(() => location(h, {...row, changes: []}, []));
  assert.throws(() => location(h, row, [{}, {}, {}]));
});
