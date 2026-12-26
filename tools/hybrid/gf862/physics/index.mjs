import { basis } from '../../fresh/synth/decks.mjs';
import { radiance } from '../../fresh/synth/daylight.mjs';
import { frame } from '../../fresh/synth/details.mjs';
import { blockHit, finishBoxes, phase, screen, siteBoxes, terrainHit } from '../../fresh/synth/shade.mjs';
import { interior, partitionClear, sightPlan, sightlines } from '../../fresh/synth/sightlines.mjs';
import { INTERVAL_STATUS, THRESHOLDS, classifyIntervalThreshold } from './judge.mjs';

const EPS = 1e-8;
const LIGHT_USES = new Set(['living', 'kitchen', 'bedroom']);

// Exact horizontal slab intersection for an axis-aligned vertical extrusion (angle=0, tilt=0)
// matching shade.mjs screen(box). Returns minimum roof height hCrit that blocks the ray,
// or null when the ray misses the footprint or stays strictly below the fixed bottom.
export function criticalTopForBox(box, origin, dir) {
  const { center, size } = box;
  const yBottom = center[1] - size[1] / 2;
  let lo = EPS;
  let hi = Infinity;
  for (const axisIdx of [0, 2]) {
    const low = center[axisIdx] - size[axisIdx] / 2;
    const high = center[axisIdx] + size[axisIdx] / 2;
    const speed = dir[axisIdx];
    const q = origin[axisIdx];
    if (Math.abs(speed) < 1e-12) {
      if (q < low || q > high) return null;
      continue;
    }
    const a = (low - q) / speed;
    const b = (high - q) / speed;
    lo = Math.max(lo, Math.min(a, b));
    hi = Math.min(hi, Math.max(a, b));
    if (hi <= lo) return null;
  }
  const dy = dir[1];
  const yLo = origin[1] + lo * dy;
  const yHi = origin[1] + hi * dy;
  if (Math.max(yLo, yHi) < yBottom - EPS) return null;
  return Math.max(yBottom, Math.min(yLo, yHi));
}

function hitBlocksAtTop(hit, yTop) {
  if (hit.dy >= 0 && hit.py >= yTop - EPS) return false;
  if (hit.dy === 0) return hit.py >= hit.yBottom && hit.py <= yTop;
  return yTop >= hit.hCrit;
}

function aperture(p, base, wall, distance, item, cell) {
  const { inner: o } = item;
  const origin = wall.point(0, 0);
  const u = (p.x - origin[0]) * wall.axis[0] + (p.y - origin[1]) * wall.axis[1];
  const z = base + p.height;
  let left = cell.x;
  let right = left + cell.width;
  let low = Math.max(cell.y, z);
  let top = cell.y + cell.height;
  function clip(depth, x1, x2, y1, y2) {
    const k = distance / (distance + depth);
    left = Math.max(left, u + (x1 - u) * k);
    right = Math.min(right, u + (x2 - u) * k);
    low = Math.max(low, z + (y1 - z) * k);
    top = Math.min(top, z + (y2 - z) * k);
  }
  clip(frame.bar, cell.x, right, cell.y, top);
  clip(frame.edge, o.u - o.width / 2 + frame.edge, o.u + o.width / 2 - frame.edge, o.b + frame.edge, o.t - frame.edge);
  return { left, low, width: right - left, height: top - low };
}

