import test from 'node:test';
import assert from 'node:assert/strict';
import {resolve} from 'node:path';
import {load} from '../tools/hybrid/fresh/world33/cases.mjs';
import {DEFAULT_SITE, loadHouse} from '../tools/hybrid/gf5/measure.mjs';
import {createContext} from '../tools/hybrid/gf8/engine.mjs';
import {inspectOption} from '../tools/hybrid/gf8/linked/check.mjs';

const H05_DIR = resolve('outputs/gf7/series471/source/houses/h05');

function loadH05Ctx() {
 const {lib} = load(DEFAULT_SITE);
 const house = loadHouse({id: 'h05', dir: H05_DIR});
 return createContext(lib, house);
}

test('inspectOption h05: wood + finish=entry проходит с met=true и полными facts', () => {
 const ctx = loadH05Ctx();
 const p = structuredClone(ctx.project);
 p.input.secondary = 'wood';
 p.input.finish = 'entry';
 const res = inspectOption(ctx, p, 'wood');
 assert.equal(res.ok, true, res.reason);
 assert.equal(res.met, true);
 assert.equal(res.clean, res.signals.checks.every(c => c === 0));
 assert.match(res.hash, /^[0-9a-f]{64}$/);
 assert.equal(res.facts.entryCovered, true);
 assert.equal(res.facts.zoneMaterial, 'wood');
 assert.equal(res.facts.zoneRole, 'accent');
 assert.ok(res.facts.woodExposedArea > 0);
 assert.ok(res.facts.exposedMain > 0);
 assert.equal(typeof res.facts.baseMaterial, 'string');
 assert.ok(Number.isFinite(res.facts.entryWallMainExposed));
 assert.ok(Number.isFinite(res.facts.accentMainDelta));
 assert.equal(typeof res.facts.outletsBefore, 'number');
 assert.equal(typeof res.facts.outletsAfter, 'number');
 assert.ok(Array.isArray(res.facts.addedCodes));
 assert.ok(Array.isArray(res.facts.lostCodes));
});

test('inspectOption h05: негативные случаи — base вместо entry, потеря decor.items, не-roof код, запрещённый код, чужое поле', () => {
 const ctx = loadH05Ctx();

 // wood with finish='base' -> ok may be true, but met MUST be false!
 const pBase = structuredClone(ctx.project);
 pBase.input.secondary = 'wood';
 pBase.input.finish = 'base';
 const rBase = inspectOption(ctx, pBase, 'wood');
 assert.equal(rBase.met, false);

 // roof: dropping an existing decor.items code -> refused by whitelist
 const pDrop = structuredClone(ctx.project);
 pDrop.input.roof = 'gable';
 pDrop.input.decor.items = pDrop.input.decor.items.slice(1);
 const rDrop = inspectOption(ctx, pDrop, 'gable');
 assert.equal(rDrop.ok, false);
 assert.equal(rDrop.met, false);
 assert.equal(rDrop.clean, false);

 // roof: adding non-roof decor code (1 = wall fachwerk) -> refused by whitelist
 const pNonRoof = structuredClone(ctx.project);
 pNonRoof.input.roof = 'gable';
 pNonRoof.input.decor.items = [...pNonRoof.input.decor.items, 1];
 const rNonRoof = inspectOption(ctx, pNonRoof, 'gable');
 assert.equal(rNonRoof.ok, false);
 assert.equal(rNonRoof.met, false);

 // roof: adding forbidden code -> refused by whitelist
 const forbidCode = ctx.project.input.decor.forbid[0];
 const pForbid = structuredClone(ctx.project);
 pForbid.input.roof = 'gable';
 pForbid.input.decor.items = [...pForbid.input.decor.items, forbidCode];
 assert.equal(inspectOption(ctx, pForbid, 'gable').ok, false);

 // roof: adding chimney code 114 (in catalog21 'roof' group, NOT in allowed list) -> refused!
 const pChimney = structuredClone(ctx.project);
 pChimney.input.roof = 'gable';
 pChimney.input.decor.items = [...pChimney.input.decor.items, 114];
 const rChimney = inspectOption(ctx, pChimney, 'gable');
 assert.equal(rChimney.ok, false);
 assert.match(rChimney.reason, /114/);

 // roof: reordering original prefix -> refused
 const pReorder = structuredClone(ctx.project);
 pReorder.input.roof = 'gable';
 const items = [...pReorder.input.decor.items];
 [items[0], items[1]] = [items[1], items[0]];
 pReorder.input.decor.items = items;
 assert.equal(inspectOption(ctx, pReorder, 'gable').ok, false);

 // roof: duplicate added allowed code (116, 116) -> refused
 const pDup = structuredClone(ctx.project);
 pDup.input.roof = 'gable';
 pDup.input.decor.items = [...pDup.input.decor.items.filter(id => id !== 116)];
 const baseItems = pDup.input.decor.items;
 const pDupCtx = {...ctx, project: structuredClone(pDup)};
 const pDupNext = structuredClone(pDup);
 pDupNext.input.decor.items = [...baseItems, 116, 116];
 assert.equal(inspectOption(pDupCtx, pDupNext, 'gable').ok, false);

 // wood: changing unrelated field (theme) -> refused by whitelist
 const pExtra = structuredClone(ctx.project);
 pExtra.input.secondary = 'wood';
 pExtra.input.finish = 'entry';
 pExtra.input.theme = (pExtra.input.theme + 1) % 6;
 assert.equal(inspectOption(ctx, pExtra, 'wood').ok, false);

 // Invalid target -> throws TypeError (instrumental error)
 assert.throws(() => inspectOption(ctx, ctx.project, 'unknown'), TypeError);
});

test('inspectOption h05: смена крыши (shed -> gable) проверяет реальную геометрию скатов', () => {
 const ctx = loadH05Ctx();
 const p = structuredClone(ctx.project);
 p.input.roof = 'gable';
 p.input.rise = 1.6;
 const res = inspectOption(ctx, p, 'gable');
 assert.equal(typeof res.ok, 'boolean');
 if (res.ok) {
  assert.equal(res.facts.roof, 'gable');
  assert.equal(res.facts.roofGeometryChanged, true);
  assert.equal(res.facts.svgChanged, true);
  assert.ok(res.facts.planesCount > 0);
  assert.equal(res.met, true);
 } else {
  assert.equal(res.met, false);
  assert.equal(res.clean, false);
 }
});
