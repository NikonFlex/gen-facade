import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, readFileSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join, resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {build as stockBuild} from '../tools/hybrid/fresh/synth/trim21.mjs';
import {lib, read} from '../tools/hybrid/gf88/scan.mjs';
import {catalogue, expand} from '../tools/hybrid/gf823/catalogue.mjs';
import {patchShutters} from '../tools/hybrid/gf824/shutters.mjs';
import {patchRail} from '../tools/hybrid/gf832/rail.mjs';

const SYNTH_DIR = resolve('tools/hybrid/fresh/synth');

async function loadPatchedTrim() {
  const dir = mkdtempSync(join(tmpdir(), 'gf832-rail-'));
  let src = readFileSync(join(SYNTH_DIR, 'trim21.mjs'), 'utf8');
  // Apply GF8.21 fold anchor so patchShutters applies cleanly, then patchRail
  src = src.replace(
    'const width=o.width/2,a=.058*s,z=.035*s;',
    'const fold=id===45&&id===k.h.c.gf821?2:1;\n const width=o.width/(2*fold),a=.058*s,z=.035*s*fold;',
  );
  src = patchRail(patchShutters(src));
  const baseUrl = pathToFileURL(SYNTH_DIR + '/').href;
  src = src.replaceAll("from './", `from '${baseUrl}`);
  const file = join(dir, 'trim21.mjs');
  writeFileSync(file, src);
  const mod = await import(pathToFileURL(file).href);
  return {build: mod.build, cleanup: () => rmSync(dir, {recursive: true, force: true})};
}

function makeHouse({width, origWidth, railFlag}) {
  const o = {kind: 'window', u: 3.0, b: 3.1, t: 5.1, width};
  const w = {
    index: 0,
    start: [0, 0],
    end: [6, 0],
    length: 6,
    top: [[0, 6], [6, 6]],
    openings: [o],
  };
  const items = [{outer: {u: o.u, width: o.width + 0.15, b: o.b, t: o.t}, parts: []}];
  const gf824 = railFlag
    ? {local32: {rail: true}, original: [[0, 0, origWidth, o.u]]}
    : undefined;
  return {
    h: {
      c: {floors: 2, level: 3, ...(gf824 ? {gf824} : {})},
      r: {rail: 1.04},
      walls: [w],
      metrics: {details: [{items}]},
    },
    w,
  };
}

test('patchRail rejects invalid source or missing guard anchor', () => {
  assert.throws(() => patchRail(null));
  assert.throws(() => patchRail('export const x = 1;'));
});

test('preserves baluster count within <=10% step and <=1cm gap growth, falls back beyond limits', async () => {
  const {build, cleanup} = await loadPatchedTrim();
  try {
    // origWidth=1.10 -> oldOuter=1.25 -> oldSpan=1.40 -> nOld=ceil(1.40/0.118)=12 -> 4+13=17 parts.
    // expanded width=1.20 -> span=1.50 -> nStock=13 (18 parts).
    // Keeping n=12: gapGrow=0.10/12=0.00833m (<=1cm), stepGrow=7.37% (<=10%) -> preserves 17 parts!
    const before = makeHouse({width: 1.10, origWidth: 1.10, railFlag: false});
    const plain = makeHouse({width: 1.20, origWidth: 1.10, railFlag: false});
    const active = makeHouse({width: 1.20, origWidth: 1.10, railFlag: true});

    const pBefore = stockBuild(before.h, before.w, 55);
    const pPlainStock = stockBuild(plain.h, plain.w, 55);
    assert.equal(pBefore.length, 17);
    assert.equal(pPlainStock.length, 18);
    assert.deepEqual(build(plain.h, plain.w, 55), pPlainStock);

    const pActive = build(active.h, active.w, 55);
    assert.equal(pActive.length, 17);
    // Check exact outer coverage matches stock expanded railing
    const xRange = parts => [
      Math.min(...parts.flatMap(p => p.points.map(q => q[0]))),
      Math.max(...parts.flatMap(p => p.points.map(q => q[0]))),
    ];
    const [lA, rA] = xRange(pActive);
    const [lS, rS] = xRange(pPlainStock);
    assert.ok(Math.abs(lA - lS) < 1e-9 && Math.abs(rA - rS) < 1e-9);

    // Narrow window: origWidth=0.60 -> oldOuter=0.75 -> oldSpan=0.90 -> nOld=8.
    // +10cm -> gapGrow=0.10/8=0.0125m (>1cm) & stepGrow=11.6% (>10%) -> falls back to stock!
    const narrow = makeHouse({width: 0.70, origWidth: 0.60, railFlag: true});
    assert.deepEqual(build(narrow.h, narrow.w, 55), stockBuild(narrow.h, narrow.w, 55));
  } finally {
    cleanup();
  }
});

test('read-only verification on 671-h42 preserves code 55 baluster count (23 parts)', async () => {
  const {build, cleanup} = await loadPatchedTrim();
  try {
    const p = read('outputs/gf831/671/source/houses/h42/project.json');
    const h0 = generate(lib, structuredClone(p.input));
    const v0 = catalogue(p, h0).variants[0];
    const p1 = expand(p, v0.changes);
    const h1 = generate(lib, structuredClone(p1.input));
    const original = v0.changes.map(([w, i]) => [w, i, p.input.fixed[w][i].width, p.input.fixed[w][i].u]);
    const hRail = {...h1, c: {...h1.c, gf824: {local32: {rail: true}, original}}};

    const beforeParts = stockBuild(h0, h0.walls[7], 55);
    const afterStock = stockBuild(h1, h1.walls[7], 55);
    const afterPatched = build(hRail, hRail.walls[7], 55);

    assert.equal(beforeParts.length, 23);
    assert.equal(afterStock.length, 24);
    assert.equal(afterPatched.length, 23);
  } finally {
    cleanup();
  }
});
