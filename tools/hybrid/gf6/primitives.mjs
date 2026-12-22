import {rules} from '../fresh/arch35/facade.mjs';
import {checkGrid} from '../fresh/arch37/catalogue.mjs';
import {findRoom, roundMeters, streetWalls} from '../gf5/geometry.mjs';

const eps = 1e-6;
const roomEps = 1e-7;
const axisTol = 0.1500001;

export const PRIMITIVES = [
 {id: 0, label: 'Гостиные: ширина +30 см', field: 'dWidth', delta: 30, target: 'livingAll'},
 {id: 1, label: 'Гостиные: ширина +20 см', field: 'dWidth', delta: 20, target: 'livingAll'},
 {id: 2, label: 'Гостиные: ширина +10 см', field: 'dWidth', delta: 10, target: 'livingAll'},
 {id: 3, label: 'Спальня (лучи): сдвиг −40 см', field: 'dShift', delta: -40, target: 'bedroomOne'},
 {id: 4, label: 'Спальня (лучи): сдвиг +40 см', field: 'dShift', delta: 40, target: 'bedroomOne'},
 {id: 5, label: 'Спальня (лучи): сдвиг −20 см', field: 'dShift', delta: -20, target: 'bedroomOne'},
 {id: 6, label: 'Спальня (лучи): сдвиг +20 см', field: 'dShift', delta: 20, target: 'bedroomOne'},
 {id: 7, label: 'Гостиная (свет): сдвиг −20 см', field: 'dShift', delta: -20, target: 'livingOne'},
 {id: 8, label: 'Гостиная (свет): сдвиг +20 см', field: 'dShift', delta: 20, target: 'livingOne'},
 {id: 9, label: 'Гостиная (свет): ширина +10 см', field: 'dWidth', delta: 10, target: 'livingOne'},
];

const winKey = (wall, index) => `${wall}:${index}`;
const compareWindows = (a, b) =>
 (b.isStreet ? 1 : 0) - (a.isStreet ? 1 : 0) || a.wall - b.wall || a.index - b.index;

function wallLengths(plan) {
 const pts = plan?.pts;
 if (!Array.isArray(pts) || pts.length < 3) throw new TypeError('План требует pts');
 return pts.map((p, i) => {
  const q = pts[(i + 1) % pts.length];
  return Math.hypot(q[0] - p[0], q[1] - p[1]);
 });
}

function structuralChecks(fixed, lengths, level) {
 let corner = 0, pier = 0, aspect = 0;
 const {min: minAspect, max: maxAspect} = rules.window_vertical_ru;
 const minCorner = rules.window_corner_distance.min;
 const minPier = rules.pier_min.min;
 for (const [w, row] of fixed.entries()) {
  const len = lengths[w];
  const byFloor = Map.groupBy(row, o => Math.floor((o.b + eps) / level));
  for (const group of byFloor.values()) {
   const sorted = [...group].sort((a, b) => a.u - a.width / 2 - (b.u - b.width / 2));
   for (let i = 1; i < sorted.length; i++) {
    const prev = sorted[i - 1], curr = sorted[i];
    const gap = curr.u - curr.width / 2 - (prev.u + prev.width / 2);
    if (gap + eps < minPier) pier++;
   }
  }
  for (const o of row) {
   if (o.kind !== 'window') continue;
   const left = o.u - o.width / 2, right = o.u + o.width / 2;
   if (Math.min(left, len - right) + eps < minCorner) corner++;
   const ratio = (o.t - o.b) / o.width;
   if (ratio + eps < minAspect || ratio > maxAspect + eps) aspect++;
  }
 }
 return [corner, pier, aspect];
}

function alignedPairs(fixed, level) {
 const pairs = [];
 for (const [w, row] of fixed.entries()) {
  for (let i = 0; i < row.length; i++) {
   if (row[i].kind !== 'window') continue;
   const fi = Math.floor((row[i].b + eps) / level);
   for (let j = i + 1; j < row.length; j++) {
    if (row[j].kind !== 'window') continue;
    const fj = Math.floor((row[j].b + eps) / level);
    if (fi !== fj && Math.abs(row[i].u - row[j].u) <= axisTol) pairs.push([w, i, j]);
   }
  }
 }
 return pairs;
}

function pickOneWindow(windows, scoreRoom) {
 if (!windows.length) return null;
 const byRoom = Map.groupBy(windows, w => w.roomId);
 const roomIds = [...byRoom.keys()].sort((a, b) => scoreRoom(a, b) || a.localeCompare(b));
 const chosen = [...byRoom.get(roomIds[0])].sort(compareWindows);
 return chosen[0];
}

export function selectTargets(project, plan, baseResult) {
 const {fixed, rooms, level} = project.input;
 const streets = streetWalls(project.input);
 const windows = [];
 for (const [wall, row] of fixed.entries()) {
  for (const [index, opening] of row.entries()) {
   if (opening.kind !== 'window') continue;
   const zone = findRoom(rooms, level, wall, opening);
   windows.push({
    key: winKey(wall, index),
    wall,
    index,
    roomId: zone.id,
    use: zone.use,
    zone,
    isStreet: streets.has(wall),
   });
  }
 }
 const livingWindows = windows.filter(w => w.use === 'living');
 const bedroomWindows = windows.filter(w => w.use === 'bedroom');
 const bedroomWindow = pickOneWindow(
  bedroomWindows,
  (a, b) => (baseResult.rays[b] ?? 0) - (baseResult.rays[a] ?? 0),
 );
 const livingWindow = pickOneWindow(
  livingWindows,
  (a, b) => (baseResult.lux[a] ?? Infinity) - (baseResult.lux[b] ?? Infinity),
 );
 const lengths = wallLengths(plan);
 const baseChecks = structuralChecks(fixed, lengths, level);
 const baseAligned = alignedPairs(fixed, level);
 return {livingWindows, bedroomWindow, livingWindow, lengths, baseChecks, baseAligned};
}

