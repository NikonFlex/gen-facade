import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import test from 'node:test';
import {pathToFileURL} from 'node:url';
import {patchFinishes, verifyTint} from '../tools/hybrid/gf84/tint.mjs';

const finishesPath = resolve('tools/hybrid/fresh/synth/finishes.mjs');
const finishesSource = readFileSync(finishesPath, 'utf8');

function makeHouse({
 entryColor = '#c0a080',
 entryDelta = 0.06,
 entryMaterial = 'wood',
 entryRole = 'accent',
 entryExposed = 5.2,
 entryTo = 4.0,
 secondColor = '#808080',
 colors = {main: '#d8d0c8', accent: '#c0a080', plinth: '#606060', trim: '#202020', roof: '#303030'},
 decorParts = [{id: 47, wall: 0, color: '#c0a080'}],
 roofForm = {kind: 'gable'},
} = {}) {
 return {
  colors: structuredClone(colors),
  roofForm: structuredClone(roofForm),
  decor: {parts: structuredClone(decorParts)},
  walls: [
   {
    index: 0,
    length: 10,
    openings: [{kind: 'entry', u: 2.5, width: 1.0, b: 0, t: 2.1}],
   },
   {
    index: 1,
    length: 8,
    openings: [],
   },
  ],
  metrics: {
   finishes: {
    zones: [
     {
      wall: 0,
      from: 1.0,
      to: entryTo,
      bottom: 0,
      top: 3.0,
      role: entryRole,
      material: entryMaterial,
      exposed: entryExposed,
      area: 7.0,
      gross: 9.1,
      color: entryColor,
      main: {from: entryColor, to: colors.main, lightness: 0.1, delta: entryDelta},
      roof: {from: entryColor, to: colors.roof, lightness: 0.1, delta: 0.2},
      trim: {from: entryColor, to: colors.trim, lightness: 0.1, delta: 0.3},
     },
     {
      wall: 1,
      from: 0,
      to: 8.0,
      bottom: 0,
      top: 1.2,
      role: 'accent',
      material: 'brick',
      exposed: 9.6,
      area: 9.6,
      gross: 9.6,
      color: secondColor,
      main: {from: secondColor, to: colors.main, lightness: 0.2, delta: 0.25},
      roof: {from: secondColor, to: colors.roof, lightness: 0.2, delta: 0.25},
      trim: {from: secondColor, to: colors.trim, lightness: 0.2, delta: 0.25},
     },
    ],
   },
  },
 };
}

test('patchFinishes is pure, injects strict 8/9 entry-wood recolor, and rejects missing anchor', () => {
 const original = finishesSource;
 const patched = patchFinishes(original);
 assert.equal(finishesSource, original);
 assert.notEqual(patched, original);
 assert.match(patched, /gf84Tint===8\|\|c\.gf84Tint===9/);
 assert.match(patched, /lib\.themes\?\.\[c\.gf84Tint\]\?\.colors\?\.accent/);
 assert.match(patched, /entryZones/);
 assert.throws(() => patchFinishes('export function finishes() { return {}; }'));
 assert.doesNotThrow(() => patchFinishes(original.replace(/from '\.\/colour\.mjs'/, "from '../x/colour.mjs'")));
});

test('verifyTint accepts isolated entry wood recolor and rejects leaks or mismatches', () => {
 const beforeH = makeHouse();
 const afterH = makeHouse({entryColor: '#c29864', entryDelta: 0.204});
 const ok = verifyTint(beforeH, afterH, '#c29864');
 assert.equal(ok.ok, true);
 assert.equal(ok.reason, '');
 assert.equal(ok.before, 0.06);
 assert.equal(ok.after, 0.204);

 const wrongColor = verifyTint(beforeH, afterH, '#b07c45');
 assert.equal(wrongColor.ok, false);

 const changedOtherZone = makeHouse({entryColor: '#c29864', entryDelta: 0.204, secondColor: '#c29864'});
 assert.equal(verifyTint(beforeH, changedOtherZone, '#c29864').ok, false);

 const changedColors = makeHouse({
  entryColor: '#c29864',
  entryDelta: 0.204,
  colors: {main: '#d8d0c8', accent: '#c29864', plinth: '#606060', trim: '#202020', roof: '#303030'},
 });
 assert.equal(verifyTint(beforeH, changedColors, '#c29864').ok, false);

 const changedDecor = makeHouse({
  entryColor: '#c29864',
  entryDelta: 0.204,
  decorParts: [{id: 47, wall: 0, color: '#c29864'}],
 });
 assert.equal(verifyTint(beforeH, changedDecor, '#c29864').ok, false);

 const nonWood = makeHouse({entryColor: '#c29864', entryDelta: 0.204, entryMaterial: 'brick'});
 assert.equal(verifyTint(beforeH, nonWood, '#c29864').ok, false);

 const noDoorCover = makeHouse({entryColor: '#c29864', entryDelta: 0.204, entryTo: 2.0});
 assert.equal(verifyTint(beforeH, noDoorCover, '#c29864').ok, false);

 const untouched = makeHouse();
 assert.equal(verifyTint(beforeH, untouched, '#c29864').ok, false);
});

