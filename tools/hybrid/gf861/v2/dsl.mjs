import {createHash} from 'node:crypto';
import {ids as BANNED_CUTS} from '../../fresh/synth/aperture21.mjs';
import {catalog21} from '../../fresh/synth/registry21.mjs';
import {profiles21} from '../../fresh/synth/styles21.mjs';
import {roundMeters} from '../../gf5/geometry.mjs';
import {lib} from '../../gf88/scan.mjs';

const EPS = 1e-7;
const OVERLAP_EPS = 1e-8;
const GRID_STEP = 0.05;
const MIN_BAND_W = 0.5;
const MIN_BAND_H = 0.25;
const MAX_BANDS = 2;
const MAX_DECOR = 10;
const MAX_OPS = 3;
const MAX_PATCH_FIELDS = 4;
const MIN_GAP = 0.45;
const EDGE_MARGIN = 0.15;
const SPLIT_GAP = 0.6;
const PORTFOLIO_SAMPLE_SIZE = 9;
const BAND_PLACE_ATTEMPTS = 32;

export const DSL_FIELDS = [
 'style', 'roof', 'material', 'secondary', 'finish', 'bands',
 'decor', 'composition', 'rhythm', 'profile', 'order', 'ops',
];
export const BAND_FIELDS = ['wall', 'from', 'to', 'bottom', 'top', 'role', 'material'];
export const BAND_ROLES = ['main', 'accent', 'plinth', 'door', 'trim', 'roof'];
// Compact shared pool from lib.materials covering all 4 briefs (light/private/modern/classic).
export const MATERIALS = [
 'plaster', 'concrete', 'slats', 'metal', 'cassette', 'panel_grid',
 'stone', 'ashlar', 'brick', 'wood', 'siding',
];
export const ROOF_RISES = {flat: 0.4, shed: 1.15, hip: 1.9, gable: 2.6};
export const COMPOSITIONS = ['balanced', 'open', 'quiet'];
export const RHYTHMS = ['paired', 'regular'];
export const PROFILES = ['wide', 'tall', 'narrow', 'band'];
export const ORDERS = ['observe', 'entry', 'gable'];
export const OP_TYPES = ['shift', 'split', 'remove'];
export const SHIFT_DX = [-0.4, 0.4];
export const BANNED_DECOR = [...BANNED_CUTS];
export const VALID_DECOR = catalog21
 .map(([id]) => id)
 .filter(id => !BANNED_CUTS.includes(id))
 .sort((a, b) => a - b);

const STYLE_IDS = new Set(profiles21.map(p => p.id));
const MATERIAL_SET = new Set(MATERIALS);
const VALID_DECOR_SET = new Set(VALID_DECOR);
const BAND_ROLE_SET = new Set(BAND_ROLES);
const FINISH_SET = new Set(['plain', 'base', 'entry', 'wings']);
const ROOF_SET = new Set(Object.keys(ROOF_RISES));
const COMPOSITION_SET = new Set(COMPOSITIONS);
const RHYTHM_SET = new Set(RHYTHMS);
const PROFILE_SET = new Set(PROFILES);
const ORDER_SET = new Set(ORDERS);
const OP_SET = new Set(OP_TYPES);
const DX_SET = new Set(SHIFT_DX);

for (const mat of MATERIALS) {
 if (!Object.hasOwn(lib.materials, mat)) throw new Error(`Material missing in lib: ${mat}`);
}

const isPlain = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const snapGrid = x => Math.round(x / GRID_STEP) * GRID_STEP;
const isOnGrid = x => Math.abs(x / GRID_STEP - Math.round(x / GRID_STEP)) <= 1e-6;
const overlap = (a, b, c, d) => Math.max(0, Math.min(b, d) - Math.max(a, c));
const floorOf = (o, level) => 1 + Math.floor((o.b + EPS) / level);
const sortWindows = list => list.sort((a, b) => a.u - b.u || a.b - b.b || a.width - b.width);

function exactKeys(obj, expected, label) {
 if (!isPlain(obj)) throw new Error(`${label} must be an object`);
 const keys = Object.keys(obj);
 if (keys.length !== expected.length || !expected.every(k => Object.hasOwn(obj, k))) {
  throw new Error(`${label} must have exact keys: ${expected.join(', ')}`);
 }
}

