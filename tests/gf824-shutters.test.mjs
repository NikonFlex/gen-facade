import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import test from 'node:test';
import {pathToFileURL} from 'node:url';
import {patchShutters} from '../tools/hybrid/gf824/shutters.mjs';

function applyGf821Trim(source) {
 const a = 'const width=o.width/2,a=.058*s,z=.035*s;';
 const b = `const fold=id===45&&id===k.h.c.gf821?2:1;
 const width=o.width/(2*fold),a=.058*s,z=.035*s*fold;`;
 const c = 'const p=bounds(k.parts);';
 const d = `if(id===h.c.gf821&&[39,40,54].includes(id)){
   const dy=id===54?-.12:.16;
   for(const p of k.parts)p.points=p.points.map(([x,y])=>[x,y+dy]);
  }
  ${c}`;
 return source.replace(a, b).replace(c, d);
}

test('patchShutters rejects source without gf821 patch and is pure', () => {
 const raw = readFileSync(resolve('tools/hybrid/fresh/synth/trim21.mjs'), 'utf8');
 assert.throws(() => patchShutters(raw));
 const afterGf821 = applyGf821Trim(raw);
 const copy = afterGf821;
 const patched = patchShutters(afterGf821);
 assert.equal(afterGf821, copy);
 assert.notEqual(patched, afterGf821);
});

