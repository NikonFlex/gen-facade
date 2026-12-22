import {roofAt} from '../fresh/synth/core.mjs';
import {outlets} from '../fresh/synth/outlets31.mjs';
import {inspectDrain} from '../gf8/linked/drain.mjs';

const EPS = 1e-6;
const SUPPORTED_ROOFS = new Set(['shed', 'gable']);

const fail = (reason, extra = {}) => ({
 ok: false,
 reason,
 paths: extra.paths ?? [],
 missingWalls: extra.missingWalls ?? [],
 lowWalls: extra.lowWalls ?? [],
 outlets: extra.outlets ?? 0,
});

function checkSupported(h) {
 if (!h || typeof h !== 'object' || !h.c || !Array.isArray(h.pts) || !Array.isArray(h.walls)) {
  throw new TypeError('Некорректный объект геометрии дома');
 }
 const roof = h.c.roof;
 if (!SUPPORTED_ROOFS.has(roof)) {
  return `Форма крыши «${String(roof)}» не поддерживается проверкой стока`;
 }
 if (h.c.fold && Math.abs(Number(h.c.fold)) > EPS) {
  return 'Складчатая крыша (fold) не поддерживается проверкой стока';
 }
 if (h.c.gableForm) {
  return `Составная форма «${String(h.c.gableForm)}» не поддерживается проверкой стока`;
 }
 if (Array.isArray(h.blocks) && h.blocks.length > 0) {
  return 'Дома с отдельными блоками не поддерживаются проверкой стока';
 }
 const expectedPlanes = roof === 'shed' ? 1 : 2;
 if (!Array.isArray(h.planes) || h.planes.length !== expectedPlanes) {
  return `Ожидалось плоскостей ската: ${expectedPlanes}, получено: ${h.planes?.length ?? 0}`;
 }
 if (h.pts.length < 4 || h.pts.length !== h.walls.length) {
  return 'Несогласованный контур плана и число стен';
 }
 for (let i = 0; i < h.walls.length; i++) {
  const w = h.walls[i];
  const a = h.pts[i];
  const b = h.pts[(i + 1) % h.pts.length];
  if (
   !w ||
   w.index !== i ||
   !Array.isArray(w.start) ||
   !Array.isArray(w.end) ||
   Math.hypot(w.start[0] - a[0], w.start[1] - a[1]) > EPS ||
   Math.hypot(w.end[0] - b[0], w.end[1] - b[1]) > EPS
  ) {
   return `Несогласована привязка стены ${i + 1} к контуру плана`;
  }
 }
 for (const plane of h.planes) {
  if (!Array.isArray(plane) || plane.length < 3 || !plane.every(Number.isFinite)) {
   return 'Некорректные коэффициенты плоскости ската';
  }
  if (Math.hypot(plane[0], plane[1]) <= EPS) {
   return 'Нулевой уклон плоскости ската';
  }
 }
 if (roof === 'gable') {
  const [p0, p1] = h.planes;
  if (Math.hypot(p0[0] + p1[0], p0[1] + p1[1]) > EPS) {
   return 'Двускатная крыша имеет не противоположные уклоны скатов';
  }
  const diffs = h.pts.map(([x, y]) => planeZ(p0, x, y) - planeZ(p1, x, y));
  if (!diffs.some(d => d > EPS) || !diffs.some(d => d < -EPS)) {
   return 'Конёк двускатной крыши не проходит внутри контура плана';
  }
 }
 return null;
}

const planeZ = (plane, x, y) => plane[0] * x + plane[1] * y + plane[2];

function dedupeSorted(values) {
 const sorted = [...values].sort((a, b) => a - b);
 const out = [];
 for (const v of sorted) {
  if (!out.length || v - out.at(-1) > EPS) out.push(v);
 }
 return out;
}

function stripExitsForPlane(h, planeIdx) {
 const plane = h.planes[planeIdx];
 const norm = Math.hypot(plane[0], plane[1]);
 // Steepest descent vector d = (ux, uy), perpendicular axis n = (nx, ny)
 const ux = -plane[0] / norm;
 const uy = -plane[1] / norm;
 const nx = -uy;
 const ny = ux;

 const pts = h.pts;
 const projections = dedupeSorted(pts.map(([x, y]) => x * nx + y * ny));
 const receiving = new Set();

 for (let s = 0; s < projections.length - 1; s++) {
  const sMid = (projections[s] + projections[s + 1]) / 2;
  const crossings = [];
  for (let i = 0; i < pts.length; i++) {
   const [ax, ay] = pts[i];
   const [bx, by] = pts[(i + 1) % pts.length];
   const sa = ax * nx + ay * ny;
   const sb = bx * nx + by * ny;
   if ((sa <= sMid && sb <= sMid) || (sa >= sMid && sb >= sMid)) continue;
   if (Math.abs(sb - sa) <= EPS) continue;
   const frac = (sMid - sa) / (sb - sa);
   const px = ax + frac * (bx - ax);
   const py = ay + frac * (by - ay);
   const t = px * ux + py * uy;
   crossings.push({t, x: px, y: py, wall: i + 1});
  }
  crossings.sort((a, b) => a.t - b.t);
  if (crossings.length % 2 !== 0) {
   return {error: 'Неоднозначное пересечение полосы стока с контуром плана'};
  }
  for (let k = 0; k < crossings.length; k += 2) {
   const exit = crossings[k + 1];
   const zPlane = planeZ(plane, exit.x, exit.y);
   const zRoof = roofAt(h, exit.x, exit.y);
   if (Math.abs(zPlane - zRoof) <= EPS) {
    receiving.add(exit.wall);
   }
  }
 }
 return {walls: [...receiving].sort((a, b) => a - b)};
}

export function flow(h) {
 const unsupported = checkSupported(h);
 if (unsupported) return fail(unsupported);

 const paths = [];
 const flowWallSet = new Set();
 for (let i = 0; i < h.planes.length; i++) {
  const res = stripExitsForPlane(h, i);
  if (res.error) return fail(res.error, {paths});
  if (res.walls.length === 0) {
   return fail(`Для плоскости ската ${i} не найдена ни одна принимающая стена`, {paths});
  }
  paths.push({plane: i, walls: res.walls});
  for (const w of res.walls) flowWallSet.add(w);
 }

 const drain = inspectDrain(h, {outletsFn: outlets, roofAtFn: roofAt});
 const lowWalls = [...new Set([...flowWallSet, ...drain.lowWalls])].sort((a, b) => a - b);
 const drainedSet = new Set(drain.drainedWalls);
 const missingWalls = lowWalls.filter(w => !drainedSet.has(w));
 const outletCount = drain.outlets.length;

 if (lowWalls.length === 0) {
  return fail('Не найдены принимающие нижние кромки крыши', {paths, lowWalls, missingWalls, outlets: outletCount});
 }
 if (missingWalls.length > 0) {
  return fail(`Нет связного выпуска на стенах: ${missingWalls.join(', ')}`, {
   paths,
   lowWalls,
   missingWalls,
   outlets: outletCount,
  });
 }
 return {
  ok: true,
  reason: '',
  paths,
  missingWalls: [],
  lowWalls,
  outlets: outletCount,
 };
}
