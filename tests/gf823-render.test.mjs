import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {roundMeters} from '../tools/hybrid/gf5/geometry.mjs';
import {render} from '../tools/hybrid/gf823/render.mjs';

const PNG_SIG = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);

function pngDims(b64) {
  const buf = Buffer.from(b64, 'base64');
  assert.deepEqual(buf.subarray(0, 8), PNG_SIG);
  return [buf.readUInt32BE(16), buf.readUInt32BE(20)];
}

function makeProject(wallsOpenings) {
  return {
    input: {
      level: 3,
      rooms: [
        {wall: 0, floor: 1, from: 0, to: 5, use: 'living'},
        {wall: 0, floor: 1, from: 5, to: 10, use: 'bedroom'},
        {wall: 1, floor: 1, from: 0, to: 8, use: 'living'},
      ],
      fixed: wallsOpenings,
    },
  };
}

function fakeBuild(project) {
  return {
    c: {level: project.input.level, floors: 1, rise: 2},
    walls: project.input.fixed.map((openings, index) => {
      const length = index === 0 ? 10 : 8;
      return {index, length, top: [[0, 5], [length, 5]], openings: structuredClone(openings)};
    }),
  };
}

function makeFakeDraw() {
  const calls = [];
  const draw = (h, wall, box) => {
    const widths = h.walls[wall].openings.map(o => o.width);
    calls.push({wall, box: [...box], widths});
    return JSON.stringify({wall, box, widths});
  };
  return {draw, calls};
}

test('equal projects reuse PNGs per wall without duplicate raster calls', () => {
  const p = makeProject([
    [{kind: 'window', u: 2.5, b: 0.9, t: 2.1, width: 1.2}],
    [{kind: 'window', u: 4.0, b: 0.9, t: 2.1, width: 1.0}],
  ]);
  const {draw, calls} = makeFakeDraw();

  const out = render('601-h01', p, structuredClone(p), {build: fakeBuild, draw});
  assert.equal(out.length, 2);
  assert.equal(calls.length, 2);
  assert.deepEqual(out.map(x => x.wall), [1, 2]);
  for (const row of out) {
    assert.equal(row.old, row.best);
    assert.deepEqual(row.changes, []);
  }
  assert.deepEqual(calls[0].box, [440, 240]);
  assert.deepEqual(calls[1].box, [360, 240]);
});

test('reports 1-based wall/opening changes with living flag and shared box', () => {
  const oldP = makeProject([
    [
      {kind: 'door', u: 1.0, b: 0, t: 2.1, width: 1.0},
      {kind: 'window', u: 3.0, b: 0.9, t: 2.1, width: 1.2},
      {kind: 'window', u: 7.5, b: 0.9, t: 2.1, width: 1.0},
    ],
    [{kind: 'window', u: 4.0, b: 0.9, t: 2.1, width: 1.0}],
  ]);
  const bestP = structuredClone(oldP);
  bestP.input.fixed[0][1].width = 1.3;
  bestP.input.fixed[0][2].width = 1.1;
  const snapOld = structuredClone(oldP);
  const snapBest = structuredClone(bestP);
  const {draw} = makeFakeDraw();

  const out = render('601-h02', oldP, bestP, {build: fakeBuild, draw});
  assert.deepEqual(oldP, snapOld);
  assert.deepEqual(bestP, snapBest);
  assert.equal(out.length, 2);
  assert.equal(out[0].wall, 1);
  assert.notEqual(out[0].old, out[0].best);
  assert.deepEqual(out[0].changes, [
    {opening: 2, living: true, from: 1.2, to: 1.3},
    {opening: 3, living: false, from: 1.0, to: 1.1},
  ]);
  assert.equal(out[1].wall, 2);
  assert.deepEqual(out[1].changes, []);
});

test('rejects unchanged PNG when width changed and invalid inputs', () => {
  const oldP = makeProject([[{kind: 'window', u: 2.5, b: 0.9, t: 2.1, width: 1.2}]]);
  const bestP = structuredClone(oldP);
  bestP.input.fixed[0][0].width = 1.3;

  const sameDraw = () => 'IDENTICAL_PNG';
  assert.throws(() => render('601-h03', oldP, bestP, {build: fakeBuild, draw: sameDraw}));
  assert.throws(() => render('', oldP, bestP, {build: fakeBuild, draw: makeFakeDraw().draw}));

  const badBest = makeProject([
    [{kind: 'window', u: 2.5, b: 0.9, t: 2.1, width: 1.3}],
    [{kind: 'window', u: 2.5, b: 0.9, t: 2.1, width: 1.0}],
  ]);
  assert.throws(() => render('601-h03', oldP, badBest, {build: fakeBuild, draw: makeFakeDraw().draw}));
});

test('read-only smoke on 601-h01 with real generate and raster', () => {
  const doc = JSON.parse(readFileSync('outputs/gf822/rows/601-h01.json', 'utf8'));
  const oldProject = doc.project;

  const sameOut = render('601-h01', oldProject, structuredClone(oldProject));
  assert.ok(sameOut.length >= 4);
  for (let i = 0; i < sameOut.length; i++) {
    assert.equal(sameOut[i].wall, i + 1);
    assert.equal(sameOut[i].old, sameOut[i].best);
    assert.deepEqual(sameOut[i].changes, []);
    pngDims(sameOut[i].old);
  }

  const bestProject = structuredClone(oldProject);
  const targetWall = bestProject.input.fixed.findIndex(ws => ws.some(o => o.kind === 'window'));
  assert.ok(targetWall >= 0);
  const targetOpening = bestProject.input.fixed[targetWall].findIndex(o => o.kind === 'window');
  const prevWidth = bestProject.input.fixed[targetWall][targetOpening].width;
  bestProject.input.fixed[targetWall][targetOpening].width = roundMeters(prevWidth + 0.1);

  const diffOut = render('601-h01', oldProject, bestProject);
  assert.equal(diffOut.length, sameOut.length);
  for (const row of diffOut) {
    assert.deepEqual(pngDims(row.old), pngDims(row.best));
  }
  const changed = diffOut[targetWall];
  assert.equal(changed.wall, targetWall + 1);
  assert.notEqual(changed.old, changed.best);
  assert.equal(changed.changes.length, 1);
  assert.equal(changed.changes[0].opening, targetOpening + 1);
  assert.equal(typeof changed.changes[0].living, 'boolean');
  assert.equal(changed.changes[0].from, prevWidth);
  assert.equal(changed.changes[0].to, roundMeters(prevWidth + 0.1));
});
