import test from 'node:test';
import assert from 'node:assert/strict';
import {copyFileSync, mkdtempSync, readFileSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {build as stockBuild} from '../tools/hybrid/fresh/synth/wall21.mjs';
import {patchWall} from '../tools/hybrid/gf824/wall.mjs';

const WALL21_PATH = 'tools/hybrid/fresh/synth/wall21.mjs';
const PRIM21_PATH = 'tools/hybrid/fresh/synth/primitives21.mjs';

async function loadPatched() {
  const dir = mkdtempSync(join(tmpdir(), 'gf824-wall-'));
  copyFileSync(PRIM21_PATH, join(dir, 'primitives21.mjs'));
  const patched = patchWall(readFileSync(WALL21_PATH, 'utf8'));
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

function assertNonOverlappingX(parts) {
  const xs = parts.map(p => [Math.min(...p.points.map(q => q[0])), Math.max(...p.points.map(q => q[0]))]).sort((a, b) => a[0] - b[0]);
  for (let i = 1; i < xs.length; i++) {
    assert.ok(xs[i][0] > xs[i - 1][1] + 1e-6, `Parts overlap at index ${i}`);
  }
}

test('patchWall throws on missing anchor', () => {
  assert.throws(() => patchWall('export const x = 1;'));
});

test('code 13 preserves slat count per span via reconstructed outer cuts and respects wall list', async () => {
  const {build, cleanup} = await loadPatched();
  try {
    // Window centered at u=1.42 with outerMargin=0.1, gap=0.02:
    // origWidth=1.40 -> outerWidth=1.60 -> left cut = 1.42 - 0.80 - 0.02 = 0.60 -> old span [0, 0.60] -> 5 slats.
    // expandedWidth=1.50 -> outerWidth=1.70 -> left cut = 1.42 - 0.85 - 0.02 = 0.55 -> stock span [0, 0.55] -> 4 slats.
    const opening = {kind: 'window', u: 1.42, width: 1.50, b: 0.9, t: 2.1};
    const origOpening = {...opening, width: 1.40};

    const before = makeHouse({length: 3.0, openings: [origOpening]});
    const stockBefore = stockBuild(before.h, before.w, 13);

    const afterPlain = makeHouse({length: 3.0, openings: [opening]});
    const stockAfter = stockBuild(afterPlain.h, afterPlain.w, 13);
    assert.deepEqual(build(afterPlain.h, afterPlain.w, 13), stockAfter);
    assert.ok(stockAfter.length < stockBefore.length);

    const afterOtherWall = makeHouse({
      length: 3.0,
      openings: [opening],
      gf824: {spacing: true, walls: [1], original: [[0, 0, 1.40]]},
    });
    assert.deepEqual(build(afterOtherWall.h, afterOtherWall.w, 13), stockAfter);

    const afterPatched = makeHouse({
      length: 3.0,
      openings: [opening],
      gf824: {spacing: true, walls: [0], original: [[0, 0, 1.40]]},
    });
    const adapted = build(afterPatched.h, afterPatched.w, 13);
    assert.equal(adapted.length, stockBefore.length);
    assertNonOverlappingX(adapted);
  } finally {
    cleanup();
  }
});

test('code 17 preserves bracket count on eaves span and leaves other codes untouched', async () => {
  const {build, cleanup} = await loadPatched();
  try {
    // High window overlapping eaves band [2.5, 3.0]:
    // origWidth=1.00, outerMargin=0.10, gap=0.02 -> outer=1.20 -> left cut at u - 0.62 = 1.72 -> u = 2.34.
    // expandedWidth=1.10 -> left cut = 1.67 -> stock floor(1.67/0.85)=1 vs old floor(1.72/0.85)=2.
    const opening = {kind: 'window', u: 2.34, width: 1.10, b: 1.6, t: 2.8};
    const origOpening = {...opening, width: 1.00};

    const before = makeHouse({length: 4.5, openings: [origOpening]});
    const stockBefore = stockBuild(before.h, before.w, 17);

    const afterPlain = makeHouse({length: 4.5, openings: [opening]});
    const stockAfter = stockBuild(afterPlain.h, afterPlain.w, 17);
    assert.equal(stockAfter.length, stockBefore.length - 1);

    const afterPatched = makeHouse({
      length: 4.5,
      openings: [opening],
      gf824: {spacing: true, walls: [0], original: [[0, 0, 1.00]]},
    });
    const adapted = build(afterPatched.h, afterPatched.w, 17);
    assert.equal(adapted.length, stockBefore.length);
    assertNonOverlappingX(adapted);

    // Other codes (e.g. 16, 18, 15, 5) remain identical to stock even when spacing=true
    for (const otherId of [5, 15, 16, 18]) {
      assert.deepEqual(build(afterPatched.h, afterPatched.w, otherId), stockBuild(afterPatched.h, afterPatched.w, otherId));
    }
  } finally {
    cleanup();
  }
});

test('falls back to stock when step change exceeds 20% or span drops below min pier size', async () => {
  const {build, cleanup} = await loadPatched();
  try {
    // Left span: old [0, 0.48] -> 4 slats (step 0.12). Shrink by 0.11m -> cur [0, 0.37].
    // 0.37 / 4 = 0.0925 (-22.9% > 20%) -> left span must fall back to stock (3 slats).
    // Right span: old [1.92, 2.50] (0.58m -> 4 slats) -> cur [2.03, 2.50] (0.47m -> 0.47/4=0.1175, within 20%) -> adapts to 4!
    const wide = {kind: 'window', u: 1.20, width: 1.42, b: 0.9, t: 2.1};
    const tooTight = makeHouse({
      length: 2.5,
      openings: [wide],
      gf824: {spacing: true, walls: [0], original: [[0, 0, 1.20]]},
    });
    const stockTight = stockBuild(tooTight.h, tooTight.w, 13);
    const patchedTight = build(tooTight.h, tooTight.w, 13);
    const leftOnly = parts => parts.filter(p => p.points[0][0] < 0.5);
    const rightOnly = parts => parts.filter(p => p.points[0][0] > 2.0);
    assert.deepEqual(leftOnly(patchedTight), leftOnly(stockTight));
    assert.equal(leftOnly(patchedTight).length, 3);
    assert.equal(rightOnly(patchedTight).length, 4);

    // Left span shrinks below minSpan 0.36m (cur [0, 0.33]): must stay skipped (0 slats on left span).
    const minWin = {kind: 'window', u: 1.15, width: 1.40, b: 0.9, t: 2.1};
    const belowMin = makeHouse({
      length: 2.0,
      openings: [minWin],
      gf824: {spacing: true, walls: [0], original: [[0, 0, 1.30]]},
    });
    const patchedMin = build(belowMin.h, belowMin.w, 13);
    assert.equal(leftOnly(patchedMin).length, 0);
  } finally {
    cleanup();
  }
});