function isOutsideBar(input) {
 return input.plan !== 'bar'
  || (Array.isArray(input.points) && input.points.length !== 4)
  || Boolean(input.bay) || Boolean(input.recess);
}

function hasWings(input) {
 return Array.isArray(input.wings) && input.wings.length > 0;
}

function allowedRoofs() {
 return ['flat', 'shed', 'gable', 'hip'];
}

function allowedFinishes(input) {
 return hasWings(input) ? ['plain', 'base', 'entry', 'wings'] : ['plain', 'base', 'entry'];
}

function allowedOrders(roof) {
 return roof === 'gable' ? ORDERS : ['observe', 'entry'];
}

function wallMetrics(house) {
 const c = house?.project?.input;
 if (!isPlain(c) || !Number.isFinite(c.width) || !Number.isFinite(c.depth)
  || !Number.isFinite(c.level) || !Number.isInteger(c.floors) || c.floors < 1) {
  throw new Error('Invalid house.project.input geometry');
 }
 const lengths = Array.isArray(c.points) && c.points.length >= 4
  ? c.points.map((a, i) => {
   const b = c.points[(i + 1) % c.points.length];
   return Math.hypot((b[0] - a[0]) * c.width, (b[1] - a[1]) * c.depth);
  })
  : [c.width, c.depth, c.width, c.depth];
 return {lengths, eave: c.level * c.floors};
}

function validateBandOverlap(bands) {
 for (let i = 0; i < bands.length; i++) {
  const a = bands[i];
  for (let j = 0; j < i; j++) {
   const b = bands[j];
   if (a.wall !== b.wall) continue;
   if (overlap(a.from, a.to, b.from, b.to) >= OVERLAP_EPS
    && overlap(a.bottom, a.top, b.bottom, b.top) >= OVERLAP_EPS) {
    throw new Error(`Bands ${j + 1} and ${i + 1} overlap on wall ${a.wall}`);
   }
  }
 }
}

function validateBandGeometry(band, i, metrics, context) {
 const nums = [band.from, band.to, band.bottom, band.top];
 if (!nums.every(Number.isFinite) || band.from < 0 || band.from >= band.to || band.bottom < 0 || band.bottom >= band.top) {
  throw new Error(`Invalid bounds in bands[${i}]`);
 }
 if (!nums.every(isOnGrid)) {
  throw new Error(`bands[${i}] coordinates must lie on ${GRID_STEP.toFixed(2)}m grid`);
 }
 if (band.to - band.from < MIN_BAND_W - OVERLAP_EPS || band.top - band.bottom < MIN_BAND_H - OVERLAP_EPS) {
  throw new Error(`bands[${i}] must be at least ${MIN_BAND_W.toFixed(2)}x${MIN_BAND_H.toFixed(2)}m`);
 }
 if (!metrics) return;
 if (band.wall >= metrics.lengths.length) throw new Error(`bands[${i}].wall out of range`);
 if (band.to > metrics.lengths[band.wall] + OVERLAP_EPS || band.top > metrics.eave + OVERLAP_EPS) {
  throw new Error(`bands[${i}] exceeds wall bounds`);
 }
 // finish='base' adds a full-width preset band [0..level] on every wall (finishes.mjs:41).
 if (context?.finish === 'base' && band.bottom < context.level - OVERLAP_EPS) {
  throw new Error(`bands[${i}] overlaps finish="base" preset below ${context.level}m`);
 }
 // finish='entry' reserves a vertical band around the entry door on wall 0 (finishes.mjs:39).
 if (context?.finish === 'entry' && band.wall === 0) {
  throw new Error(`bands[${i}] is forbidden on wall 0 with finish="entry"`);
 }
}

