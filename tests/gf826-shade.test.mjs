import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import test from 'node:test';
import {pathToFileURL} from 'node:url';
import {patchShutters} from '../tools/hybrid/gf824/shutters.mjs';
import {patchShade} from '../tools/hybrid/gf826/shade.mjs';

function applyGf821AndGf824(source) {
 const gf821a = 'const width=o.width/2,a=.058*s,z=.035*s;';
 const gf821b = 'const fold=id===45&&id===k.h.c.gf821?2:1;\n const width=o.width/(2*fold),a=.058*s,z=.035*s*fold;';
 const gf821c = 'const p=bounds(k.parts);';
 const gf821d = `if(id===h.c.gf821&&[39,40,54].includes(id)){
   const dy=id===54?-.12:.16;
   for(const p of k.parts)p.points=p.points.map(([x,y])=>[x,y+dy]);
  }
  ${gf821c}`;
 return patchShutters(source.replace(gf821a, gf821b).replace(gf821c, gf821d));
}

test('patchShade is pure and requires GF824-patched trim21.mjs', () => {
 const raw = readFileSync(resolve('tools/hybrid/fresh/synth/trim21.mjs'), 'utf8');
 const gf824 = applyGf821AndGf824(raw);
 const copy = gf824;
 const patched = patchShade(gf824);
 assert.equal(gf824, copy);
 assert.notEqual(patched, gf824);
 assert.throws(() => patchShade('export function build(){return [];}'));
});

test('patchShade preserves anchors only, skips unanchored windows, and recovers marginal 57/58 by narrowing rail', () => {
 const trimUrl = pathToFileURL(resolve('tools/hybrid/fresh/synth/trim21.mjs')).href;
 const shuttersUrl = pathToFileURL(resolve('tools/hybrid/gf824/shutters.mjs')).href;
 const shadeUrl = pathToFileURL(resolve('tools/hybrid/gf826/shade.mjs')).href;

 const script = `
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {registerHooks} from 'node:module';
import {patchShutters} from ${JSON.stringify(shuttersUrl)};
import {patchShade} from ${JSON.stringify(shadeUrl)};

const trimUrl = ${JSON.stringify(trimUrl)};
const gf821a = 'const width=o.width/2,a=.058*s,z=.035*s;';
const gf821b = 'const fold=id===45&&id===k.h.c.gf821?2:1;\\n const width=o.width/(2*fold),a=.058*s,z=.035*s*fold;';
const gf821c = 'const p=bounds(k.parts);';
const gf821d = 'if(id===h.c.gf821&&[39,40,54].includes(id)){const dy=id===54?-.12:.16;for(const p of k.parts)p.points=p.points.map(([x,y])=>[x,y+dy]);}\\n  ' + gf821c;

registerHooks({
 load(url, ctx, next) {
  if (url === trimUrl) {
   const raw = readFileSync(new URL(url), 'utf8');
   const gf824 = patchShutters(raw.replace(gf821a, gf821b).replace(gf821c, gf821d));
   return {format: 'module', source: patchShade(gf824), shortCircuit: true};
  }
  return next(url, ctx);
 },
});

const {build} = await import(trimUrl);

// Wall length 4.0, window 0 centered at u=0.53 with width=1.0 -> left=0.03 < standard rail g=0.042, fits with narrower rail g=0.024!
// Window 1 at u=2.5 is NOT in anchors -> must NOT receive shade 57 when link.shade=true.
const wall = {
 index: 0,
 length: 4.0,
 start: [0, 0],
 end: [4, 0],
 top: [[0, 3], [4, 3]],
 openings: [
  {kind: 'window', u: 0.53, b: 0.9, t: 2.1, width: 1.0},
  {kind: 'window', u: 2.5, b: 0.9, t: 2.1, width: 1.0},
 ],
};
const makeH = (extra = {}) => ({
 c: {level: 3, floors: 1, ...extra},
 r: {},
 colors: {metal: '#64727b', trim: '#ede3cd'},
 walls: [wall],
 screens: [],
 decks: [],
 metrics: {
  details: [{
   items: wall.openings.map(o => ({
    outer: {u: o.u, width: o.width, b: o.b, t: o.t},
    parts: [{layer: 'frame', depth: 0.05}],
   })),
  }],
 },
});

// Without gf826 link: window 0 fails (left=0.03 < 0.042), window 1 gets shade 57
const base57 = build(makeH(), wall, 57, {scale: 1});
assert.deepEqual([...new Set(base57.map(p => p.opening))], [1]);

// With gf826 link anchored only to [0, 0, 57]: window 0 recovers via narrowed rail, window 1 is skipped!
const linked57 = build(
 makeH({gf824: {link: {shade: true, walls: [0], anchors: [[0, 0, 57]]}}}),
 wall,
 57,
 {scale: 1},
);
assert.deepEqual([...new Set(linked57.map(p => p.opening))], [0]);
const minX = Math.min(...linked57.flatMap(p => p.points.map(q => q[0])));
assert.ok(minX >= 0, 'fits() boundary must remain strictly satisfied');

// Same check for wall NOT in link.walls: behaves identically to base57
const otherWall = build(
 makeH({gf824: {link: {shade: true, walls: [1], anchors: [[0, 0, 57]]}}}),
 wall,
 57,
 {scale: 1},
);
assert.deepEqual(otherWall, base57);

// With decor item 183 present and link.shade=true on wall 0, code 57 narrows rail to <= 0.024*s
// while keeping full glass width and outer casing; outside link.walls it stays at 0.042*s.
const railWidth = parts => {
 const xs = parts.filter(p => p.opening === 1).flatMap(p => p.points.map(q => q[0]));
 return Math.min(...xs);
};
const with183OnWall = build(
 makeH({decor: {items: [57, 183]}, gf824: {link: {shade: true, walls: [0], anchors: [[0, 1, 57]]}}}),
 wall,
 57,
 {scale: 1},
);
const with183OffWall = build(
 makeH({decor: {items: [57, 183]}, gf824: {link: {shade: true, walls: [1], anchors: [[0, 1, 57]]}}}),
 wall,
 57,
 {scale: 1},
);
assert.ok(Math.abs((2.0 - railWidth(with183OnWall)) - 0.024) < 1e-6);
assert.ok(Math.abs((2.0 - railWidth(with183OffWall)) - 0.042) < 1e-6);
`;

 execFileSync(process.execPath, ['--input-type=module', '-e', script], {encoding: 'utf8'});
});
