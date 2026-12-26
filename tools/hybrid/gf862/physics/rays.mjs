import { views } from '../../fresh/synth/views.mjs';
import { sightPlan, sightlines } from '../../fresh/synth/sightlines.mjs';
import { normalizeRayCount } from './judge.mjs';

export function streetSamples(c, count) {
  const [left, front, right] = c.plot.bounds;
  const denom = count - 1;
  return Array.from({ length: count }, (_, i) => [
    left + (i * (right - left)) / denom,
    -front,
    1.6 - c.base,
  ]);
}

const MAX_OBSERVERS_PER_CALL = 256;

export function measureBedroomStreetRays(h, level, count = 201, targetScale = 201) {
  const { floor, partitions, rooms } = level;
  const scene = {
    ...h,
    c: { ...h.c, sightlines: { floor, partitions, tolerance: 0.1, goal: 'observe' } },
    metrics: { ...h.metrics },
  };
  scene.metrics.sightlines = sightlines(scene, sightPlan(scene));
  const observers = streetSamples(scene.c, count);
  const byRoom = {};
  for (const { id, center: [x, y] } of rooms.filter((r) => r.use === 'bedroom')) {
    let clear = 0;
    let total = 0;
    let unknown = 0;
    for (let offset = 0; offset < observers.length; offset += MAX_OBSERVERS_PER_CALL) {
      const chunk = observers.slice(offset, offset + MAX_OBSERVERS_PER_CALL);
      scene.c.viewStudy = { floor, wall: 0, eye: [x, y, 1.55], observers: chunk };
      const street = views(scene).street;
      clear += street.clear;
      total += street.total;
      unknown += street.unknown;
    }
    if (unknown !== 0) {
      throw new Error(`Unknown street visibility rays (${unknown}) for room ${id}`);
    }
    byRoom[id] = {
      clear,
      total,
      scaled201: normalizeRayCount(clear, total, targetScale),
    };
  }
  return byRoom;
}
