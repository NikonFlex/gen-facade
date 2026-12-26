import assert from 'node:assert/strict';
import test from 'node:test';
import {
  applyHeightDelta,
  buildSyntheticToyIndex,
  classifyIntervals,
  createIncrementalState,
  criticalTopForBox,
  evaluateAtHeights,
  rankQueryNeighbours,
} from '../tools/hybrid/gf862/physics/index.mjs';
import { INTERVAL_STATUS } from '../tools/hybrid/gf862/physics/judge.mjs';
import { generate } from '../tools/hybrid/fresh/synth/core.mjs';
import { lib } from '../tools/hybrid/gf88/scan.mjs';
import { lightGeometry } from '../tools/hybrid/fresh/arch34/light.mjs';
import { daylightStudy } from '../tools/hybrid/fresh/synth/daylight.mjs';
import { sightPlan, sightlines } from '../tools/hybrid/fresh/synth/sightlines.mjs';
import { buildLightIndex } from '../tools/hybrid/gf862/physics/index.mjs';
import { measureBedroomStreetRays, streetSamples } from '../tools/hybrid/gf862/physics/rays.mjs';

test('criticalTopForBox matches exact box slab intersection for rising rays', () => {
  // Box centered at [0, 3, -10] size [4, 6, 4] -> y in [0, 6], z in [-12, -8]
  const box = { center: [0, 3, -10], size: [4, 6, 4] };
  // Ray starts at [0, 1, 0], dir [0, 0.5, -1]: enters z=-8 at t=8 (y=5), exits z=-12 at t=12 (y=7)
  const crit = criticalTopForBox(box, [0, 1, 0], [0, 0.5, -1]);
  assert.ok(crit !== null);
  assert.ok(Math.abs(crit - 5.0) < 1e-9, `Expected critical top 5.0, got ${crit}`);

  // Ray passing completely beside box in X -> null
  assert.equal(criticalTopForBox(box, [10, 1, 0], [0, 0.5, -1]), null);

  // Ray whose exit height is strictly below box bottom -> null
  const raisedBox = { center: [0, 15, -10], size: [4, 4, 4] }; // y in [13, 17]
  assert.equal(criticalTopForBox(raisedBox, [0, 1, 0], [0, 0.5, -1]), null);
});

test('overlapping blockers increment/decrement counter without double-shadowing', () => {
  // Two neighbours n1 and n2 BOTH block ray r0 (weight 40), only n1 blocks ray r1 (weight 60).
  const idx = buildSyntheticToyIndex({
    roomIds: ['living-1'],
    roomUses: { 'living-1': 'living' },
    baseLux: { 'living-1': 200 },
    neighbours: [
      { id: 'n1', bottom: 0, baseTop: 5 },
      { id: 'n2', bottom: 0, baseTop: 5 },
    ],
    rays: [
      { rayId: 0, roomId: 'living-1', weight: 40, hits: [{ neighbourId: 'n1', hCrit: 4 }, { neighbourId: 'n2', hCrit: 4.5 }] },
      { rayId: 1, roomId: 'living-1', weight: 60, hits: [{ neighbourId: 'n1', hCrit: 6 }] },
      { rayId: 2, roomId: 'living-1', weight: 100, hits: [] },
    ],
  });

  // At base (n1=5, n2=5): r0 blocked by 2 (n1 & n2) -> lux = 200 - 40 = 160 (NOT 120!)
  const baseEval = evaluateAtHeights(idx, { n1: 5, n2: 5 });
  assert.equal(baseEval.lux['living-1'], 160);

  const state = createIncrementalState(idx, { n1: 5, n2: 5 });
  assert.equal(state.blockerCount[0], 2);
  assert.equal(state.blockerCount[1], 0); // n1=5 < hCrit=6 -> still unblocked
});