function validateBands(bands, metrics, context) {
 if (!Array.isArray(bands) || bands.length > MAX_BANDS) {
  throw new Error(`bands must be an array of 0..${MAX_BANDS} items`);
 }
 for (const [i, band] of bands.entries()) {
  exactKeys(band, BAND_FIELDS, `bands[${i}]`);
  if (!Number.isInteger(band.wall) || band.wall < 0) {
   throw new Error(`bands[${i}].wall must be an integer >= 0`);
  }
  if (!BAND_ROLE_SET.has(band.role)) throw new Error(`Invalid bands[${i}].role: ${String(band.role)}`);
  if (!MATERIAL_SET.has(band.material)) throw new Error(`Invalid bands[${i}].material: ${String(band.material)}`);
  validateBandGeometry(band, i, metrics, context);
 }
 validateBandOverlap(bands);
}

function validateDecor(decor) {
 if (!Array.isArray(decor) || decor.length > MAX_DECOR) {
  throw new Error(`decor must be an array of 0..${MAX_DECOR} integer codes`);
 }
 if (new Set(decor).size !== decor.length) throw new Error('decor must not contain duplicates');
 for (const code of decor) {
  if (!Number.isInteger(code) || !VALID_DECOR_SET.has(code)) {
   throw new Error(`Disallowed or unknown decor code: ${String(code)}`);
  }
 }
}

function validateOps(ops) {
 if (!Array.isArray(ops) || ops.length > MAX_OPS) {
  throw new Error(`ops must be an array of 0..${MAX_OPS} items`);
 }
 for (const [i, op] of ops.entries()) {
  const isShift = op?.op === 'shift';
  const expected = isShift
   ? ['room', 'floor', 'wall', 'ordinal', 'op', 'dx']
   : ['room', 'floor', 'wall', 'ordinal', 'op'];
  exactKeys(op, expected, `ops[${i}]`);
  if (typeof op.room !== 'string' || !op.room) throw new Error(`ops[${i}].room must be non-empty string`);
  if (!Number.isInteger(op.floor) || op.floor < 1) throw new Error(`ops[${i}].floor must be integer >= 1`);
  if (!Number.isInteger(op.wall) || op.wall < 0) throw new Error(`ops[${i}].wall must be integer >= 0`);
  if (!Number.isInteger(op.ordinal) || op.ordinal < 0) throw new Error(`ops[${i}].ordinal must be integer >= 0`);
  if (!OP_SET.has(op.op)) throw new Error(`Invalid ops[${i}].op: ${String(op.op)}`);
  if (isShift && !DX_SET.has(op.dx)) throw new Error(`ops[${i}].dx must be -0.4 or 0.4`);
 }
}

function validateProgram(p, house) {
 exactKeys(p, DSL_FIELDS, 'program');
 if (!Number.isInteger(p.style) || !STYLE_IDS.has(p.style)) {
  throw new Error(`style must be an integer 1..24, got ${String(p.style)}`);
 }
 if (!ROOF_SET.has(p.roof)) throw new Error(`Invalid roof: ${String(p.roof)}`);
 if (!MATERIAL_SET.has(p.material)) throw new Error(`Invalid material: ${String(p.material)}`);
 if (!MATERIAL_SET.has(p.secondary)) throw new Error(`Invalid secondary: ${String(p.secondary)}`);
 if (!FINISH_SET.has(p.finish)) throw new Error(`Invalid finish: ${String(p.finish)}`);
 if (!COMPOSITION_SET.has(p.composition)) throw new Error(`Invalid composition: ${String(p.composition)}`);
 if (!RHYTHM_SET.has(p.rhythm)) throw new Error(`Invalid rhythm: ${String(p.rhythm)}`);
 if (!PROFILE_SET.has(p.profile)) throw new Error(`Invalid profile: ${String(p.profile)}`);
 if (!ORDER_SET.has(p.order)) throw new Error(`Invalid order: ${String(p.order)}`);
 validateDecor(p.decor);
 validateOps(p.ops);
 if (!house) {
  validateBands(p.bands, null);
  return null;
 }
 const input = house.project?.input;
 const metrics = wallMetrics(house);
 if (!allowedRoofs().includes(p.roof)) {
  throw new Error(`Roof "${p.roof}" is not allowed for this house outline`);
 }
 if (!allowedFinishes(input).includes(p.finish)) {
  throw new Error(`Finish "${p.finish}" requires house wings geometry`);
 }
 if (!allowedOrders(p.roof).includes(p.order)) {
  throw new Error(`Order "${p.order}" requires roof="gable"`);
 }
 validateBands(p.bands, metrics, {finish: p.finish, level: input.level});
 return metrics;
}