test('patchShutters folds 45/47/48 without double-folding 45 and preserves board count from original', () => {
 const trimUrl = pathToFileURL(resolve('tools/hybrid/fresh/synth/trim21.mjs')).href;
 const shuttersUrl = pathToFileURL(resolve('tools/hybrid/gf824/shutters.mjs')).href;

 const script = `
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {registerHooks} from 'node:module';
import {patchShutters} from ${JSON.stringify(shuttersUrl)};

const trimUrl = ${JSON.stringify(trimUrl)};
const gf821a = 'const width=o.width/2,a=.058*s,z=.035*s;';
const gf821b = 'const fold=id===45&&id===k.h.c.gf821?2:1;\\n const width=o.width/(2*fold),a=.058*s,z=.035*s*fold;';
const gf821c = 'const p=bounds(k.parts);';
const gf821d = 'if(id===h.c.gf821&&[39,40,54].includes(id)){const dy=id===54?-.12:.16;for(const p of k.parts)p.points=p.points.map(([x,y])=>[x,y+dy]);}\\n  ' + gf821c;

registerHooks({
 load(url, ctx, next) {
  if (url === trimUrl) {
   const src = readFileSync(new URL(url), 'utf8').replace(gf821a, gf821b).replace(gf821c, gf821d);
   return {format: 'module', source: patchShutters(src), shortCircuit: true};
  }
  return next(url, ctx);
 },
});

const {build} = await import(trimUrl);

const makeWall = (index, width) => ({
 index,
 length: 8,
 start: [0, 0],
 end: [8, 0],
 top: [[0, 3], [8, 3]],
 openings: [{kind: 'window', u: 4, b: 0.9, t: 2.1, width}],
});

const makeH = (walls, extra = {}) => ({
 c: {level: 3, floors: 1, ...extra},
 r: {},
 colors: {accent: '#49635a', trim: '#ede3cd'},
 walls,
 screens: [],
 decks: [],
 metrics: {details: walls.map(w => ({items: w.openings.map(o => ({outer: {u: o.u, width: o.width, b: o.b, t: o.t}, parts: []}))}))},
});

const spanX = parts => {
 const xs = parts.flatMap(p => p.points.map(q => q[0]));
 const left = xs.filter(x => x < 4);
 return Math.max(...left) - Math.min(...left);
};
const maxDepth = parts => Math.max(...parts.map(p => p.z + p.depth));

// 1. Code 45 with BOTH gf821=45 and gf824.fold=true must NOT double-fold
{
 const w = makeWall(0, 1.0);
 const base = build(makeH([w]), w, 45, {scale: 1});
 const folded = build(makeH([w], {gf821: 45, gf824: {fold: true, walls: [0]}}), w, 45, {scale: 1});
 assert.ok(base.length > 0 && folded.length > 0);
 assert.ok(Math.abs(spanX(folded) - spanX(base) / 2) < 1e-6);
 assert.ok(Math.abs(maxDepth(folded) - maxDepth(base) * 2) < 1e-6);
}

// 2. Code 47: fold=true on wall 0 folds width /2, depth x2, and keeps board count of original 1.0m window
{
 const wOrig = makeWall(0, 1.0);
 const wWide = makeWall(0, 1.4);
 const origParts = build(makeH([wOrig]), wOrig, 47, {scale: 1});
 const foldedWide = build(makeH([wWide], {gf824: {fold: true, walls: [0], original: [[0, 0, 1.0]]}}), wWide, 47, {scale: 1});
 assert.equal(foldedWide.length, origParts.length);
 assert.ok(Math.abs(spanX(foldedWide) - (1.4 / 4 - 0.004)) < 1e-6);
 assert.ok(Math.abs(maxDepth(foldedWide) - maxDepth(origParts) * 2) < 1e-6);
}

// 3. Code 47: wall NOT in gf824.walls stays unfolded
{
 const w = makeWall(1, 1.0);
 const base = build(makeH([w]), w, 47, {scale: 1});
 const same = build(makeH([w], {gf824: {fold: true, walls: [0]}}), w, 47, {scale: 1});
 assert.deepEqual(same, base);
}

// 3b. Code 48: boards=true must NOT affect walls outside gf824.walls even if listed in original
{
 const wWide = makeWall(1, 1.4);
 const baseWide = build(makeH([wWide]), wWide, 48, {scale: 1});
 const outside = build(makeH([wWide], {gf824: {fold: false, boards: true, walls: [0], original: [[1, 0, 1.0]]}}), wWide, 48, {scale: 1});
 assert.deepEqual(outside, baseWide);
}

// 4. Code 48: boards=true without fold keeps board count from original, NO folding, exterior brace on top of two layers
{
 const wOrig = makeWall(0, 1.0);
 const wWide = makeWall(0, 1.4);
 const origParts = build(makeH([wOrig]), wOrig, 48, {scale: 1});
 const boardsOnly = build(makeH([wWide], {gf824: {fold: false, boards: true, walls: [0], original: [[0, 0, 1.0]]}}), wWide, 48, {scale: 1});
 assert.equal(boardsOnly.length, origParts.length);
 assert.ok(Math.abs(spanX(boardsOnly) - 0.7) < 1e-6);
 assert.ok(Math.abs(maxDepth(boardsOnly) - maxDepth(origParts)) < 1e-6);

 const folded = build(makeH([wWide], {gf824: {fold: true, walls: [0], original: [[0, 0, 1.0]]}}), wWide, 48, {scale: 1});
 assert.equal(folded.length, origParts.length);
 assert.ok(Math.abs(spanX(folded) - 0.35) < 1e-6);
 const boards=folded.filter(p=>p.depth===.028);
 assert.equal(boards.length,8);
 assert.deepEqual([...new Set(boards.map(p=>p.z))].sort(),[0,.028]);
 for(const p of boards) {
  const xs=p.points.map(pt=>pt[0]);
  assert.ok(Math.abs(Math.max(...xs)-Math.min(...xs)-(.35/2-.004))<1e-6);
 }
 assert.ok(Math.abs(maxDepth(folded)-(.056+.023))<1e-6);
 const odd=makeWall(0,1.15);
 assert.equal(build(makeH([odd], {gf824:{fold:true,walls:[0]}}),odd,48).length,0);
}
`;

 execFileSync(process.execPath, ['--input-type=module', '-e', script], {encoding: 'utf8'});
});
