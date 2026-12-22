import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {registerHooks} from 'node:module';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {patchRoof, verifyVents} from '../tools/hybrid/gf84/vent.mjs';

const ROOF21_PATH = resolve('tools/hybrid/fresh/synth/roof21.mjs');
const ROOF21_URL = pathToFileURL(ROOF21_PATH).href;
const H01_DIR = resolve('outputs/gf7/series471/source/houses/h01');

// Register hook before importing core.mjs / world33/cases.mjs so decor21 uses patched roof21.
const PATCHED_ROOF = patchRoof(readFileSync(ROOF21_PATH, 'utf8'));
registerHooks({
 load(url, context, nextLoad) {
  if (url === ROOF21_URL) {
   return {format: 'module', source: PATCHED_ROOF, shortCircuit: true};
  }
  return nextLoad(url, context);
 },
});

test('patchRoof: правит roof21.mjs и отказывает на неизвестном исходнике', () => {
 assert.ok(PATCHED_ROOF.includes('h.c.gf84Vent===true'));
 assert.ok(PATCHED_ROOF.includes('edgeY-.46,edgeY-.30,0,.82'));
 assert.ok(PATCHED_ROOF.includes('edgeY-.30,t,.66,.16'));
 assert.throws(() => patchRoof('export const x = 1;'), /roof21/);
});

test('patchRoof + registerHooks: реальный h01 gable без изменения старых файлов', async () => {
 const {generate} = await import('../tools/hybrid/fresh/synth/core.mjs');
 const {load} = await import('../tools/hybrid/fresh/world33/cases.mjs');
 const {DEFAULT_SITE, loadHouse} = await import('../tools/hybrid/gf5/measure.mjs');
 const {lib} = load(DEFAULT_SITE);
 const house = loadHouse({id: 'h01', dir: H01_DIR});
 const baseH = generate(lib, structuredClone(house.project.input));

 // Without flag: flat -> gable loses 128 vents (unchanged stock behavior)
 const noFlagInput = structuredClone(house.project.input);
 noFlagInput.roof = 'gable';
 noFlagInput.rise = 1.6;
 const noFlagH = generate(lib, noFlagInput);
 assert.equal(noFlagH.decor.parts.filter(p => p.id === 128).length, 0);

 // With gf84Vent=true (registered in lib.defaults copy without touching core.mjs):
 const ventLib = {...lib, defaults: {...lib.defaults, gf84Vent: false}};
 const ventH = generate(ventLib, {...noFlagInput, gf84Vent: true});
 const check = verifyVents(baseH, ventH);
 assert.equal(check.before, 6);
 assert.equal(check.after, 6);
 assert.equal(check.ok, true, check.reason);
 assert.equal(check.axes.length, 6);

 // Negative: dropping one vent part must fail verifyVents
 const broken = structuredClone(ventH);
 const dropIdx = broken.decor.parts.findIndex(p => p.id === 128);
 broken.decor.parts.splice(dropIdx, 1);
 assert.equal(verifyVents(baseH, broken).ok, false);

 // Negative: shifting vent axis must fail verifyVents
 const shifted = structuredClone(ventH);
 for (const p of shifted.decor.parts) {
  if (p.id === 128) p.points = p.points.map(([x, y]) => [x + 0.1, y]);
 }
 assert.equal(verifyVents(baseH, shifted).ok, false);

 // Negative: colliding non-128 part must fail verifyVents
 const collided = structuredClone(ventH);
 const one = collided.decor.parts.find(p => p.id === 128);
 collided.decor.parts.push({...one, id: 999});
 assert.equal(verifyVents(baseH, collided).ok, false);
});
