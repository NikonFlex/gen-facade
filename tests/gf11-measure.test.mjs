import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import test from 'node:test';
import {DEFAULT_SITE} from '../tools/hybrid/gf5/measure.mjs';
import {load} from '../tools/hybrid/fresh/world33/cases.mjs';
import {measure} from '../tools/hybrid/gf11/measure.mjs';

const {lib} = load(DEFAULT_SITE);

function loadTrainItem(index = 0) {
 const panel = JSON.parse(readFileSync('outputs/gf10/panel.json', 'utf8'));
 return panel.train[index];
}

function makeScene(item) {
 const project = JSON.parse(readFileSync(join(item.dir, 'project.json'), 'utf8'));
 const plan = JSON.parse(readFileSync(join(item.dir, 'plan.json'), 'utf8'));
 const fixed = structuredClone(project.input.fixed);
 const doors = fixed.map(row => row.filter(o => o.kind !== 'window'));
 const input = {...structuredClone(project.input), fixed: null};
 return {scene: {input, doors, plan}, fixed};
}

test('measure returns absolute metrics for valid train house without thresholds', () => {
 const item = loadTrainItem(0);
 const {scene, fixed} = makeScene(item);
 const res = measure(lib, scene, fixed);
 if (!res.ok) {
  // If the original train house happens to have a shutter < 0.15m, verify the refusal reason explicitly.
  assert.match(res.reason, /ставн/i);
  return;
 }
 assert.equal(typeof res.hash, 'string');
 assert.equal(res.hash.length, 64);
 assert.ok(res.lux && Object.keys(res.lux).length > 0);
 assert.ok(Object.values(res.lux).every(v => Number.isFinite(v)));
 assert.ok(Object.values(res.rays).every(v => Number.isFinite(v)));
 for (const f of scene.plan.floors) {
  for (const r of f.rooms) {
   if (['living', 'bedroom', 'kitchen'].includes(r.use)) {
    assert.ok(Number.isFinite(res.lux[r.id]), `Missing lux for ${r.id}`);
   }
   if (r.use === 'bedroom') assert.ok(Number.isFinite(res.rays[r.id]), `Missing rays for ${r.id}`);
  }
 }
 assert.ok(res.quality && Array.isArray(res.quality.corner) && Array.isArray(res.quality.rhythm));
 assert.ok(res.quality.mirror === null || Number.isFinite(res.quality.mirror));
 assert.equal(typeof res.covered, 'boolean');
 assert.ok(res.heads === null || typeof res.heads === 'boolean');
 assert.ok(res.glazing === null || typeof res.glazing === 'boolean');
 assert.ok(res.axes === null || Number.isFinite(res.axes));
 assert.ok(Number.isInteger(res.windows) && res.windows > 0);
 assert.ok(Number.isInteger(res.outlets) && res.outlets >= 0);
 assert.ok(Array.isArray(res.applied));
});

test('measure succeeds on at least one train house in panel.train', () => {
 let okCount = 0;
 for (let i = 0; i < 6; i++) {
  const {scene, fixed} = makeScene(loadTrainItem(i));
  const res = measure(lib, scene, fixed);
  if (res.ok) {
   okCount++;
   assert.equal(res.hash.length, 64);
   assert.ok(Object.values(res.lux).every(Number.isFinite));
   assert.ok(Object.values(res.rays).every(Number.isFinite));
  }
 }
 assert.ok(okCount >= 1);
});

test('measure rejects modified doors and invalid grid', () => {
 const {scene, fixed} = makeScene(loadTrainItem(0));
 const badDoor = structuredClone(fixed);
 const entry = badDoor.flat().find(o => o.kind === 'entry');
 entry.u += 0.1;
 const r1 = measure(lib, scene, badDoor);
 assert.equal(r1.ok, false);
 assert.match(r1.reason, /двер/i);

 const offGrid = structuredClone(fixed);
 const win = offGrid.flat().find(o => o.kind === 'window');
 win.u += 0.013;
 const r2 = measure(lib, scene, offGrid);
 assert.equal(r2.ok, false);
 assert.ok(r2.reason.length > 0);
});

test('measure throws on invalid scene contract instead of returning refusal', () => {
 const {scene, fixed} = makeScene(loadTrainItem(0));
 assert.throws(() => measure(lib, {...scene, input: {...scene.input, fixed}}, fixed), TypeError);
 assert.throws(() => measure(lib, null, fixed), TypeError);
});
