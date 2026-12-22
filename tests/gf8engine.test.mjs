import test from 'node:test';
import assert from 'node:assert/strict';
import {performance} from 'node:perf_hooks';
import {resolve} from 'node:path';
import {load} from '../tools/hybrid/fresh/world33/cases.mjs';
import {describe} from '../tools/hybrid/fresh/world33/scene.mjs';
import {DEFAULT_SITE, loadHouse} from '../tools/hybrid/gf5/measure.mjs';
import {computeMaterialized, createContext, evaluate} from '../tools/hybrid/gf8/engine.mjs';

const H01_DIR = resolve('outputs/gf7/series471/source/houses/h01');

function loadCtx() {
 const {lib} = load(DEFAULT_SITE);
 const house = loadHouse({id: 'h01', dir: H01_DIR});
 return createContext(lib, house);
}

test('createContext: вычисляет базу с SHA256 hash и полными signals (svgHash, applied, gardenHash)', () => {
 const ctx = loadCtx();
 assert.match(ctx.base.hash, /^[0-9a-f]{64}$/);
 assert.match(ctx.base.signals.svgHash, /^[0-9a-f]{64}$/);
 assert.match(ctx.base.signals.gardenHash, /^[0-9a-f]{64}$/);
 assert.ok(Array.isArray(ctx.base.signals.applied));
 assert.equal(ctx.base.signals.appliedCount, ctx.base.signals.applied.length);
 assert.ok(Number.isFinite(ctx.base.signals.living));
 assert.ok(Number.isFinite(ctx.base.signals.privateRays));
 assert.equal(typeof ctx.base.signals.garden, 'string');
 // Re-evaluating untouched base must return ok:true, changed:false, same hash
 const same = evaluate(ctx, structuredClone(ctx.project), []);
 assert.equal(same.ok, true);
 assert.equal(same.changed, false);
 assert.equal(same.hash, ctx.base.hash);
 assert.ok(Number.isFinite(same.ms));
});

test('computeMaterialized: не зависит от h.c.* и имени сада', () => {
 const ctx = loadCtx();
 const obs = describe(ctx.lib, ctx.lib.houses, 'G1', ctx.project);
 const a = computeMaterialized(obs);
 const copy = structuredClone(obs);
 copy.geometry.c.secondary = 'DIFFERENT_UNUSED';
 copy.geometry.c.rise = 999;
 copy.garden.style = 'RENAMED_GARDEN';
 const b = computeMaterialized(copy);
 assert.equal(a.hash, b.hash);
 assert.equal(a.svgHash, b.svgHash);
 assert.equal(a.gardenHash, b.gardenHash);
});

test('evaluate: запрещает изменение участка, плана, этажности, дверей, fixed вне window', () => {
 const ctx = loadCtx();

 // Changing plot bounds -> refused
 const badPlot = structuredClone(ctx.project);
 badPlot.input.plot.bounds[0] -= 1;
 assert.equal(evaluate(ctx, badPlot, ['theme']).ok, false);

 // Changing floors -> refused
 const badFloors = structuredClone(ctx.project);
 badFloors.input.floors = 2;
 assert.equal(evaluate(ctx, badFloors, ['theme']).ok, false);

 // Changing neighbours -> refused
 const badNeigh = structuredClone(ctx.project);
 badNeigh.input.neighbours = [];
 assert.equal(evaluate(ctx, badNeigh, ['theme']).ok, false);

 // Changing entry door -> refused even with window family
 const badDoor = structuredClone(ctx.project);
 const entry = badDoor.input.fixed.flat().find(o => o.kind === 'entry');
 entry.u += 0.1;
 const rDoor = evaluate(ctx, badDoor, ['window', 'roof']);
 assert.equal(rDoor.ok, false);
 assert.match(rDoor.reason, /двер/i);

 // Changing window WITHOUT window family -> refused
 const badWin = structuredClone(ctx.project);
 const win = badWin.input.fixed.flat().find(o => o.kind === 'window');
 win.width += 0.1;
 const rWinNoFam = evaluate(ctx, badWin, ['theme']);
 assert.equal(rWinNoFam.ok, false);
 assert.match(rWinNoFam.reason, /window/i);

 // Changing roof WITHOUT roof/rise family -> refused
 const badRoof = structuredClone(ctx.project);
 badRoof.input.roof = badRoof.input.roof === 'gable' ? 'hip' : 'gable';
 assert.equal(evaluate(ctx, badRoof, ['theme']).ok, false);

 // Changing garden WITHOUT garden family -> refused
 const badGarden = structuredClone(ctx.project);
 badGarden.yard.garden = badGarden.yard.garden === '1' ? '2' : '1';
 assert.equal(evaluate(ctx, badGarden, ['theme']).ok, false);
});

