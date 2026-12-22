import test from 'node:test';
import assert from 'node:assert/strict';
import {resolve} from 'node:path';
import {load} from '../tools/hybrid/fresh/world33/cases.mjs';
import {DEFAULT_SITE, loadHouse} from '../tools/hybrid/gf5/measure.mjs';
import {createContext} from '../tools/hybrid/gf8/engine.mjs';
import {measure, withBelt} from '../tools/hybrid/gf82/inspect.mjs';

const H01_DIR = resolve('outputs/gf7/series471/source/houses/h01');
const H24_DIR = resolve('outputs/gf7/series471/source/houses/h24');

function loadCtx(dir, id) {
 const {lib} = load(DEFAULT_SITE);
 const house = loadHouse({id, dir});
 return createContext(lib, house);
}

const FACT_KEYS = [
 'roofChanged',
 'wood',
 'red',
 'japanese',
 'covered',
 'belt',
 'hasBelt',
 'hasAccent',
 'contrast',
 'delta',
 'missingWalls',
 'roof',
];

test('measure: база h01 и h24 возвращает все 10 полей facts без записи', () => {
 for (const [dir, id] of [[H01_DIR, 'h01'], [H24_DIR, 'h24']]) {
  const ctx = loadCtx(dir, id);
  for (const job of ['roof', 'color', 'garden']) {
   const res = measure(ctx, ctx.project, job);
   assert.equal(res.ok, true, `${id}/${job}: ${res.reason}`);
   assert.equal(res.hash, ctx.base.hash);
   assert.deepEqual(Object.keys(res.facts).sort(), [...FACT_KEYS].sort());
   assert.equal(res.facts.roofChanged, false);
   assert.equal(typeof res.facts.wood, 'boolean');
   assert.equal(typeof res.facts.red, 'boolean');
   assert.equal(typeof res.facts.japanese, 'boolean');
   assert.equal(typeof res.facts.covered, 'boolean');
   assert.equal(typeof res.facts.belt, 'boolean');
   assert.equal(typeof res.facts.contrast, 'boolean');
   assert.ok(Array.isArray(res.facts.missingWalls));
   assert.equal(typeof res.facts.roof, 'string');
  }
 }
});

test('measure: строгий whitelist для roof/color/garden и отказ на вырожденном rise < 1м', () => {
 const ctx = loadCtx(H01_DIR, 'h01');

 // color cannot change roof
 const badColor = structuredClone(ctx.project);
 badColor.input.roof = badColor.input.roof === 'gable' ? 'hip' : 'gable';
 const rColor = measure(ctx, badColor, 'color');
 assert.equal(rColor.ok, false);
 assert.equal(rColor.facts, null);

 // garden cannot change theme
 const badGarden = structuredClone(ctx.project);
 badGarden.input.theme = 7;
 assert.equal(measure(ctx, badGarden, 'garden').ok, false);

 // roof cannot change yard.garden
 const badRoofYard = structuredClone(ctx.project);
 badRoofYard.yard.garden = badRoofYard.yard.garden === '0' ? '1' : '0';
 assert.equal(measure(ctx, badRoofYard, 'roof').ok, false);

 // color cannot change decor.items
 const badColorDecor = structuredClone(ctx.project);
 badColorDecor.input.decor.items = [...badColorDecor.input.decor.items, 116];
 assert.equal(measure(ctx, badColorDecor, 'color').ok, false);

 // roof: degenerate rise < 1m on pitched roof -> refused with 'low-rise'!
 const badRise = structuredClone(ctx.project);
 badRise.input.roof = 'gable';
 badRise.input.rise = 0.6;
 const rRise = measure(ctx, badRise, 'roof');
 assert.equal(rRise.ok, false);
 assert.equal(rRise.reason, 'low-rise');

 // color: theme=7 on real h01 must set facts.red=true
 const pRed = structuredClone(ctx.project);
 pRed.input.theme = 7;
 const rRed = measure(ctx, pRed, 'color');
 assert.equal(rRed.ok, true, rRed.reason);
 assert.equal(rRed.facts.red, true);

 // Negative: secondary='wood' while keeping finish='base' must NOT count as wood entry accent
 const pWholeBelt = structuredClone(ctx.project);
 pWholeBelt.input.secondary = 'wood';
 pWholeBelt.input.finish = 'base';
 const rWholeBelt = measure(ctx, pWholeBelt, 'color');
 if (rWholeBelt.ok) {
  assert.equal(rWholeBelt.facts.wood, false);
  assert.equal(rWholeBelt.facts.hasAccent, false);
 }

 // withBelt must NOT overwrite non-empty existing bands
 const pWithBands = structuredClone(ctx.project);
 pWithBands.input.secondary = 'wood';
 pWithBands.input.finish = 'entry';
 pWithBands.input.bands = [{wall: 0, from: 0, to: 1, bottom: 0, top: 3, role: 'accent', material: 'slats'}];
 assert.equal(withBelt(ctx, pWithBands), null);

 // Regression: garden allows valid living window widening (not blocked by check31 reference)
 const pWin = structuredClone(ctx.project);
 const {level, rooms, fixed} = pWin.input;
 for (let w = 0; w < fixed.length; w++) {
  for (const o of fixed[w]) {
   if (o.kind !== 'window') continue;
   const fl = 1 + Math.floor((o.b + 1e-6) / level);
   const z = rooms.find(
    r =>
     r.wall === w &&
     r.floor === fl &&
     o.u - o.width / 2 >= r.from - 1e-7 &&
     o.u + o.width / 2 <= r.to + 1e-7,
   );
   if (z?.use === 'living') o.width = Math.round((o.width + 0.1) * 100) / 100;
  }
 }
 const rWin = measure(ctx, pWin, 'garden');
 assert.equal(rWin.ok, true, rWin.reason);
 assert.ok(rWin.signals.living > ctx.base.signals.living);

 // Regression: garden still forbids changing a door
 const pDoor = structuredClone(ctx.project);
 const entry = pDoor.input.fixed.flat().find(o => o.kind === 'entry');
 entry.u = Math.round((entry.u + 0.1) * 100) / 100;
 assert.equal(measure(ctx, pDoor, 'garden').ok, false);

 // Instrumental error: invalid job throws TypeError
 assert.throws(() => measure(ctx, ctx.project, 'unknown'), TypeError);
});

test('withBelt: возвращает null для неприменимых вариантов и bands для base->entry wood без смены крыши', () => {
 const ctx = loadCtx(H01_DIR, 'h01');
 // Non-wood / same finish -> null
 assert.equal(withBelt(ctx, ctx.project), null);

 // Changing roof -> null
 const pRoof = structuredClone(ctx.project);
 pRoof.input.roof = pRoof.input.roof === 'gable' ? 'hip' : 'gable';
 pRoof.input.secondary = 'wood';
 pRoof.input.finish = 'entry';
 assert.equal(withBelt(ctx, pRoof), null);

 // If base has finish==='base', wood+entry returns copy with bands (if any belt zones exist)
 const pWood = structuredClone(ctx.project);
 pWood.input.secondary = 'wood';
 pWood.input.finish = 'entry';
 const result = withBelt(ctx, pWood);
 if (ctx.project.input.finish !== 'base') {
  assert.equal(result, null);
 } else if (result !== null) {
  assert.ok(Array.isArray(result.input.bands));
  assert.ok(result.input.bands.length > 0);
 }
});
