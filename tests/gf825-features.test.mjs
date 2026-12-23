import test from 'node:test';
import assert from 'node:assert/strict';
import {features, ruleScore} from '../tools/hybrid/gf825/features.mjs';

function makeHouse({length = 8, openings, parts = [], overrides = {}}) {
  return {
    c: {floors: 1, level: 3, decor: {overrides}},
    walls: [
      {index: 0, length, top: [[0, 4], [length, 4]], openings},
      {index: 1, length: 6, top: [[0, 4], [6, 4]], openings: [{kind: 'window', u: 3, b: 0.9, t: 2.1, width: 1.2}]},
    ],
    decor: {parts},
  };
}

test('features returns <=32 fixed finite numeric keys and does not mutate inputs', () => {
  const h = makeHouse({
    openings: [
      {kind: 'window', u: 2.0, b: 0.9, t: 2.1, width: 1.0},
      {kind: 'window', u: 6.0, b: 0.9, t: 2.1, width: 1.0},
    ],
    parts: [
      {wall: 0, id: 13},
      {wall: 0, id: 17},
      {wall: 0, opening: 0, id: 47},
      {wall: 0, id: 116},
      {wall: 0, id: 10},
      {wall: 1, id: 13},
    ],
  });
  const vNull = {changes: [[0, 0]], extra: 0, repair: null};
  const vRep = {changes: [[0, 0]], extra: 0, repair: {walls: [0], spacing: true, boards: true, fold: false}};
  const snapH = structuredClone(h);
  const snapV = structuredClone(vRep);

  const f1 = features(h, vNull);
  const f2 = features(h, vRep);
  assert.deepEqual(h, snapH);
  assert.deepEqual(vRep, snapV);

  const keys1 = Object.keys(f1);
  const keys2 = Object.keys(f2);
  assert.deepEqual(keys1, keys2);
  assert.ok(keys1.length > 0 && keys1.length <= 32, `Expected <=32 keys, got ${keys1.length}`);
  for (const k of keys1) {
    assert.equal(typeof f1[k], 'number', `Key ${k} must be number`);
    assert.ok(Number.isFinite(f1[k]), `Key ${k} must be finite`);
    assert.equal(typeof f2[k], 'number', `Key ${k} must be number`);
    assert.ok(Number.isFinite(f2[k]), `Key ${k} must be finite`);
  }

  assert.equal(f1.decor_13_17_parts, 2);
  assert.equal(f1.decor_13_17_walls, 1);
  assert.equal(f1.decor_shutter_parts, 1);
  assert.equal(f1.changed_shutter_wins, 1);
  assert.equal(f1.decor_drain_parts, 1);
  assert.equal(f1.decor_other_parts, 1);
  assert.equal(f1.symmetry_pairs, 1);
  assert.equal(f1.board_jump_count, 1);
  assert.equal(f1.repair_on, 0);
  assert.equal(f2.repair_on, 1);
  assert.equal(f2.repair_spacing, 1);
  assert.equal(f2.repair_boards, 1);
  assert.equal(f2.repair_fold, 0);
});

test('ruleScore prioritizes minimal extra over everything else', () => {
  const h = makeHouse({
    openings: [
      {kind: 'window', u: 2.0, b: 0.9, t: 2.1, width: 1.0},
      {kind: 'window', u: 5.5, b: 0.9, t: 2.1, width: 1.0},
    ],
    parts: [{wall: 0, id: 13}],
  });
  const extra0 = {changes: [[0, 0]], extra: 0, repair: null};
  const extra1 = {changes: [[0, 0], [0, 1]], extra: 1, repair: {walls: [0], spacing: true, boards: false, fold: false}};
  assert.ok(ruleScore(h, extra0) > ruleScore(h, extra1));
});