export function expand(house, p) {
 validateProgram(p, house);
 const input = house.project.input;
 const form = p.roof === 'hip' && isOutsideBar(input) ? 'compound' : null;
 return {
  style: {id: p.style, variant: null},
  profile: p.profile,
  material: p.material,
  secondary: p.secondary,
  finish: p.finish,
  bands: structuredClone(p.bands),
  roof: {type: p.roof, form, rise: ROOF_RISES[p.roof], ridgeAt: 0.5},
  decor: {
   items: [...p.decor],
   required: [],
   forbid: [...BANNED_DECOR],
   density: 4,
   families: {},
   overrides: {},
  },
  composition: p.composition,
  rhythm: p.rhythm,
  order: p.order,
  ops: structuredClone(p.ops),
 };
}

export function patch(parent, changes) {
 validateProgram(parent, null);
 if (!isPlain(changes)) throw new Error('changes must be an object');
 const keys = Object.keys(changes);
 if (keys.length < 1 || keys.length > MAX_PATCH_FIELDS) {
  throw new Error(`patch must change 1..${MAX_PATCH_FIELDS} fields, got ${keys.length}`);
 }
 for (const key of keys) {
  if (!DSL_FIELDS.includes(key)) throw new Error(`Unknown DSL field: ${key}`);
 }
 const next = structuredClone(parent);
 for (const key of keys) next[key] = structuredClone(changes[key]);
 validateProgram(next, null);
 return next;
}

function makeRng(seedText) {
 const digest = createHash('sha256').update(seedText).digest();
 let state = digest.readUInt32LE(0);
 return () => {
  state = (state + 0x6d2b79f5) >>> 0;
  let t = Math.imul(state ^ (state >>> 15), 1 | state);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
 };
}

const randInt = (rng, max) => Math.floor(rng() * max);
const pickOne = (rng, items) => items[randInt(rng, items.length)];

function sampleDecor(rng) {
 const count = randInt(rng, MAX_DECOR + 1);
 const pool = VALID_DECOR.slice();
 for (let i = 0; i < count; i++) {
  const j = i + randInt(rng, pool.length - i);
  [pool[i], pool[j]] = [pool[j], pool[i]];
 }
 return pool.slice(0, count).sort((a, b) => a - b);
}

function sampleInterval(rng, limit, minSpan) {
 const steps = Math.floor((limit + OVERLAP_EPS) / GRID_STEP);
 const minSteps = Math.max(1, Math.ceil((minSpan - OVERLAP_EPS) / GRID_STEP));
 if (steps < minSteps) return null;
 const lo = randInt(rng, steps - minSteps + 1);
 const hi = lo + minSteps + randInt(rng, steps - lo - minSteps + 1);
 return [roundMeters(lo * GRID_STEP), roundMeters(hi * GRID_STEP)];
}

function bandsOverlap(a, b) {
 return a.wall === b.wall
  && overlap(a.from, a.to, b.from, b.to) >= OVERLAP_EPS
  && overlap(a.bottom, a.top, b.bottom, b.top) >= OVERLAP_EPS;
}

function sampleRange(rng, loBound, hiBound, minSpan) {
 const interval = sampleInterval(rng, hiBound - loBound, minSpan);
 if (!interval) return null;
 return [roundMeters(loBound + interval[0]), roundMeters(loBound + interval[1])];
}

