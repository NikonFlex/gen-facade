import test from 'node:test';
import assert from 'node:assert/strict';
import {copyFileSync, mkdtempSync, readFileSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {build as stockBuild} from '../tools/hybrid/fresh/synth/wall21.mjs';
import {lib, read} from '../tools/hybrid/gf88/scan.mjs';
import {catalogue, expand} from '../tools/hybrid/gf823/catalogue.mjs';
import {patchWall} from '../tools/hybrid/gf824/wall.mjs';
import {patchPilaster} from '../tools/hybrid/gf826/pilaster.mjs';

const WALL21_PATH = 'tools/hybrid/fresh/synth/wall21.mjs';
const PRIM21_PATH = 'tools/hybrid/fresh/synth/primitives21.mjs';

async function loadPatched() {
  const dir = mkdtempSync(join(tmpdir(), 'gf826-pilaster-'));
  copyFileSync(PRIM21_PATH, join(dir, 'primitives21.mjs'));
  const patched = patchPilaster(patchWall(readFileSync(WALL21_PATH, 'utf8')));
  const file = join(dir, 'wall21.mjs');
  writeFileSync(file, patched);
  const mod = await import(pathToFileURL(file).href);
  return {build: mod.build, cleanup: () => rmSync(dir, {recursive: true, force: true})};
}

function makeHouse({length, level = 3, openings, outerMargin = 0.1, gf824}) {
  const w = {
    index: 0,
    start: [0, 0],
    end: [length, 0],
    length,
    top: [[0, level], [length, level]],
    openings,
  };
  const items = openings.map(o => ({
    outer: {u: o.u, width: o.width + 2 * outerMargin, b: o.b, t: o.t},
  }));
  return {
    h: {
      c: {floors: 1, level, colors: {trim: '#4a3524', accent: '#994c33', plinth: '#877967'}, ...(gf824 ? {gf824} : {})},
      walls: [w],
      metrics: {details: [{items}]},
    },
    w,
  };
}

function xSpan(part) {
  const xs = part.points.map(p => p[0]);
  return [Math.min(...xs), Math.max(...xs)];
}

test('patchPilaster rejects missing anchor', () => {
  assert.throws(() => patchPilaster('export const x = 1;'));
});

test('restores 5,6,7 with consistent narrowing down to 80% and falls back below 0.46*s', async () => {
  const {build, cleanup} = await loadPatched();
  try {
    // Window centered at u=1.40, outerMargin=0.1, gap=0.02:
    // origWidth=1.40 -> outer=1.60 -> left pier [0, 0.58] (>=0.55, 1 pilaster)
    // expandedWidth=1.50 -> outer=1.70 -> left pier [0, 0.53] (<0.55, stock drops it!)
    const oAfter = {kind: 'window', u: 1.40, width: 1.50, b: 0.9, t: 2.1};
    const oBefore = {...oAfter, width: 1.40};
    const before = makeHouse({length: 2.8, openings: [oBefore]});
    const plain = makeHouse({length: 2.8, openings: [oAfter]});
    const wrongWall = makeHouse({
      length: 2.8, openings: [oAfter],
      gf824: {link: {pilaster: true, walls: [1]}, original: [[0, 0, 1.40]]},
    });
    const linked = makeHouse({
      length: 2.8, openings: [oAfter],
      gf824: {link: {pilaster: true, walls: [0]}, original: [[0, 0, 1.40]]},
    });

    for (const id of [5, 6, 7]) {
      const b0 = stockBuild(before.h, before.w, id);
      const b1 = stockBuild(plain.h, plain.w, id);
      assert.ok(b1.length < b0.length, `Expected stock drop for id=${id}`);
      assert.deepEqual(build(plain.h, plain.w, id), b1);
      assert.deepEqual(build(wrongWall.h, wrongWall.w, id), b1);
      const adapted = build(linked.h, linked.w, id);
      assert.equal(adapted.length, b0.length, `Expected restored count for id=${id}`);
    }

    // Check consistent narrowing and >=0.05 clearance on left pier [0, 0.53]
    const left5 = build(linked.h, linked.w, 5).filter(p => xSpan(p)[1] < 0.6);
    const left6 = build(linked.h, linked.w, 6).filter(p => xSpan(p)[1] < 0.6);
    const left7 = build(linked.h, linked.w, 7).filter(p => xSpan(p)[1] < 0.6);
    const [a5, b5] = xSpan(left5[0]);
    const [a6, b6] = xSpan(left6[0]);
    const [a7, b7] = xSpan(left7[2]);
    assert.ok(Math.abs((a5 + b5) / 2 - (a6 + b6) / 2) < 1e-6);
    assert.ok(Math.abs((a5 + b5) / 2 - (a7 + b7) / 2) < 1e-6);
    assert.ok(a6 >= 0.05 - 1e-6 && b6 <= 0.53 - 0.05 + 1e-6);
    const k = (b6 - a6) / 0.45;
    assert.ok(k >= 0.8 - 1e-6 && k < 1);
    assert.ok(Math.abs((b5 - a5) / 0.35 - k) < 1e-6);
    assert.ok(Math.abs((b7 - a7) / 0.45 - k) < 1e-6);

    // Below 0.46*s (left pier [0, 0.44] < 0.46) -> must fall back to stock (0 pilasters on left pier)
    const tooSmall = makeHouse({
      length: 2.8,
      openings: [{kind: 'window', u: 1.40, width: 1.68, b: 0.9, t: 2.1}],
      gf824: {link: {pilaster: true, walls: [0]}, original: [[0, 0, 1.40]]},
    });
    const leftTooSmall = build(tooSmall.h, tooSmall.w, 5).filter(p => xSpan(p)[1] < 0.6);
    assert.equal(leftTooSmall.length, 0);
  } finally {
    cleanup();
  }
});

test('read-only verification on 611-h26 and 611-h31 restores 5,6,7 counts on wall 0', async () => {
  const {build, cleanup} = await loadPatched();
  try {
    for (const hid of ['h26', 'h31']) {
      const p = read(`outputs/gf825/series/source/houses/${hid}/project.json`);
      const h0 = generate(lib, structuredClone(p.input));
      const v0 = catalogue(p, h0).variants[0];
      const p1 = expand(p, v0.changes);
      const h1 = generate(lib, structuredClone(p1.input));

      const original = v0.changes.map(([w, i]) => [w, i, p.input.fixed[w][i].width]);
      const hLinked = {
        ...h1,
        c: {...h1.c, gf824: {link: {pilaster: true, walls: [0]}, original}},
      };

      for (const id of [5, 6, 7]) {
        const beforeParts = stockBuild(h0, h0.walls[0], id);
        const stockAfterParts = stockBuild(h1, h1.walls[0], id);
        const linkedParts = build(hLinked, hLinked.walls[0], id);
        assert.ok(stockAfterParts.length < beforeParts.length, `${hid} id=${id}: expected stock drop`);
        assert.equal(linkedParts.length, beforeParts.length, `${hid} id=${id}: expected restored count`);
      }
    }
  } finally {
    cleanup();
  }
});