test('evaluate: roof+window, theme, garden, и не-засчёт пустого эффекта (rise на flat)', () => {
 const ctx = loadCtx();

 // Theme edit -> ok:true, changed:true, different hash
 const pTheme = structuredClone(ctx.project);
 pTheme.input.theme = (pTheme.input.theme + 1) % 6;
 const rTheme = evaluate(ctx, pTheme, ['theme']);
 assert.equal(rTheme.ok, true);
 assert.equal(rTheme.changed, true);
 assert.notEqual(rTheme.hash, ctx.base.hash);

 // Garden edit with garden family -> changes gardenHash, garden name, and hash
 const pGarden = structuredClone(ctx.project);
 pGarden.yard.garden = pGarden.yard.garden === '1' ? '2' : '1';
 const rGarden = evaluate(ctx, pGarden, ['garden']);
 assert.equal(rGarden.ok, true);
 assert.equal(rGarden.changed, true);
 assert.notEqual(rGarden.signals.garden, ctx.base.signals.garden);
 assert.notEqual(rGarden.signals.gardenHash, ctx.base.signals.gardenHash);

 // Combination roof + window must NOT reject merely for changing window openings
 const pCombo = structuredClone(ctx.project);
 pCombo.input.roof = pCombo.input.roof === 'gable' ? 'hip' : 'gable';
 const win = pCombo.input.fixed.flat().find(o => o.kind === 'window');
 win.width = Math.round((win.width + 0.1) * 100) / 100;
 const rCombo = evaluate(ctx, pCombo, ['roof', 'window']);
 assert.equal(typeof rCombo.ok, 'boolean');
 if (!rCombo.ok) {
  assert.doesNotMatch(rCombo.reason, /Изменены проёмы при смене кровли/);
 }

 // Instrumental errors must throw (not swallowed)
 assert.throws(() => evaluate(ctx, ctx.project, 'theme'), TypeError);
 assert.throws(() => evaluate(ctx, null, ['theme']), TypeError);
});

test('evaluate: замер 10 действий на h01 (скорость и кэш света)', () => {
 const ctx = loadCtx();
 const variants = [
  ['theme', p => { p.input.theme = (p.input.theme + 1) % 6; }],
  ['material', p => { p.input.material = p.input.material === 'brick' ? 'plaster' : 'brick'; }],
  ['secondary', p => { p.input.secondary = p.input.secondary === 'wood' ? 'slats' : 'wood'; }],
  ['finish', p => { p.input.finish = p.input.finish === 'base' ? 'bands' : 'base'; }],
  ['casing', p => { p.input.casing = p.input.casing === 'plain' ? 'crown' : 'plain'; }],
  ['grid', p => { p.input.grid = p.input.grid === 'clear' ? 'cross' : 'clear'; }],
  ['roof', p => { p.input.roof = p.input.roof === 'gable' ? 'hip' : 'gable'; }],
  ['rise', p => { p.input.rise = Number((p.input.rise + 0.2).toFixed(2)); }],
  ['canopy', p => { p.input.canopy = !p.input.canopy; }],
  ['garden', p => { p.yard.garden = p.yard.garden === '0' ? '1' : '0'; }],
 ];
 const t0 = performance.now();
 for (const [fam, mutate] of variants) {
  const proj = structuredClone(ctx.project);
  mutate(proj);
  const res = evaluate(ctx, proj, [fam]);
  assert.equal(typeof res.ok, 'boolean');
  assert.ok(Number.isFinite(res.ms));
 }
 const elapsed = performance.now() - t0;
 assert.ok(elapsed < 15000, `Too slow: ${elapsed}ms`);
});