test('incremental update handles 0->1->2->1->0 blocker transitions accurately', () => {
  const idx = buildSyntheticToyIndex({
    roomIds: ['living-1'],
    roomUses: { 'living-1': 'living' },
    baseLux: { 'living-1': 300 },
    neighbours: [
      { id: 'n1', bottom: 0, baseTop: 2 },
      { id: 'n2', bottom: 0, baseTop: 2 },
    ],
    rays: [
      { rayId: 0, roomId: 'living-1', weight: 100, hits: [{ neighbourId: 'n1', hCrit: 4 }, { neighbourId: 'n2', hCrit: 5 }] },
      { rayId: 1, roomId: 'living-1', weight: 80, hits: [{ neighbourId: 'n1', hCrit: 7 }] },
    ],
  });

  const state = createIncrementalState(idx, { n1: 2, n2: 2 });
  assert.equal(state.lux['living-1'], 300);
  assert.equal(state.blockerCount[0], 0);

  // 0 -> 1 (n1 rises to 4.5, blocks r0)
  applyHeightDelta(idx, state, { n1: 4.5 });
  assert.equal(state.blockerCount[0], 1);
  assert.equal(state.lux['living-1'], 200);

  // 1 -> 2 (n2 rises to 6, ALSO blocks r0; lux MUST stay 200!)
  applyHeightDelta(idx, state, { n2: 6 });
  assert.equal(state.blockerCount[0], 2);
  assert.equal(state.lux['living-1'], 200);

  // 2 -> 1 (n1 drops to 2; r0 STILL blocked by n2; lux MUST stay 200!)
  applyHeightDelta(idx, state, { n1: 2 });
  assert.equal(state.blockerCount[0], 1);
  assert.equal(state.lux['living-1'], 200);

  // 1 -> 0 (n2 drops to 2; r0 becomes free again; lux returns to 300!)
  applyHeightDelta(idx, state, { n2: 2 });
  assert.equal(state.blockerCount[0], 0);
  assert.equal(state.lux['living-1'], 300);

  // Verify exact parity with full evaluateAtHeights
  applyHeightDelta(idx, state, { n1: 8, n2: 6 });
  const full = evaluateAtHeights(idx, { n1: 8, n2: 6 });
  assert.equal(state.lux['living-1'], full.lux['living-1']);
});

test('classifyIntervals and rankQueryNeighbours prioritize highest uncertain weight', () => {
  const idx = buildSyntheticToyIndex({
    roomIds: ['living-1'],
    roomUses: { 'living-1': 'living' },
    baseLux: { 'living-1': 300 },
    neighbours: [
      { id: 'n1', bottom: 0, baseTop: 4 },
      { id: 'n2', bottom: 0, baseTop: 4 },
    ],
    rays: [
      { rayId: 0, roomId: 'living-1', weight: 70, hits: [{ neighbourId: 'n1', hCrit: 5 }] },
      { rayId: 1, roomId: 'living-1', weight: 20, hits: [{ neighbourId: 'n2', hCrit: 5 }] },
    ],
  });

  const classified = classifyIntervals(idx, { n1: 4, n2: 4 }, { n1: 6, n2: 6 });
  assert.equal(classified.rooms['living-1'].luxLow, 210);
  assert.equal(classified.rooms['living-1'].luxHigh, 300);
  assert.equal(classified.thresholds.livingMin.status, INTERVAL_STATUS.PASS); // 210 >= 150
  assert.equal(classified.thresholds.livingBrief.status, INTERVAL_STATUS.QUERY); // 210 < 250 <= 300

  const ranked = rankQueryNeighbours(idx, { n1: 4, n2: 4 }, { n1: 6, n2: 6 }, 250);
  assert.equal(ranked[0].neighbourId, 'n1');
  assert.equal(ranked[0].uncertainWeight, 70);
  assert.equal(ranked[1].neighbourId, 'n2');
});

