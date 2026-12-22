import {findRoom, roundMeters} from '../gf5/geometry.mjs';

const EPS = 1e-6;
const CMS = [10, 5, 0];
const THEMES = [3, 4, null];
const SHUTTERS = [
 {code: 45, scale: 1, fold: false},
 {code: 47, scale: 1, fold: false},
 {code: 45, scale: 0.75, fold: false},
 {code: 47, scale: 0.75, fold: false},
 {code: 45, scale: 1, fold: true},
 {code: 45, scale: 0.75, fold: true},
 {code: 0, scale: 1, fold: false},
];

export function menu(_project) {
 const out = [];
 for (const cm of CMS) {
  const groups = cm > 0 ? [false, true] : [false];
  for (const group of groups) {
   for (const theme of THEMES) {
    for (const shutter of SHUTTERS) {
     out.push({cm, group, theme, ...shutter});
    }
   }
  }
 }
 return out;
}

export function widen(project, {cm, group = false}) {
 const next = structuredClone(project);
 if (!cm) return next;
 const {fixed, rooms, level} = next.input;
 if (!Array.isArray(fixed) || !Array.isArray(rooms)) {
  throw new Error('Нет данных окон или комнат');
 }
 const delta = cm / 100;
 const targetWalls = new Set();
 const livingTargets = [];

 for (let w = 0; w < fixed.length; w++) {
  for (let i = 0; i < fixed[w].length; i++) {
   const o = fixed[w][i];
   if (o.kind !== 'window') continue;
   const room = findRoom(rooms, level, w, o);
   if (room.use === 'living') {
    targetWalls.add(w);
    livingTargets.push([w, i]);
   }
  }
 }

 if (group) {
  for (const w of targetWalls) {
   for (const o of fixed[w]) {
    if (o.kind === 'window') o.width = roundMeters(o.width + delta);
   }
  }
 } else {
  for (const [w, i] of livingTargets) {
   fixed[w][i].width = roundMeters(fixed[w][i].width + delta);
  }
 }
 return next;
}

export function rank(rows) {
 let best = -1;
 for (let i = 0; i < rows.length; i++) {
  const r = rows[i];
  if (!r || r.ok !== true) continue;
  if (best === -1) {
   best = i;
   continue;
  }
  const b = rows[best];
  if (r.s > b.s + EPS) {
   best = i;
  } else if (Math.abs(r.s - b.s) <= EPS) {
   if (r.a > b.a + EPS) {
    best = i;
   } else if (Math.abs(r.a - b.a) <= EPS && r.edits < b.edits) {
    best = i;
   }
  }
 }
 return best;
}