export function buildLightIndex(
  h,
  plan,
  { step = 0.1, transmission = 0.7, outdoor = 10000, sky = 'overcast' } = {},
) {
  const neighbourVolumes = h.metrics.neighbours?.volumes ?? [];
  const seenIds = new Set();
  const neighbours = neighbourVolumes.map((v, i) => {
    const id = v.id ?? `n${i}`;
    if (seenIds.has(id)) {
      throw new Error(`Duplicate neighbour volume id in scene: ${id}`);
    }
    seenIds.add(id);
    return {
      id,
      bottom: v.box.center[1] - v.box.size[1] / 2,
      baseTop: v.box.center[1] + v.box.size[1] / 2,
      box: v.box,
    };
  });

  const staticBoxes = [
    ...h.platforms,
    ...siteBoxes(h, false),
    ...h.walls.flatMap((w) => finishBoxes(h, w)),
  ].map((b) => screen(b, null));
  const blocks = [h, ...h.blocks];
  const staticBlocked = (p, d) =>
    terrainHit(h, p, d) || blocks.some((b) => blockHit(b, p, d)) || staticBoxes.some((f) => f(p, d));

  const roomIds = [];
  const roomUses = {};
  const bareLux = {};
  const rays = [];
  const byNeighbour = Object.fromEntries(neighbours.map((n) => [n.id, []]));

  for (const level of plan.floors) {
    const { floor, partitions, rooms } = level;
    const targetRooms = rooms.filter((r) => LIGHT_USES.has(r.use));
    if (!targetRooms.length) continue;
    const scene = {
      ...h,
      c: { ...h.c, sightlines: { floor, partitions, tolerance: 0.1, goal: 'observe' } },
      metrics: { ...h.metrics },
    };
    const sl = sightlines(scene, sightPlan(scene));
    const pts = h.storeys[floor - 1].pts;
    const base = (floor - 1) * h.c.level;

    for (const room of targetRooms) {
      const p = { id: room.id, x: room.center[0], y: room.center[1], height: 0.85 };
      const inside = [p.x, p.y];
      roomIds.push(room.id);
      roomUses[room.id] = room.use;
      bareLux[room.id] = 0;

      for (const w of h.walls) {
        const wall = basis(w);
        const [na, nb] = wall.normal;
        const distance = (w.start[0] - p.x) * na + (w.start[1] - p.y) * nb;
        if (distance <= EPS) continue;
        for (const d of h.metrics.details[w.index].items) {
          if (!d.cells.length || d.inner.b < base || d.inner.b >= base + h.c.level) continue;
          for (const cell of d.cells) {
            const { left, low, width, height } = aperture(p, base, wall, distance, d, cell);
            if (width <= EPS || height <= EPS) continue;
            const nx = Math.ceil(width / step);
            const ny = Math.ceil(height / step);
            const dx = width / nx;
            const dy = height / ny;
            const factor = (dx * dy * outdoor * transmission) / 2;

            for (let i = 0; i < nx; i += 1) {
              for (let j = 0; j < ny; j += 1) {
                const uOff = phase(j, ny);
                const vOff = phase(i, nx);
                for (let k = 0; k < 2; k += 1) {
                  const face = wall.point(left + (i + (k ? 1 - uOff : uOff)) * dx, 0);
                  if (!interior(pts, inside, face)) continue;
                  const rx = face[0] - p.x;
                  const ry = face[1] - p.y;
                  const z = low + (j + (k ? 1 - vOff : vOff)) * dy;
                  const rise = z - base - p.height;
                  if (!partitionClear(sl.parts, inside, face, p.height, z - base)) continue;
                  const r2 = rx * rx + ry * ry + rise * rise;
                  const origin = [face[0], z, -face[1]];
                  const dir = [rx, rise, -ry];
                  if (staticBlocked(origin, dir)) continue;

                  const weight = ((radiance(sky, rise / Math.sqrt(r2)) * rise * distance) / (r2 * r2)) * factor;
                  bareLux[room.id] += weight;

                  const hits = [];
                  for (const n of neighbours) {
                    const hCrit = criticalTopForBox(n.box, origin, dir);
                    if (hCrit === null) continue;
                    hits.push({
                      neighbourId: n.id,
                      hCrit,
                      yBottom: n.bottom,
                      py: origin[1],
                      dy: dir[1],
                    });
                  }
                  if (hits.length === 0) continue;
                  const rayIndex = rays.length;
                  rays.push({ rayId: rayIndex, roomId: room.id, weight, hits });
                  for (const hit of hits) {
                    byNeighbour[hit.neighbourId].push({
                      rayIndex,
                      roomId: room.id,
                      weight,
                      hCrit: hit.hCrit,
                      yBottom: hit.yBottom,
                      py: hit.py,
                      dy: hit.dy,
                    });
                  }
                }
              }
            }
          }
        }
      }
    }
  }

  return { roomIds, roomUses, bareLux, neighbours, rays, byNeighbour };
}

export function buildSyntheticToyIndex({ roomIds, roomUses, baseLux, neighbours, rays }) {
  const byNeighbour = Object.fromEntries(neighbours.map((n) => [n.id, []]));
  const normalizedRays = rays.map((r, rayIndex) => {
    const hits = (r.hits ?? []).map((h) => {
      const n = neighbours.find((x) => x.id === h.neighbourId);
      const hit = {
        neighbourId: h.neighbourId,
        hCrit: h.hCrit,
        yBottom: n?.bottom ?? 0,
        py: 0.85,
        dy: 0.1,
      };
      byNeighbour[h.neighbourId].push({
        rayIndex,
        roomId: r.roomId,
        weight: r.weight,
        ...hit,
      });
      return hit;
    });
    return { rayId: r.rayId ?? rayIndex, roomId: r.roomId, weight: r.weight, hits };
  });
  return {
    roomIds: [...roomIds],
    roomUses: { ...roomUses },
    bareLux: { ...baseLux },
    neighbours: neighbours.map((n) => ({ ...n })),
    rays: normalizedRays,
    byNeighbour,
  };
}

