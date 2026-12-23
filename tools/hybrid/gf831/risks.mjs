import {measureFacade} from '../fresh/arch35/facade.mjs';

const EPS = 1e-6;
const GAP_CAP = 2.0;
const KEY_DECOR = new Set([116, 117, 118, 119, 128, 179, 183]);

function partBox(part) {
 const xs = part.points.map(p => p[0]);
 const ys = part.points.map(p => p[1]);
 return {
  id: part.id,
  wall: part.wall,
  opening: part.opening,
  l: Math.min(...xs),
  r: Math.max(...xs),
  b: Math.min(...ys),
  t: Math.max(...ys),
 };
}

function winBox(o) {
 return {l: o.u - o.width / 2, r: o.u + o.width / 2, b: o.b, t: o.t};
}

function verticalOverlap(a, b) {
 return Math.min(a.t, b.t) > Math.max(a.b, b.b) + EPS;
}

function horizGap(a, b) {
 if (a.r <= b.l) return b.l - a.r;
 if (b.r <= a.l) return a.l - b.r;
 return -Math.min(a.r - b.l, b.r - a.l);
}

function countViolations(m) {
 const pier = m.pier[1] - m.pier[0];
 const corner = m.corner[1] - m.corner[0];
 const aspect = m.aspect[1] - m.aspect[0];
 return {pier, corner, aspect, total: pier + corner + aspect};
}

function openingChanged(a, b) {
 return (
  Math.abs(a.u - b.u) > EPS ||
  Math.abs(a.width - b.width) > EPS ||
  Math.abs(a.b - b.b) > EPS ||
  Math.abs(a.t - b.t) > EPS
 );
}

export function risks(h, fixed) {
 const beforeV = countViolations(measureFacade(h));
 const afterH = {...h, walls: h.walls.map((w, i) => ({...w, openings: fixed[i]}))};
 const afterV = countViolations(measureFacade(afterH));

 const partsByWall = new Map();
 for (const part of h.decor?.parts ?? []) {
  if (!Array.isArray(part.points) || !part.points.length) continue;
  if (!partsByWall.has(part.wall)) partsByWall.set(part.wall, []);
  partsByWall.get(part.wall).push(partBox(part));
 }

 let changedCount = 0;
 let shiftCm = 0;
 let sillLiftCm = 0;
 let moveCm = 0;
 let decorConflicts = 0;
 let keyDecorConflicts = 0;
 let minDecorGap = GAP_CAP;
 let minPierGap = GAP_CAP;
 let minCornerGap = GAP_CAP;
 const level = h.c.level;

 for (let wIdx = 0; wIdx < h.walls.length; wIdx++) {
  const wall = h.walls[wIdx];
  const oldOps = wall.openings;
  const newOps = fixed[wIdx];
  const wallParts = partsByWall.get(wall.index ?? wIdx) ?? [];

  for (let i = 0; i < oldOps.length; i++) {
   const oldO = oldOps[i];
   const newO = newOps[i];
   if (!newO || !openingChanged(oldO, newO)) continue;

   changedCount += 1;
   const du = Math.abs(newO.u - oldO.u);
   const dw = Math.abs(newO.width - oldO.width);
   const db = Math.abs(newO.b - oldO.b);
   const dt = Math.abs(newO.t - oldO.t);
   shiftCm += du * 100;
   sillLiftCm += (db + dt) * 100;
   moveCm += (du + dw + db + dt) * 100;

   const nb = winBox(newO);
   const ob = winBox(oldO);
   const floorNew = Math.floor((newO.b + EPS) / level);

   // Pier gap to neighbors on same floor
   for (let j = 0; j < newOps.length; j++) {
    if (j === i) continue;
    const other = newOps[j];
    if (Math.floor((other.b + EPS) / level) !== floorNew) continue;
    const gap = horizGap(nb, winBox(other));
    if (gap < minPierGap) minPierGap = gap;
   }

   if (newO.kind !== 'window') continue;
   const cornerGap = Math.min(nb.l, wall.length - nb.r);
   if (cornerGap < minCornerGap) minCornerGap = cornerGap;

   for (const p of wallParts) {
    if (p.opening === i) continue;
    if (!verticalOverlap(nb, p)) continue;
    const gap = horizGap(nb, p);
    if (gap < minDecorGap) minDecorGap = gap;
    const wasHit = verticalOverlap(ob, p) && horizGap(ob, p) < -EPS;
    const nowHit = gap < -EPS;
    if (nowHit && !wasHit) {
     decorConflicts += 1;
     if (KEY_DECOR.has(p.id)) keyDecorConflicts += 1;
    }
   }
  }
 }

 return {
  gf31_changed_count: changedCount,
  gf31_geom_delta: afterV.total - beforeV.total,
  gf31_pier_delta: afterV.pier - beforeV.pier,
  gf31_corner_delta: afterV.corner - beforeV.corner,
  gf31_aspect_delta: afterV.aspect - beforeV.aspect,
  gf31_decor_conflicts: decorConflicts,
  gf31_key_decor_conflicts: keyDecorConflicts,
  gf31_min_decor_gap: minDecorGap,
  gf31_min_pier_gap: minPierGap,
  gf31_min_corner_gap: minCornerGap,
  gf31_shift_cm: shiftCm,
  gf31_sill_lift_cm: sillLiftCm,
  gf31_move_cm: moveCm,
 };
}

export function riskScore(r) {
 const geom = Math.max(0, r.gf31_geom_delta) * 1e6;
 const decor = r.gf31_key_decor_conflicts * 1e4 + r.gf31_decor_conflicts * 1e3;
 const gapPenalty = Math.max(0, 0.1 - r.gf31_min_decor_gap) * 50;
 const move = r.gf31_move_cm + r.gf31_shift_cm * 0.5 + r.gf31_sill_lift_cm * 0.5;
 return geom + decor + gapPenalty + move;
}
