import test from 'node:test';
import assert from 'node:assert/strict';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {lib, read} from '../tools/hybrid/gf88/scan.mjs';
import {frames} from '../tools/hybrid/gf822/frames.mjs';

const PNG_SIG = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);

function makeHouse({length = 10, height = 5, level = 3, floors = 1, rise = 2, openings = [], parts = []}) {
  return {
    c: {level, floors, rise},
    walls: [{index: 0, length, top: [[0, height], [length, height]], openings}],
    decor: {parts},
  };
}

function makeFakeRender() {
  const calls = [];
  const fn = (h, wall, box) => {
    const keys = h.decor.parts.map(p => `${p.wall}:${p.opening}:${p.id}`).sort();
    calls.push({wall, box: [...box], keys});
    return JSON.stringify({wall, box, keys});
  };
  return {fn, calls};
}

function pngDims(b64) {
  const buf = Buffer.from(b64, 'base64');
  assert.deepEqual(buf.subarray(0, 8), PNG_SIG);
  return [buf.readUInt32BE(16), buf.readUInt32BE(20)];
}

test('code=0 returns source/first/actual/ref with empty samples and shared box', () => {
  const openings = [{kind: 'window', u: 2, b: 0.9, t: 2.1, width: 1.2}];
  const before = makeHouse({length: 10, height: 5, openings, parts: [{wall: 0, opening: 0, id: 54}]});
  const best = makeHouse({length: 10, height: 5, openings, parts: [{wall: 0, opening: 0, id: 54}]});
  const {fn, calls} = makeFakeRender();

  const out = frames('h01', 0, before, before, best, 0, false, fn);
  assert.equal(out.id, 'h01');
  assert.deepEqual(out.samples, []);
  assert.deepEqual(Object.keys(out.images).sort(), ['actual', 'first', 'ref', 'source']);
  assert.equal(out.images.first, out.images.source);
  assert.equal(out.images.ref, out.images.actual);
  for (const call of calls) assert.deepEqual(call.box, [440, 240]);
});

test('code=45 fold=false emits samples only for windows with new shutters and isolates ref/removed', () => {
  const openings = [
    {kind: 'door', u: 1.5, b: 0, t: 2.1, width: 1.0},
    {kind: 'window', u: 4.0, b: 0.9, t: 2.1, width: 1.2},
    {kind: 'window', u: 7.0, b: 0.9, t: 2.1, width: 1.4},
    {kind: 'window', u: 9.0, b: 0.9, t: 2.1, width: 0.8},
  ];
  const before = makeHouse({openings, parts: [{wall: 0, opening: 1, id: 54}, {wall: 1, opening: 0, id: 45}]});
  const first = makeHouse({openings, parts: [{wall: 0, opening: 1, id: 54}, {wall: 1, opening: 0, id: 45}]});
  const best = makeHouse({
    openings,
    parts: [
      {wall: 0, opening: 1, id: 54},
      {wall: 1, opening: 0, id: 45},
      {wall: 0, opening: 1, id: 45},
      {wall: 0, opening: 2, id: 45},
    ],
  });
  const snap = structuredClone(best);
  const {fn} = makeFakeRender();

  const out = frames('h02', 0, before, first, best, 45, false, fn);
  assert.deepEqual(best, snap);
  assert.equal(out.samples.length, 2);

  const pairs = new Set();
  const removedKeys = new Set();
  for (const [idx, s] of out.samples.entries()) {
    const expectedOpening = idx === 0 ? 1 : 2;
    assert.equal(s.image, 'actual');
    assert.equal(s.opening, expectedOpening);
    assert.equal(s.u, openings[expectedOpening].u);
    assert.equal(s.b, openings[expectedOpening].b);
    assert.equal(s.t, openings[expectedOpening].t);
    assert.equal(s.width, openings[expectedOpening].width);
    assert.equal(s.job, 'shutters');
    assert.equal(s.kind, 'standard');
    assert.equal(s.yes, true);
    assert.equal(s.reference, 'ref');
    assert.equal(s.source, 'source');
    assert.ok(typeof s.pair === 'string' && s.pair.length > 0);
    assert.ok(typeof s.removed === 'string' && s.removed.length > 0);
    assert.ok(s.removed in out.images);
    pairs.add(s.pair);
    removedKeys.add(s.removed);
    assert.notEqual(out.images.actual, out.images[s.removed]);
  }
  assert.equal(pairs.size, 2);
  assert.equal(removedKeys.size, 2);
  assert.notEqual(out.images.actual, out.images.ref);

  const refParsed = JSON.parse(out.images.ref);
  assert.deepEqual(refParsed.keys, ['0:1:54', '1:0:45']);

  const rem1Parsed = JSON.parse(out.images[out.samples[0].removed]);
  assert.deepEqual(rem1Parsed.keys, ['0:1:54', '0:2:45', '1:0:45']);

  const rem2Parsed = JSON.parse(out.images[out.samples[1].removed]);
  assert.deepEqual(rem2Parsed.keys, ['0:1:45', '0:1:54', '1:0:45']);
});

