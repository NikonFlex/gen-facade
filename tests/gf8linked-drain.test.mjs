import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, readFileSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {diagnoseHouse, inspectDrain} from '../tools/hybrid/gf8/linked/drain.mjs';

function makeRoofGeom({lowWallIndices = [], block = null} = {}) {
 return {
  planes: [],
  blocks: block ? [block] : [],
  walls: [0, 1, 2, 3].map(index => ({
   index,
   block: block ? block.id : null,
   start: [index, 0],
   end: [index + 1, 0],
   length: 4,
   top: [[0, lowWallIndices.includes(index) ? 3.0 : 4.0]],
  })),
 };
}

test('inspectDrain: вычисляет lowWalls, drainedWalls, missingWalls, outlets и covered', () => {
 const geom = makeRoofGeom({lowWallIndices: [0, 2]});
 const roofAtFn = (_target, x, y) => {
  // Wall midpoint y=0 -> edge 3.0 for low walls (x=0.5, 2.5), else 4.0; inside y>0 -> higher
  if (y > 0) return x < 1 || (x > 2 && x < 3) ? 3.5 : 3.5;
  return x < 1 || (x > 2 && x < 3) ? 3.0 : 4.0;
 };
 const res = inspectDrain(geom, {
  outletsFn: () => [{wall: 1, u: 2.0}],
  roofAtFn,
 });
 assert.deepEqual(res, {
  lowWalls: [1, 3],
  drainedWalls: [1],
  missingWalls: [3],
  outlets: [{wall: 1, u: 2.0}],
  covered: false,
 });

 // All low walls covered -> covered=true
 const full = inspectDrain(geom, {
  outletsFn: () => [{wall: 1, u: 2.0}, {wall: 3, u: 2.0}],
  roofAtFn,
 });
 assert.equal(full.covered, true);
 assert.deepEqual(full.missingWalls, []);

 // Zero low walls -> covered=false
 const none = inspectDrain(makeRoofGeom({lowWallIndices: []}), {
  outletsFn: () => [],
  roofAtFn,
 });
 assert.deepEqual(none.lowWalls, []);
 assert.equal(none.covered, false);

 // Negative: outlet on wall NOT recognized as lowEdge must throw AssertionError!
 assert.throws(
  () =>
   inspectDrain(geom, {
    outletsFn: () => [{wall: 2, u: 1.0}],
    roofAtFn,
   }),
  assert.AssertionError,
 );
});

test('diagnoseHouse: выбирает первую пробу reason==="outlets" только среди failed roof jobs и проверяет отказ', () => {
 const tmp = mkdtempSync(join(tmpdir(), 'gf8-drain-'));
 try {
  const geomBefore = makeRoofGeom({lowWallIndices: [0]});
  const geomAfter = makeRoofGeom({lowWallIndices: [0, 2]});
  const roofAtFn = (_t, x, y) => {
   if (y > 0) return 3.8;
   return x < 1 || (x > 2 && x < 3) ? 3.0 : 4.0;
  };
  const linkedRow = {
   id: 'h01',
   base: {hash: 'base-h'},
   jobs: [
    // Passed roof job (winner !== null) -> skipped
    {target: 'gable', winner: 0, trials: [{ok: false, reason: 'outlets'}]},
    // Wood job -> skipped
    {target: 'wood', winner: null, trials: [{ok: false, reason: 'outlets'}]},
    // Failed roof job -> pick FIRST exact reason === 'outlets' (index 1, skipping index 0 'свет')
    {
     target: 'hip',
     winner: null,
     trials: [
      {name: 'direct', ok: false, reason: 'свет'},
      {name: 'opt1', ok: false, reason: 'outlets'},
      {name: 'opt2', ok: false, reason: 'outlets'},
     ],
    },
   ],
  };
  const ctx = {
   lib: {},
   house: {card: {style: 1, id: 'h01'}},
   project: {input: {roof: 'flat'}},
   base: {hash: 'base-h'},
  };
  const outPath = join(tmp, 'h01.json');
  const res = diagnoseHouse(
   'h01',
   {
    ctx,
    linkedRow,
    options: (_proj, target) => [
     {name: 'direct', project: {tag: `${target}-0`}},
     {name: 'opt1', project: {tag: `${target}-1`}},
     {name: 'opt2', project: {tag: `${target}-2`}},
    ],
    inspectOption: (_ctx, proj) => {
     assert.equal(proj.tag, 'hip-1');
     return {ok: false, reason: 'outlets'};
    },
    corpusInspect: (_lib, proj) => ({
     observed: {geometry: proj.tag === 'hip-1' ? geomAfter : geomBefore},
    }),
    outletsFn: g => (g === geomBefore ? [{wall: 1, u: 2.0}] : [{wall: 1, u: 2.0}]),
    roofAtFn,
   },
   outPath,
  );
  const saved = JSON.parse(readFileSync(outPath, 'utf8'));
  assert.deepEqual(saved, res);
  assert.equal(res.rows.length, 1);
  assert.equal(res.rows[0].target, 'hip');
  assert.equal(res.rows[0].index, 1);
  assert.deepEqual(res.rows[0].before.missingWalls, []);
  assert.equal(res.rows[0].before.covered, true);
  assert.deepEqual(res.rows[0].after.missingWalls, [3]);
  assert.equal(res.rows[0].after.covered, false);

  // If inspectOption does NOT reproduce 'outlets' refusal -> throw AssertionError
  assert.throws(
   () =>
    diagnoseHouse(
     'h01',
     {
      ctx,
      linkedRow,
      options: () => [{project: {tag: '0'}}, {project: {tag: '1'}}],
      inspectOption: () => ({ok: false, reason: 'applied'}),
      corpusInspect: () => ({observed: {geometry: geomBefore}}),
      outletsFn: () => [],
      roofAtFn,
     },
     outPath,
    ),
   assert.AssertionError,
  );
 } finally {
  rmSync(tmp, {recursive: true, force: true});
 }
});