test('ruleScore prefers no intervention on clean wall and activates targeted repairs when needed', () => {
  // Clean wall: no 13/17, no shutters
  const clean = makeHouse({openings: [{kind: 'window', u: 4.0, b: 0.9, t: 2.1, width: 1.2}]});
  const base = {changes: [[0, 0]], extra: 0, repair: null};
  const emptyRep = {changes: [[0, 0]], extra: 0, repair: {walls: [0], spacing: false, boards: false, fold: false}};
  const spacingRep = {changes: [[0, 0]], extra: 0, repair: {walls: [0], spacing: true, boards: false, fold: false}};
  assert.ok(ruleScore(clean, base) > ruleScore(clean, emptyRep));
  assert.ok(ruleScore(clean, base) > ruleScore(clean, spacingRep));

  // Wall with 13/17 -> prefer spacing only
  const with13 = makeHouse({
    openings: [{kind: 'window', u: 4.0, b: 0.9, t: 2.1, width: 1.2}],
    parts: [{wall: 0, id: 13}],
  });
  const spacingAndFold = {changes: [[0, 0]], extra: 0, repair: {walls: [0], spacing: true, boards: false, fold: true}};
  assert.ok(ruleScore(with13, spacingRep) > ruleScore(with13, base));
  assert.ok(ruleScore(with13, spacingRep) > ruleScore(with13, spacingAndFold));

  // Wall with 47 shutter crossing 0.115 board boundary (1.0 -> 1.1: round(0.5/0.115)=4 -> round(0.55/0.115)=5)
  const with47 = makeHouse({
    openings: [{kind: 'window', u: 4.0, b: 0.9, t: 2.1, width: 1.0}],
    parts: [{wall: 0, opening: 0, id: 47}],
  });
  const boardsRep = {changes: [[0, 0]], extra: 0, repair: {walls: [0], spacing: false, boards: true, fold: false}};
  assert.ok(ruleScore(with47, boardsRep) > ruleScore(with47, base));
  assert.ok(ruleScore(with47, boardsRep) > ruleScore(with47, spacingRep));

  // Wall with 45 shutter tight against wall edge (u=1.15, width=1.2 -> expanded left edge=0.50, leaf=0.65+0.06=0.71 -> space < 0)
  const tight45 = makeHouse({
    openings: [{kind: 'window', u: 1.15, b: 0.9, t: 2.1, width: 1.2}],
    parts: [{wall: 0, opening: 0, id: 45}],
  });
  const foldRep = {changes: [[0, 0]], extra: 0, repair: {walls: [0], spacing: false, boards: false, fold: true}};
  assert.equal(features(tight45, base).fold_risk_count, 1);
  assert.ok(ruleScore(tight45, foldRep) > ruleScore(tight45, base));
  assert.ok(ruleScore(tight45, foldRep) > ruleScore(tight45, boardsRep));

  // Combined: 17 + tight 47 with board jump -> all three repairs win
  const combined = makeHouse({
    openings: [{kind: 'window', u: 1.05, b: 0.9, t: 2.1, width: 1.0}],
    parts: [{wall: 0, id: 17}, {wall: 0, opening: 0, id: 47}],
  });
  const allThree = {changes: [[0, 0]], extra: 0, repair: {walls: [0], spacing: true, boards: true, fold: true}};
  assert.ok(ruleScore(combined, allThree) > ruleScore(combined, spacingRep));
  assert.ok(ruleScore(combined, allThree) > ruleScore(combined, boardsRep));
  assert.ok(ruleScore(combined, allThree) > ruleScore(combined, foldRep));
  assert.ok(ruleScore(combined, allThree) > ruleScore(combined, base));
});

test('rejects invalid inputs', () => {
  const h = makeHouse({openings: [{kind: 'window', u: 4.0, b: 0.9, t: 2.1, width: 1.2}]});
  assert.throws(() => features(null, {changes: [[0, 0]], extra: 0, repair: null}));
  assert.throws(() => features(h, {changes: [], extra: 0, repair: null}));
  assert.throws(() => features(h, {changes: [[5, 0]], extra: 0, repair: null}));
  assert.throws(() => features(h, {changes: [[0, 0]], extra: -1, repair: null}));
});

test('folding already preserves the original number of boards',()=>{
 const h=makeHouse({openings:[{kind:'window',u:1.05,b:.9,t:2.1,width:1}],
  parts:[{wall:0,opening:0,id:47}]});
 const option=fold=>({changes:[[0,0]],extra:0,repair:{walls:[0],boards:!fold,spacing:false,fold}});
 assert(ruleScore(h,option(true))>ruleScore(h,option(false)));
});