export function evaluateAtHeights(idx, tops) {
  const lux = { ...idx.bareLux };
  const blockerCount = new Int32Array(idx.rays.length);
  for (let i = 0; i < idx.rays.length; i += 1) {
    const ray = idx.rays[i];
    let count = 0;
    for (const hit of ray.hits) {
      const top = tops[hit.neighbourId];
      if (top !== undefined && hitBlocksAtTop(hit, top)) count += 1;
    }
    blockerCount[i] = count;
    if (count > 0) lux[ray.roomId] -= ray.weight;
  }
  return { lux, blockerCount };
}

export function createIncrementalState(idx, initialTops) {
  const { lux, blockerCount } = evaluateAtHeights(idx, initialTops);
  return {
    currentTops: { ...initialTops },
    blockerCount,
    lux,
  };
}

// Updates ONLY rays referenced by changed neighbours; adjusts room lux ONLY on 0 -> >0 and >0 -> 0.
export function applyHeightDelta(idx, state, deltas) {
  let touchedEntries = 0;
  let transitions = 0;
  for (const [neighbourId, nextTop] of Object.entries(deltas)) {
    const prevTop = state.currentTops[neighbourId];
    if (prevTop === nextTop) continue;
    const entries = idx.byNeighbour[neighbourId] ?? [];
    for (const entry of entries) {
      touchedEntries += 1;
      const wasBlocked = prevTop !== undefined && hitBlocksAtTop(entry, prevTop);
      const isBlocked = nextTop !== undefined && hitBlocksAtTop(entry, nextTop);
      if (wasBlocked === isBlocked) continue;
      const prevCount = state.blockerCount[entry.rayIndex];
      const nextCount = prevCount + (isBlocked ? 1 : -1);
      state.blockerCount[entry.rayIndex] = nextCount;
      if (prevCount === 0 && nextCount > 0) {
        state.lux[entry.roomId] -= entry.weight;
        transitions += 1;
      } else if (prevCount > 0 && nextCount === 0) {
        state.lux[entry.roomId] += entry.weight;
        transitions += 1;
      }
    }
    state.currentTops[neighbourId] = nextTop;
  }
  return { touchedEntries, transitions, lux: state.lux };
}

function minForUses(roomIds, roomUses, lux, uses) {
  const vals = roomIds.filter((id) => uses.includes(roomUses[id])).map((id) => lux[id]);
  return vals.length ? Math.min(...vals) : null;
}

export function classifyIntervals(idx, lowTops, highTops, thresholds = THRESHOLDS) {
  const lowEval = evaluateAtHeights(idx, highTops).lux;
  const highEval = evaluateAtHeights(idx, lowTops).lux;
  const rooms = {};
  for (const id of idx.roomIds) {
    rooms[id] = { use: idx.roomUses[id], luxLow: lowEval[id], luxHigh: highEval[id] };
  }
  const checkGroup = (uses, threshold) => {
    const l = minForUses(idx.roomIds, idx.roomUses, lowEval, uses);
    const h = minForUses(idx.roomIds, idx.roomUses, highEval, uses);
    if (l === null || h === null) return { luxLow: null, luxHigh: null, status: INTERVAL_STATUS.PASS };
    return { luxLow: l, luxHigh: h, status: classifyIntervalThreshold(l, h, threshold) };
  };
  return {
    rooms,
    thresholds: {
      livingMin: checkGroup(['living'], thresholds.livingMin),
      otherMin: checkGroup(['kitchen', 'bedroom'], thresholds.otherMin),
      livingBrief: checkGroup(['living'], thresholds.livingBrief),
    },
  };
}

export function rankQueryNeighbours(idx, lowTops, highTops, threshold) {
  const lowEval = evaluateAtHeights(idx, highTops).lux;
  const highEval = evaluateAtHeights(idx, lowTops).lux;
  const uncertainRooms = new Set(
    idx.roomIds.filter((id) => classifyIntervalThreshold(lowEval[id], highEval[id], threshold) === INTERVAL_STATUS.QUERY),
  );
  const scores = [];
  for (const n of idx.neighbours) {
    const entries = idx.byNeighbour[n.id] ?? [];
    let uncertainWeight = 0;
    let uncertainRays = 0;
    for (const entry of entries) {
      if (!uncertainRooms.has(entry.roomId)) continue;
      const blockedLow = hitBlocksAtTop(entry, lowTops[n.id]);
      const blockedHigh = hitBlocksAtTop(entry, highTops[n.id]);
      if (!blockedLow && blockedHigh) {
        uncertainWeight += entry.weight;
        uncertainRays += 1;
      }
    }
    scores.push({ neighbourId: n.id, uncertainWeight, uncertainRays });
  }
  return scores.sort((a, b) => b.uncertainWeight - a.uncertainWeight);
}