function sampleBands(rng, metrics, finish, level) {
 const count = randInt(rng, MAX_BANDS + 1);
 const yMin = finish === 'base' ? level : 0;
 if (metrics.eave - yMin < MIN_BAND_H - OVERLAP_EPS) return [];
 const wallPool = metrics.lengths.map((_, i) => i)
  .filter(i => !(finish === 'entry' && i === 0) && metrics.lengths[i] >= MIN_BAND_W - OVERLAP_EPS);
 if (!wallPool.length) return [];
 const bands = [];
 for (let i = 0; i < count; i++) {
  for (let attempt = 0; attempt < BAND_PLACE_ATTEMPTS; attempt++) {
   const wall = pickOne(rng, wallPool);
   const hSpan = sampleInterval(rng, metrics.lengths[wall], MIN_BAND_W);
   const vSpan = sampleRange(rng, yMin, metrics.eave, MIN_BAND_H);
   if (!hSpan || !vSpan) continue;
   const band = {
    wall, from: hSpan[0], to: hSpan[1], bottom: vSpan[0], top: vSpan[1],
    role: pickOne(rng, BAND_ROLES), material: pickOne(rng, MATERIALS),
   };
   if (!bands.some(prev => bandsOverlap(prev, band))) {
    bands.push(band);
    break;
   }
  }
 }
 return bands;
}

function cloneGraphState(graph, house) {
 if (!isPlain(graph) || !Array.isArray(graph.rooms)) {
  throw new Error('graph must have a rooms array');
 }
 const slots = [];
 const roomCounts = new Map();
 for (const room of graph.rooms) {
  let count = roomCounts.get(room.id) ?? 0;
  for (const wall of room.walls) {
   const windows = sortWindows(wall.windows.map(w => ({u: w.u, width: w.width, b: w.b, t: w.t})));
   count += windows.length;
   slots.push({room: room.id, floor: room.floor, wall: wall.wall, from: wall.from, to: wall.to, windows});
  }
  roomCounts.set(room.id, count);
 }
 return {slots, roomCounts, doors: house.doors ?? [], level: house.project.input.level};
}

function fitsSlot(slot, state, win, skip) {
 if (win.u - win.width / 2 < slot.from + EDGE_MARGIN - EPS
  || win.u + win.width / 2 > slot.to - EDGE_MARGIN + EPS) return false;
 for (const door of state.doors[slot.wall] ?? []) {
  if (floorOf(door, state.level) !== slot.floor) continue;
  if (Math.abs(door.u - win.u) < (door.width + win.width) / 2 + MIN_GAP - EPS) return false;
 }
 for (const other of state.slots) {
  if (other.wall !== slot.wall || other.floor !== slot.floor) continue;
  for (const w of other.windows) {
   if (w === skip) continue;
   if (Math.abs(w.u - win.u) < (w.width + win.width) / 2 + MIN_GAP - EPS) return false;
  }
 }
 return true;
}

function splitPair(slot, win) {
 const span = win.width + SPLIT_GAP;
 if (2 * win.width + 0.9 > slot.to - slot.from + EPS) return null;
 const left = snapGrid((slot.from + slot.to - span - win.width) / 2) + win.width / 2;
 return [left, left + span].map(u => ({...win, u: roundMeters(u)}));
}

function eligibleByType(state) {
 const buckets = {shift: [], split: [], remove: []};
 for (const slot of state.slots) {
  const count = state.roomCounts.get(slot.room) ?? 0;
  for (const [ordinal, win] of slot.windows.entries()) {
   const target = {slot, ordinal, win};
   if (count >= 2) buckets.remove.push(target);
   const pair = splitPair(slot, win);
   if (pair && pair.every(w => fitsSlot(slot, state, w, win))) buckets.split.push({...target, pair});
   const dxs = SHIFT_DX.filter(dx => fitsSlot(slot, state, {...win, u: roundMeters(win.u + dx)}, win));
   if (dxs.length) buckets.shift.push({...target, dxs});
  }
 }
 return buckets;
}

function applyStateOp(state, opType, chosen, rng) {
 const {slot, ordinal, win} = chosen;
 const base = {room: slot.room, floor: slot.floor, wall: slot.wall, ordinal, op: opType};
 if (opType === 'remove') {
  slot.windows.splice(ordinal, 1);
  sortWindows(slot.windows);
  state.roomCounts.set(slot.room, state.roomCounts.get(slot.room) - 1);
  return base;
 }
 if (opType === 'split') {
  slot.windows.splice(ordinal, 1, ...chosen.pair);
  sortWindows(slot.windows);
  state.roomCounts.set(slot.room, state.roomCounts.get(slot.room) + 1);
  return base;
 }
 const dx = pickOne(rng, chosen.dxs);
 slot.windows[ordinal] = {...win, u: roundMeters(win.u + dx)};
 sortWindows(slot.windows);
 return {...base, dx};
}