export function targetWindowsFor(targets, primitive) {
 if (primitive.target === 'livingAll') return targets.livingWindows;
 if (primitive.target === 'bedroomOne') return targets.bedroomWindow ? [targets.bedroomWindow] : [];
 if (primitive.target === 'livingOne') return targets.livingWindow ? [targets.livingWindow] : [];
 throw new TypeError(`Неизвестная цель примитива: ${primitive.target}`);
}

function applyPrimitiveToMap(deltas, targets, primitive) {
 const list = targetWindowsFor(targets, primitive);
 if (!list.length) return {hasTarget: false, changed: 0};
 let changed = 0;
 for (const w of list) {
  const prev = deltas.get(w.key) ?? {dWidth: 0, dShift: 0};
  if (prev[primitive.field] !== primitive.delta) {
   deltas.set(w.key, {...prev, [primitive.field]: primitive.delta});
   changed++;
  }
 }
 return {hasTarget: true, changed};
}

export function computeDeltas(targets, edits) {
 const deltas = new Map();
 let lastHasTarget = true;
 let lastChanged = 0;
 for (const digit of edits) {
  const step = applyPrimitiveToMap(deltas, targets, PRIMITIVES[digit]);
  lastHasTarget = step.hasTarget;
  lastChanged = step.changed;
 }
 return {deltas, lastHasTarget, lastChanged};
}

export function applyDeltas(baseProject, deltas) {
 const next = structuredClone(baseProject);
 next.input.fixed = next.input.fixed.map((row, w) =>
  row.map((opening, i) => {
   const d = deltas.get(winKey(w, i));
   if (!d || (d.dWidth === 0 && d.dShift === 0)) return {...opening};
   const width = roundMeters(opening.width + d.dWidth / 100);
   const u = roundMeters(opening.u + d.dShift / 100);
   if (!(width > 0)) throw Error('Неположительная ширина окна');
   return {...opening, width, u};
  }),
 );
 return next;
}

function hasOverlapOrWallOverflow(fixed, lengths, level) {
 for (const [w, row] of fixed.entries()) {
  const len = lengths[w];
  const byFloor = Map.groupBy(row, o => Math.floor((o.b + eps) / level));
  for (const group of byFloor.values()) {
   const sorted = [...group].sort((a, b) => a.u - a.width / 2 - (b.u - b.width / 2));
   for (let i = 0; i < sorted.length; i++) {
    const o = sorted[i];
    if (o.width <= 0 || o.u - o.width / 2 < -roomEps || o.u + o.width / 2 > len + roomEps) return true;
    if (i > 0 && o.u - o.width / 2 < sorted[i - 1].u + sorted[i - 1].width / 2 - roomEps) return true;
   }
  }
 }
 return false;
}

function hasStructuralRisk(candidateFixed, targets, level, targetWindows, marginCm) {
 if (marginCm < -1e-4) return true;
 if (hasOverlapOrWallOverflow(candidateFixed, targets.lengths, level)) return true;
 try {
  checkGrid(candidateFixed);
 } catch {
  return true;
 }
 for (const [w, i, j] of targets.baseAligned) {
  if (Math.abs(candidateFixed[w][i].u - candidateFixed[w][j].u) > axisTol) return true;
 }
 const checks = structuralChecks(candidateFixed, targets.lengths, level);
 if (checks.some((c, i) => c > targets.baseChecks[i])) return true;
 return targetWindows.some(tw => !(candidateFixed[tw.wall][tw.index].width > 0));
}

function roomLabel(targetWindows) {
 const ids = [...new Set(targetWindows.map(w => w.roomId))].sort((a, b) => a.localeCompare(b));
 return ids.join(',');
}

export function buildMenu(baseProject, targets, currentDeltas) {
 const level = baseProject.input.level;
 return PRIMITIVES.map(primitive => {
  const targetWindows = targetWindowsFor(targets, primitive);
  const room = roomLabel(targetWindows);
  if (!targetWindows.length) {
   return {id: primitive.id, label: primitive.label, room, margin: 0, affected: 0, risk: true};
  }
  const nextDeltas = new Map(currentDeltas);
  const {changed} = applyPrimitiveToMap(nextDeltas, targets, primitive);
  let candidateFixed;
  try {
   candidateFixed = applyDeltas(baseProject, nextDeltas).input.fixed;
  } catch {
   return {id: primitive.id, label: primitive.label, room, margin: -100, affected: changed, risk: true};
  }
  const margins = targetWindows.map(tw => {
   const o = candidateFixed[tw.wall][tw.index];
   return Math.min(o.u - o.width / 2 - tw.zone.from, tw.zone.to - (o.u + o.width / 2)) * 100;
  });
  const margin = Math.round(Math.min(...margins) * 100) / 100;
  const risk = changed === 0 || hasStructuralRisk(candidateFixed, targets, level, targetWindows, margin);
  return {id: primitive.id, label: primitive.label, room, margin, affected: changed, risk};
 });
}
