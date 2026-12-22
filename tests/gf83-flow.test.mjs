import test from 'node:test';
import assert from 'node:assert/strict';
import {resolve} from 'node:path';
import {load} from '../tools/hybrid/fresh/world33/cases.mjs';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {DEFAULT_SITE, loadHouse} from '../tools/hybrid/gf5/measure.mjs';
import {flow} from '../tools/hybrid/gf83/flow.mjs';

const H07_DIR = resolve('outputs/gf7/series471/source/houses/h07');
const H14_DIR = resolve('outputs/gf7/series471/source/houses/h14');

function buildHouse(dir, id, roof) {
 const {lib} = load(DEFAULT_SITE);
 const house = loadHouse({id, dir});
 const p = structuredClone(house.project.input);
 p.roof = roof;
 delete p.gableForm;
 if (p.rise < 1) p.rise = 1.6;
 return generate(lib, p);
}

test('flow: отклоняет неподдерживаемые крыши (hip, flat, fold, gableForm, blocks)', () => {
 const h = buildHouse(H07_DIR, 'h07', 'gable');

 // hip -> unsupported
 const hip = structuredClone(h);
 hip.c = {...hip.c, roof: 'hip'};
 const rHip = flow(hip);
 assert.equal(rHip.ok, false);
 assert.match(rHip.reason, /поддержива/i);

 // flat -> unsupported
 const flat = structuredClone(h);
 flat.c = {...flat.c, roof: 'flat'};
 assert.equal(flow(flat).ok, false);

 // non-zero fold -> unsupported
 const fold = structuredClone(h);
 fold.c = {...fold.c, fold: 0.3};
 assert.equal(flow(fold).ok, false);

 // compound gableForm -> unsupported
 const compound = structuredClone(h);
 compound.c = {...compound.c, gableForm: 'compound'};
 assert.equal(flow(compound).ok, false);

 // blocks with own planes -> unsupported
 const blocked = structuredClone(h);
 blocked.blocks = [{id: 'b1', planes: [[0.2, 0, 3]]}];
 assert.equal(flow(blocked).ok, false);

 // non-opposite gable slopes -> rejected
 const badSlopes = structuredClone(h);
 badSlopes.planes[1] = [0.2, 0.1, badSlopes.planes[1][2]];
 assert.equal(flow(badSlopes).ok, false);
 assert.match(flow(badSlopes).reason, /уклон/i);

 // ridge outside plan polygon -> rejected
 const ridgeOut = structuredClone(h);
 ridgeOut.planes = [[0.4, 0, 10], [-0.4, 0, -50]];
 assert.equal(flow(ridgeOut).ok, false);
 assert.match(flow(ridgeOut).reason, /конёк/i);

 // h.pts out of sync with wall start/end -> rejected
 const badPts = structuredClone(h);
 badPts.pts[0] = [badPts.pts[0][0] + 0.5, badPts.pts[0][1]];
 assert.equal(flow(badPts).ok, false);
 assert.match(flow(badPts).reason, /привязк/i);

 // plane with zero receiving walls -> rejected (degenerate plane below roofAt)
 const emptyPlane = structuredClone(h);
 emptyPlane.planes[0] = [emptyPlane.planes[0][0], emptyPlane.planes[0][1], emptyPlane.planes[0][2] + 50];
 assert.equal(flow(emptyPlane).ok, false);
 assert.match(flow(emptyPlane).reason, /принимающая стена|конёк/i);
});

test('flow: реальный smoke 471-h07 gable и 471-h14 gable видят пропуски на стенах 4 и 6', () => {
 for (const [dir, id] of [[H07_DIR, 'h07'], [H14_DIR, 'h14']]) {
  const h = buildHouse(dir, id, 'gable');
  const res = flow(h);
  assert.equal(res.ok, false, `${id} gable should flag missing bay walls 4,6`);
  assert.equal(res.paths.length, 2);
  assert.ok(res.missingWalls.includes(4), `${id}: missing wall 4 in ${JSON.stringify(res)}`);
  assert.ok(res.missingWalls.includes(6), `${id}: missing wall 6 in ${JSON.stringify(res)}`);
  assert.ok(res.lowWalls.length >= 2);
  assert.equal(typeof res.outlets, 'number');
  assert.match(res.reason, /4/);
  assert.match(res.reason, /6/);
 }
});

test('flow: реальный smoke 471-h07 shed покрывает все нижние кромки', () => {
 const h = buildHouse(H07_DIR, 'h07', 'shed');
 const res = flow(h);
 assert.equal(res.paths.length, 1);
 assert.deepEqual(res.lowWalls, [1]);
 assert.deepEqual(res.missingWalls, []);
 assert.equal(res.ok, true, res.reason);
 assert.ok(res.outlets >= 1);
});
