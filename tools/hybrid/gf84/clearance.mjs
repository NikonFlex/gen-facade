import {readdirSync, readFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const EPS = 1e-6;
const VENT_ID = 128;

// Inverse of roof21.mjs coordinates(w):
//   tangent = (dx, dy), outward normal = (dy, -dx)
export function toWorldQuad(w, l, r, zMin, zMax) {
 const [sx, sy] = w.start;
 const dx = (w.end[0] - sx) / w.length;
 const dy = (w.end[1] - sy) / w.length;
 const pt = (u, z) => [sx + u * dx + z * dy, sy + u * dy - z * dx];
 return [pt(l, zMin), pt(r, zMin), pt(r, zMax), pt(l, zMax)];
}

function partToWorldBox(wallMap, p) {
 const w = wallMap.get(p.wall);
 if (!w) throw new Error(`Стена ${p.wall} не найдена для детали ${p.id}`);
 const us = p.points.map(q => q[0]);
 const ys = p.points.map(q => q[1]);
 const l = Math.min(...us);
 const r = Math.max(...us);
 const yMin = Math.min(...ys);
 const yMax = Math.max(...ys);
 const zMin = Number(p.z);
 const zMax = zMin + Number(p.depth);
 return {
  wall: p.wall,
  id: p.id,
  u: (l + r) / 2,
  yMin,
  yMax,
  quad: toWorldQuad(w, l, r, zMin, zMax),
 };
}

function projectPoly(poly, ax, ay) {
 let min = Infinity;
 let max = -Infinity;
 for (const [x, y] of poly) {
  const v = x * ax + y * ay;
  if (v < min) min = v;
  if (v > max) max = v;
 }
 return [min, max];
}

// Strict 2D SAT overlap (> EPS); touching edges/faces are allowed.
function polysOverlap2D(a, b) {
 for (const poly of [a, b]) {
  for (let i = 0; i < poly.length; i++) {
   const [x1, y1] = poly[i];
   const [x2, y2] = poly[(i + 1) % poly.length];
   const len = Math.hypot(x2 - x1, y2 - y1);
   if (len <= EPS) continue;
   const ax = -(y2 - y1) / len;
   const ay = (x2 - x1) / len;
   const [aMin, aMax] = projectPoly(a, ax, ay);
   const [bMin, bMax] = projectPoly(b, ax, ay);
   if (aMax <= bMin + EPS || bMax <= aMin + EPS) return false;
  }
 }
 return true;
}

const verticalOverlap = (aMin, aMax, bMin, bMax) => aMax > bMin + EPS && bMax > aMin + EPS;

function wallSegment(w) {
 const yMin = Math.min(...w.ground);
 const yMax = Math.max(...w.top.map(q => q[1]));
 return {wall: w.index, yMin, yMax, seg: [w.start, w.end]};
}

export function clearance(h) {
 if (!h || !Array.isArray(h.walls)) {
  throw new TypeError('Ожидается геометрия дома с массивом walls');
 }
 const wallMap = new Map(h.walls.map(w => [w.index, w]));
 const allParts = (h.decor?.parts ?? []).map(p => partToWorldBox(wallMap, p));
 const vents = allParts.filter(p => p.id === VENT_ID);
 const wallSegs = h.walls.map(wallSegment);
 const hits = [];

 for (const v of vents) {
  for (const ws of wallSegs) {
   if (ws.wall === v.wall) continue;
   if (!verticalOverlap(v.yMin, v.yMax, ws.yMin, ws.yMax)) continue;
   if (polysOverlap2D(v.quad, ws.seg)) {
    hits.push({kind: 'wall', wall: v.wall, u: Number(v.u.toFixed(3)), otherWall: ws.wall});
   }
  }
  for (const other of allParts) {
   if (other.wall === v.wall) continue;
   if (!verticalOverlap(v.yMin, v.yMax, other.yMin, other.yMax)) continue;
   if (polysOverlap2D(v.quad, other.quad)) {
    hits.push({
     kind: 'detail',
     wall: v.wall,
     u: Number(v.u.toFixed(3)),
     otherWall: other.wall,
     otherId: other.id,
    });
   }
  }
 }

 return {ok: hits.length === 0, count: vents.length, hits};
}

async function runCli() {
 const {install} = await import('./install.mjs');
 install();
 const {load} = await import('../fresh/world33/cases.mjs');
 const {generate} = await import('../fresh/synth/core.mjs');
 const {DEFAULT_SITE} = await import('../gf5/measure.mjs');
 const {applyPatch} = await import('../gf8/gallery/patch.mjs');

 const {lib} = load(DEFAULT_SITE);
 const rowsDir = resolve(process.cwd(), 'outputs/gf84/rows');
 const files = readdirSync(rowsDir).filter(f => f.endsWith('.json')).sort();

 for (const file of files) {
  const doc = JSON.parse(readFileSync(join(rowsDir, file), 'utf8'));
  const pickIdx = doc.picks?.tint;
  const trial = pickIdx !== undefined && pickIdx !== null ? doc.trials?.[pickIdx] : null;
  if (!trial?.ok || !trial.patch) continue;
  const proj = applyPatch(doc.project, trial.patch);
  if (proj.input?.gf84Vent !== true) continue;
  const h = generate(lib, structuredClone(proj.input));
  const res = clearance(h);
  process.stdout.write(`${JSON.stringify({id: doc.id, hits: res.hits, count: res.count, ok: res.ok})}\n`);
 }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
 runCli().catch(err => {
  process.stderr.write(`${err?.stack ?? err}\n`);
  process.exit(1);
 });
}