test('smoke via node registerHooks in child process over gf83/local winner 471-h11', () => {
 const tintUrl = pathToFileURL(resolve('tools/hybrid/gf84/tint.mjs')).href;
 const casesUrl = pathToFileURL(resolve('tools/hybrid/fresh/world33/cases.mjs')).href;
 const coreUrl = pathToFileURL(resolve('tools/hybrid/fresh/synth/core.mjs')).href;
 const measureUrl = pathToFileURL(resolve('tools/hybrid/gf5/measure.mjs')).href;
 const patchUrl = pathToFileURL(resolve('tools/hybrid/gf8/gallery/patch.mjs')).href;
 const runUrl = pathToFileURL(resolve('tools/hybrid/gf82/run.mjs')).href;
 const targetFinishesUrl = pathToFileURL(finishesPath).href;

 const script = `
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {registerHooks} from 'node:module';
import {patchFinishes, verifyTint} from ${JSON.stringify(tintUrl)};

const targetUrl = ${JSON.stringify(targetFinishesUrl)};
registerHooks({
 load(url, context, nextLoad) {
  if (url === targetUrl) {
   const src = readFileSync(new URL(url), 'utf8');
   return {format: 'module', source: patchFinishes(src), shortCircuit: true};
  }
  return nextLoad(url, context);
 },
});

const {load} = await import(${JSON.stringify(casesUrl)});
const {generate, sheet, wallImage} = await import(${JSON.stringify(coreUrl)});
const {DEFAULT_SITE} = await import(${JSON.stringify(measureUrl)});
const {applyPatch} = await import(${JSON.stringify(patchUrl)});
const {context} = await import(${JSON.stringify(runUrl)});

const {lib} = load(DEFAULT_SITE);
const testLib = {...lib, defaults: {...lib.defaults, gf84Tint: null}};
const id = '471-h11';
const ctx = context(lib, id);
const doc = JSON.parse(readFileSync('outputs/gf83/local/' + id + '.json', 'utf8'));
const winner = doc.trials[doc.picks.color];
assert.ok(winner && winner.ok && winner.patch);
const baseProj = applyPatch(ctx.project, winner.patch);

// Non-8/9 value must be a no-op
const baseH = generate(testLib, structuredClone(baseProj.input));
const ignoredInput = structuredClone(baseProj.input);
ignoredInput.gf84Tint = 7;
const ignoredH = generate(testLib, ignoredInput);
assert.deepEqual(
 baseH.metrics.finishes.zones.map(z => z.color),
 ignoredH.metrics.finishes.zones.map(z => z.color),
);

const results = [];
for (const tint of [8, 9]) {
 const expected = testLib.themes[tint].colors.accent;
 const nextInput = structuredClone(baseProj.input);
 nextInput.gf84Tint = tint;
 const afterH = generate(testLib, nextInput);
 const check = verifyTint(baseH, afterH, expected);
 assert.equal(check.ok, true, 'tint ' + tint + ': ' + check.reason);
 const svg = sheet(afterH);
 const tex = wallImage(afterH, afterH.walls[0]);
 assert.ok(svg.toLowerCase().includes(expected.toLowerCase()), 'sheet must include tint color');
 assert.ok(tex.toLowerCase().includes(expected.toLowerCase()), 'wallImage for 3D must include tint color');
 results.push({tint, expected, before: check.before, after: check.after});
}
process.stdout.write(JSON.stringify(results));
`;

 const out = execFileSync(process.execPath, ['--input-type=module', '-e', script], {
  encoding: 'utf8',
 });
 const parsed = JSON.parse(out);
 assert.equal(parsed.length, 2);
 assert.equal(parsed[0].tint, 8);
 assert.equal(parsed[1].tint, 9);
 assert.ok(Number.isFinite(parsed[0].before) && Number.isFinite(parsed[0].after));
 assert.ok(Number.isFinite(parsed[1].before) && Number.isFinite(parsed[1].after));
});
