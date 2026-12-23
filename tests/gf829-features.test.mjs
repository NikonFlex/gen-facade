import test from 'node:test';
import assert from 'node:assert/strict';
import {features as gf825Features} from '../tools/hybrid/gf825/features.mjs';
import {conflictFeatures} from '../tools/hybrid/gf829/features.mjs';

function rectPts(x0, x1, y0, y1) {
  return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]];
}

function makeHouse({length = 8, openings, parts = []}) {
  return {
    c: {floors: 1, level: 3, decor: {overrides: {}}},
    walls: [{index: 0, length, top: [[0, 4], [length, 4]], openings}],
    decor: {parts},
    metrics: {details: [{items: openings.map(o => ({outer: {...o}}))}]},
  };
}

test('conflictFeatures returns <=18 finite risk_* numeric keys, disjoint from gf825, without mutation', () => {
  const h = makeHouse({
    openings: [{kind: 'window', u: 2.0, b: 0.9, t: 2.1, width: 1.2}],
    parts: [
      {wall: 0, id: 13, points: rectPts(0.2, 0.3, 0.2, 2.8)},
      {wall: 0, opening: 0, id: 45, points: rectPts(0.74, 1.34, 0.9, 2.1)},
    ],
  });
  const row = {
    cm: 10,
    changes: [[0, 0]],
    shifts: [0],
    extra: 0,
    repair: {walls: [0], spacing: true, boards: false, fold: false, sites: [[13, 0, null], [45, 0, 0]]},
  };
  const snapH = structuredClone(h);
  const snapRow = structuredClone(row);

  const f = conflictFeatures(h, row);
  assert.deepEqual(h, snapH);
  assert.deepEqual(row, snapRow);

  const keys = Object.keys(f);
  const oldKeys = new Set(Object.keys(gf825Features(h, row)));
  assert.ok(keys.length > 0 && keys.length <= 18, `Expected <=18 keys, got ${keys.length}`);
  for (const k of keys) {
    assert.ok(k.startsWith('risk_'), `Key ${k} must start with risk_`);
    assert.ok(!oldKeys.has(k), `Key ${k} duplicates gf825`);
    assert.equal(typeof f[k], 'number', `Key ${k} must be number`);
    assert.ok(Number.isFinite(f[k]), `Key ${k} must be finite`);
  }
  assert.equal(f.risk_has_sites, 1);
  assert.equal(f.risk_sites_count, 2);
  assert.equal(f.risk_unrepaired_13_17, 0);
});

test('detects unrelated part collisions and shutter fold relief from original part coordinates', () => {
  const h = makeHouse({
    openings: [{kind: 'window', u: 2.0, b: 0.9, t: 2.1, width: 1.2}],
    parts: [
      {wall: 0, opening: 0, id: 45, points: rectPts(0.74, 1.34, 0.9, 2.1)},
      // Unrelated part right next to expanded window edge (2.65) -> overlap (<0.02)
      {wall: 0, id: 10, points: rectPts(2.66, 2.80, 1.0, 2.0)},
      // Unrelated part at 3.10: hit by unfolded shutter (to 3.36), cleared by folded shutter (to 3.035)
      {wall: 0, id: 5, points: rectPts(3.10, 3.45, 0.25, 2.75)},
    ],
  });
  const baseRow = {cm: 10, changes: [[0, 0]], shifts: [0], extra: 0, repair: null};
  const foldRow = {cm: 10, changes: [[0, 0]], shifts: [0], extra: 0, repair: {walls: [0], spacing: false, boards: false, fold: true}};

  const fBase = conflictFeatures(h, baseRow);
  const fFold = conflictFeatures(h, foldRow);

  assert.equal(fBase.risk_part_overlap_count, 1);
  assert.equal(fBase.risk_corner_part_hits, 1);
  assert.ok(fBase.risk_part_gap_min < 0.02);
  assert.ok(fBase.risk_shutter_part_hits > fFold.risk_shutter_part_hits);
  assert.ok(fFold.risk_shutter_part_gap_min > fBase.risk_shutter_part_gap_min);
});

test('detects pilaster/panel/spacing drop risks and sites/link coverage', () => {
  // Window at u=1.18, width=1.20 -> expanded left edge = 1.18 - 0.65 = 0.53 (<0.55 pilaster, <0.85 panel, >=0.46 link.pilaster)
  const h = makeHouse({
    length: 3.0,
    openings: [{kind: 'window', u: 1.18, b: 0.9, t: 2.1, width: 1.20}],
    parts: [
      {wall: 0, id: 5, points: rectPts(0.10, 0.45, 0.25, 2.75)},
      {wall: 0, id: 15, points: rectPts(2.0, 2.9, 0.32, 2.68)},
      {wall: 0, id: 13, points: rectPts(0.05, 0.11, 0.18, 2.82)},
    ],
  });
  const plain = {cm: 10, changes: [[0, 0]], shifts: [0], extra: 0, repair: null};
  const linked = {
    cm: 10, changes: [[0, 0]], shifts: [0], extra: 0,
    repair: {walls: [0], spacing: true, boards: false, fold: false, link: {pilaster: true, walls: [0]}, sites: [[13, 0, null]]},
  };

  const fPlain = conflictFeatures(h, plain);
  const fLinked = conflictFeatures(h, linked);

  assert.equal(fPlain.risk_pilaster_drop, 1);
  assert.equal(fPlain.risk_panel_drop, 1);
  assert.equal(fPlain.risk_unrepaired_13_17, 1);
  assert.equal(fPlain.risk_has_sites, 0);

  assert.equal(fLinked.risk_pilaster_drop, 0);
  assert.equal(fLinked.risk_link_pilaster, 1);
  assert.equal(fLinked.risk_unrepaired_13_17, 0);
  assert.equal(fLinked.risk_has_sites, 1);
  assert.equal(fLinked.risk_new_site_exposure, 0);
});

test('rejects invalid h or row', () => {
  const h = makeHouse({openings: [{kind: 'window', u: 2.0, b: 0.9, t: 2.1, width: 1.2}]});
  assert.throws(() => conflictFeatures(null, {cm: 10, changes: [[0, 0]], shifts: [0], extra: 0, repair: null}));
  assert.throws(() => conflictFeatures(h, {cm: 10, changes: [], shifts: [], extra: 0, repair: null}));
  assert.throws(() => conflictFeatures(h, {cm: 10, changes: [[3, 0]], shifts: [0], extra: 0, repair: null}));
});