test('buildLightIndex matches Studio daylightStudy exactly (<= 1e-8) across bare/base/+1.5m/+3m on toy house', () => {
  // Build a minimal real house using Studio 3.7 generator with neighbours
  const input = {
    plan: 'bar',
    floors: 1,
    width: 10,
    depth: 7,
    deck: 'terrace',
    entryAt: 0.5,
    span: 4,
    grade: 0,
    projection: 1.5,
    canopy: false,
    level: 3.1,
    profile: 'wide',
    composition: 'balanced',
    pitch: 2.0,
    rhythm: 'regular',
    seed: 12345,
    roof: 'flat',
    rise: 0.4,
    theme: 1,
    material: 'plaster',
    casing: 'plain',
    grid: 'clear',
    secondary: 'plaster',
    finish: 'plain',
    decor: { items: [], forbid: [] },
    plot: { front: 0, bounds: [-8, -8, 18, 15], streets: { front: [0] } },
    neighbours: [
      { id: 'N1', bounds: [0, 17, 10, 23], top: 5.5 },
      { id: 'N2', bounds: [19, 0, 24, 9], top: 6.0 },
    ],
    rooms: [{ id: '1-1', use: 'living', wall: 0, floor: 1, from: 0, to: 10, floorArea: 70 }],
    roles: ['street', 'side', 'garden', 'side'],
    order: 'observe',
    fixed: null,
  };
  const plan = {
    pts: [[0, 0], [10, 0], [10, 7], [0, 7]],
    floors: [{ floor: 1, rooms: [{ id: '1-1', use: 'living', center: [5, 3.5] }], partitions: [] }],
  };
  const h = lightGeometry(generate(lib, structuredClone(input)));
  const sBase = { ...h, c: { ...h.c, sightlines: { floor: 1, partitions: [], tolerance: 0.1, goal: 'observe' } }, metrics: { ...h.metrics } };
  sBase.metrics.sightlines = sightlines(sBase, sightPlan(sBase));
  const points = [{ id: '1-1', x: 5, y: 3.5, height: 0.85 }];
  sBase.c.daylight = { floor: 1, points, transmission: 0.7, outdoor: 10000, sky: 'overcast', step: 0.1 };

  const bareRef = daylightStudy(sBase, false).points[0].lux;
  const baseRef = daylightStudy(sBase, true).points[0].lux;

  const midNeigh = structuredClone(sBase.metrics.neighbours);
  for (const { box } of midNeigh.volumes) { box.size[1] += 1.5; box.center[1] += 0.75; }
  const midRef = daylightStudy({ ...sBase, metrics: { ...sBase.metrics, neighbours: midNeigh } }, true).points[0].lux;

  const highNeigh = structuredClone(sBase.metrics.neighbours);
  for (const { box } of highNeigh.volumes) { box.size[1] += 3.0; box.center[1] += 1.5; }
  const highRef = daylightStudy({ ...sBase, metrics: { ...sBase.metrics, neighbours: highNeigh } }, true).points[0].lux;

  const idx = buildLightIndex(h, plan);
  const topsBare = Object.fromEntries(idx.neighbours.map((n) => [n.id, n.bottom - 1]));
  const topsBase = Object.fromEntries(idx.neighbours.map((n) => [n.id, n.baseTop]));
  const topsMid = Object.fromEntries(idx.neighbours.map((n) => [n.id, n.baseTop + 1.5]));
  const topsHigh = Object.fromEntries(idx.neighbours.map((n) => [n.id, n.baseTop + 3.0]));

  const gotBare = evaluateAtHeights(idx, topsBare).lux['1-1'];
  const gotBase = evaluateAtHeights(idx, topsBase).lux['1-1'];
  const gotMid = evaluateAtHeights(idx, topsMid).lux['1-1'];
  const gotHigh = evaluateAtHeights(idx, topsHigh).lux['1-1'];

  assert.ok(idx.rays.length > 0, 'Expected non-zero indexed rays on toy house');
  assert.ok(gotBare > gotBase + 1 && gotBase > gotMid + 1, 'Expected actual neighbour shading drop');
  assert.ok(Math.abs(gotBare - bareRef) <= 1e-8, `bare diff ${gotBare} vs ${bareRef}`);
  assert.ok(Math.abs(gotBase - baseRef) <= 1e-8, `base diff ${gotBase} vs ${baseRef}`);
  assert.ok(Math.abs(gotMid - midRef) <= 1e-8, `mid diff ${gotMid} vs ${midRef}`);
  assert.ok(Math.abs(gotHigh - highRef) <= 1e-8, `high diff ${gotHigh} vs ${highRef}`);
  assert.ok(gotBare + 1e-8 >= gotBase && gotBase + 1e-8 >= gotMid && gotMid + 1e-8 >= gotHigh);

  // Street samples check
  const s201 = streetSamples(h.c, 201);
  const s801 = streetSamples(h.c, 801);
  assert.equal(s201.length, 201);
  assert.equal(s801.length, 801);
  assert.deepEqual(s201[0], s801[0]);
  assert.deepEqual(s201[200], s801[800]);

  // Batched 801-ray measurement (Studio caps observers per call at 256)
  const bedroomLevel = {
    floor: 1,
    partitions: [],
    rooms: [{ id: '1-1', use: 'bedroom', center: [5, 3.5] }],
  };
  const r201 = measureBedroomStreetRays(h, bedroomLevel, 201, 201);
  const r801 = measureBedroomStreetRays(h, bedroomLevel, 801, 201);
  assert.equal(r201['1-1'].total, 201);
  assert.equal(r801['1-1'].total, 801);
  assert.ok(r801['1-1'].scaled201 >= 0 && r801['1-1'].scaled201 <= 201);
});

test('buildLightIndex rejects duplicate neighbour volume ids', () => {
  const fakeScene = {
    metrics: {
      neighbours: {
        volumes: [
          { id: 'dup', box: { center: [0, 2, -10], size: [4, 4, 4] } },
          { id: 'dup', box: { center: [5, 2, -10], size: [4, 4, 4] } },
        ],
      },
    },
  };
  assert.throws(() => buildLightIndex(fakeScene, { floors: [] }), /Duplicate neighbour volume id/);
});