function sampleOps(rng, graph, house) {
 const targetCount = randInt(rng, MAX_OPS + 1);
 const state = cloneGraphState(graph, house);
 const ops = [];
 for (let i = 0; i < targetCount; i++) {
  const buckets = eligibleByType(state);
  const availableTypes = OP_TYPES.filter(type => buckets[type].length > 0);
  if (!availableTypes.length) break;
  const opType = pickOne(rng, availableTypes);
  const chosen = pickOne(rng, buckets[opType]);
  ops.push(applyStateOp(state, opType, chosen, rng));
 }
 return ops;
}

export function randomPrograms(house, graph, seed) {
 const metrics = wallMetrics(house);
 const input = house.project.input;
 const roofs = allowedRoofs();
 const finishes = allowedFinishes(input);
 const rng = makeRng(`gf861-v2-rand/${house.id}/${String(seed)}`);
 const list = [];
 for (let i = 0; i < PORTFOLIO_SAMPLE_SIZE; i++) {
  const roof = pickOne(rng, roofs);
  const finish = pickOne(rng, finishes);
  const p = {
   style: 1 + randInt(rng, profiles21.length),
   roof,
   material: pickOne(rng, MATERIALS),
   secondary: pickOne(rng, MATERIALS),
   finish,
   bands: sampleBands(rng, metrics, finish, input.level),
   decor: sampleDecor(rng),
   composition: pickOne(rng, COMPOSITIONS),
   rhythm: pickOne(rng, RHYTHMS),
   profile: pickOne(rng, PROFILES),
   order: pickOne(rng, allowedOrders(roof)),
   ops: sampleOps(rng, graph, house),
  };
  validateProgram(p, house);
  list.push(p);
 }
 return list;
}

export function describe(house) {
 const input = house.project.input;
 const {lengths, eave} = wallMetrics(house);
 const roofs = allowedRoofs();
 const finishes = allowedFinishes(input);
 const wallSpec = lengths.map((l, i) => `${i}:${l.toFixed(2)}m`).join(' ');
 const hipNote = isOutsideBar(input) ? ' (hip->compound)' : '';
 const orderNote = 'observe|entry|gable (gable requires roof=gable)';
 return [
  `House ${house.id} (${house.outline}, ${input.floors}F, eave=${eave.toFixed(2)}m, walls ${wallSpec}).`,
  `Return JSON with EXACTLY 12 keys: ${DSL_FIELDS.join(', ')}.`,
  `style: int 1..${profiles21.length}.`,
  `roof: ${roofs.join('|')}${hipNote}.`,
  `material, secondary: ${MATERIALS.join('|')}.`,
  `finish: ${finishes.join('|')}.`,
  `bands: 0..${MAX_BANDS} non-overlapping {${BAND_FIELDS.join(',')}}, role=${BAND_ROLES.join('|')}, ${GRID_STEP.toFixed(2)}m grid, min ${MIN_BAND_W.toFixed(2)}x${MIN_BAND_H.toFixed(2)}m, 0<=from<to<=wallLen, 0<=bottom<top<=eave; finish=base reserves 0..${input.level.toFixed(2)}m on all walls; finish=entry forbids wall 0.`,
  `decor: 0..${MAX_DECOR} unique ints from 1..183 except ${BANNED_DECOR.join(',')}.`,
  `composition: ${COMPOSITIONS.join('|')}.`,
  `rhythm: ${RHYTHMS.join('|')}.`,
  `profile: ${PROFILES.join('|')}.`,
  `order: ${orderNote}.`,
  `ops: 0..${MAX_OPS} items {room,floor,wall,ordinal,op:"shift"|"split"|"remove",dx?:-0.4|0.4}; dx required iff shift; keep >=0.15m margin, >=0.45m gap to windows/doors, never remove last room window.`,
 ].join('\n');
}