test('code=47 fold=true marks kind=repair and excludes pre-existing shutters on wall', () => {
  const openings = [
    {kind: 'window', u: 2.0, b: 0.9, t: 2.1, width: 1.2},
    {kind: 'window', u: 6.0, b: 0.9, t: 2.1, width: 1.2},
  ];
  const before = makeHouse({openings, parts: [{wall: 0, opening: 0, id: 47}]});
  const best = makeHouse({
    openings,
    rise: 2.5,
    parts: [{wall: 0, opening: 0, id: 47}, {wall: 0, opening: 1, id: 47}],
  });
  const {fn, calls} = makeFakeRender();

  const out = frames('h03', 0, before, before, best, 47, true, fn);
  assert.equal(out.samples.length, 1);
  assert.equal(out.samples[0].opening, 1);
  assert.equal(out.samples[0].kind, 'repair');

  const refParsed = JSON.parse(out.images.ref);
  assert.deepEqual(refParsed.keys, ['0:0:47']);
  for (const call of calls) assert.deepEqual(call.box, [440, 260]);
});

test('rejects invalid inputs and unchanged renders', () => {
  const openings = [{kind: 'window', u: 2, b: 0.9, t: 2.1, width: 1.2}];
  const before = makeHouse({openings, parts: []});
  const bestWithShutter = makeHouse({openings, parts: [{wall: 0, opening: 0, id: 45}]});
  const {fn} = makeFakeRender();

  assert.throws(() => frames('h01', 0, before, before, bestWithShutter, 54, false, fn));
  assert.throws(() => frames('h01', 3, before, before, bestWithShutter, 45, false, fn));
  assert.throws(() => frames('h01', 0, before, before, bestWithShutter, 45, 'yes', fn));
  assert.throws(() => frames('h01', 0, before, before, before, 45, false, fn));

  const constantRender = () => 'SAME_PNG';
  assert.throws(() => frames('h01', 0, before, before, bestWithShutter, 45, false, constantRender));

  const refDiffOnlyRender = (h) => {
    const count = h.decor.parts.filter(p => p.wall === 0 && p.id === 45).length;
    return count === 0 ? 'NO_SHUTTERS' : 'HAS_SHUTTERS';
  };
  const twoWin = [
    {kind: 'window', u: 2, b: 0.9, t: 2.1, width: 1.2},
    {kind: 'window', u: 6, b: 0.9, t: 2.1, width: 1.2},
  ];
  const b2 = makeHouse({openings: twoWin, parts: []});
  const n2 = makeHouse({
    openings: twoWin,
    parts: [{wall: 0, opening: 0, id: 45}, {wall: 0, opening: 1, id: 45}],
  });
  assert.throws(() => frames('h01', 0, b2, b2, n2, 45, false, refDiffOnlyRender));
});

test('read-only smoke with real raster produces identical-size PNGs and visible shutter diffs', () => {
  const project = read('outputs/gf7/series471/source/houses/h05/project.json');
  const before = generate(lib, structuredClone(project.input));
  const trial = structuredClone(project.input);
  trial.decor.items.push(45);
  const best = generate(lib, trial);
  const part = best.decor.parts.find(p => p.id === 45 && !before.decor.parts.some(b => b.wall === p.wall && b.opening === p.opening && b.id === 45));
  assert.ok(part, 'Expected shutter code 45 to materialize on series471 h05');

  const out = frames('471-h05', part.wall, before, before, best, 45, false);
  assert.ok(out.samples.length > 0);
  const baseDims = pngDims(out.images.source);
  for (const b64 of Object.values(out.images)) {
    assert.deepEqual(pngDims(b64), baseDims);
  }
  assert.notEqual(out.images.actual, out.images.ref);
  for (const s of out.samples) {
    assert.notEqual(out.images.actual, out.images[s.removed]);
  }
});
