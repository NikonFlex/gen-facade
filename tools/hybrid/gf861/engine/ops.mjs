import {findRoom, roundMeters} from '../../gf5/geometry.mjs';
import {RefusalError} from './codes.mjs';

const EPS = 1e-7;
const MIN_GAP = 0.45;
const EDGE_MARGIN = 0.15;
const ALLOWED_OPS = new Set(['split', 'remove', 'shift']);
const ALLOWED_DX = new Set([-0.4, 0.4]);

const isWin = o => o.kind === 'window';
const gridSnap = x => Math.round(x * 20) / 20;
const floorOf = (o, level) => 1 + Math.floor((o.b + EPS) / level);

function resolveRoomSafe(input, wall, opening) {
 try {
  return findRoom(input.rooms, input.level, wall, opening);
 } catch {
  throw new RefusalError('ROOM_BOUNDARY', `Окно на стене ${wall} нарушает границу комнаты`);
 }
}

function windowEntries(fixed, input) {
 const out = [];
 fixed.forEach((row, wall) => {
  row.forEach((o, index) => {
   if (!isWin(o)) return;
   const zone = resolveRoomSafe(input, wall, o);
   out.push({o, wall, index, floor: zone.floor, zone});
  });
 });
 return out;
}

function validateOp(op) {
 if (!op || typeof op !== 'object' || Array.isArray(op)) {
  throw new RefusalError('INVALID_OP', 'Оператор окна должен быть объектом');
 }
 if (typeof op.room !== 'string' || !op.room) {
  throw new RefusalError('INVALID_OP', 'op.room должен быть строковым id комнаты');
 }
 if (!Number.isInteger(op.floor) || op.floor < 1) {
  throw new RefusalError('INVALID_OP', 'op.floor должен быть целым >= 1');
 }
 if (!Number.isInteger(op.wall) || op.wall < 0) {
  throw new RefusalError('INVALID_OP', 'op.wall должен быть целым >= 0');
 }
 if (!Number.isInteger(op.ordinal) || op.ordinal < 0) {
  throw new RefusalError('INVALID_OP', 'op.ordinal должен быть целым >= 0');
 }
 if (!ALLOWED_OPS.has(op.op)) {
  throw new RefusalError('INVALID_OP', `Неизвестный оператор: ${String(op.op)}`);
 }
 if (op.op === 'shift' && !ALLOWED_DX.has(op.dx)) {
  throw new RefusalError('INVALID_OP', `Для shift допустим dx=-0.4 или 0.4, получено: ${String(op.dx)}`);
 }
}

function selectTarget(fixed, input, op) {
 const entries = windowEntries(fixed, input);
 const group = entries
  .filter(e => e.zone.id === op.room && e.floor === op.floor && e.wall === op.wall)
  .sort((a, b) => a.o.u - b.o.u || a.o.b - b.o.b || a.o.width - b.o.width);
 if (op.ordinal >= group.length) {
  throw new RefusalError(
   'OP_TARGET_MISSING',
   `Не найдено окно (${op.room}, этаж ${op.floor}, стена ${op.wall}, ordinal=${op.ordinal})`,
  );
 }
 return {target: group[op.ordinal], roomCount: entries.filter(e => e.zone.id === op.room).length};
}

function checkWallSpacing(row, level, zone, win) {
 if (win.u - win.width / 2 < zone.from + EDGE_MARGIN - EPS || win.u + win.width / 2 > zone.to - EDGE_MARGIN + EPS) {
  throw new RefusalError('OP_GEOMETRY_CONFLICT', `Окно выходит за допустимый отступ комнаты ${zone.id}`);
 }
 const f = floorOf(win, level);
 for (const other of row) {
  if (other === win || floorOf(other, level) !== f) continue;
  if (Math.abs(other.u - win.u) < (other.width + win.width) / 2 + MIN_GAP - EPS) {
   throw new RefusalError('OP_GEOMETRY_CONFLICT', `Недостаточный простенок (< ${MIN_GAP} м) в комнате ${zone.id}`);
  }
 }
}

function applyRemove(row, target) {
 if (target.roomCount < 2) {
  throw new RefusalError('OP_GEOMETRY_CONFLICT', `Нельзя удалить последнее окно комнаты ${target.zone.id}`);
 }
 row.splice(target.index, 1);
}

function applyShift(row, input, target, dx) {
 const {o, index, zone, wall} = target;
 const moved = {...o, u: roundMeters(o.u + dx)};
 const zoneAfter = resolveRoomSafe(input, wall, moved);
 if (zoneAfter.id !== zone.id) {
  throw new RefusalError('OP_GEOMETRY_CONFLICT', `Сдвиг окна выводит его за пределы комнаты ${zone.id}`);
 }
 row[index] = moved;
 checkWallSpacing(row, input.level, zone, moved);
}

function applySplit(row, input, target) {
 const {o, index, zone} = target;
 const span = o.width + 0.6;
 if (2 * o.width + 0.9 > zone.to - zone.from + EPS) {
  throw new RefusalError('OP_GEOMETRY_CONFLICT', `Недостаточно ширины стены для split в комнате ${zone.id}`);
 }
 const left = gridSnap((zone.from + zone.to - span - o.width) / 2) + o.width / 2;
 const pair = [left, left + span].map(u => ({...o, u: roundMeters(u)}));
 row.splice(index, 1, ...pair);
 for (const win of pair) checkWallSpacing(row, input.level, zone, win);
}

function applyOne(fixed, input, op) {
 validateOp(op);
 if (op.wall >= fixed.length) {
  throw new RefusalError('OP_TARGET_MISSING', `Стены ${op.wall} не существует`);
 }
 const {target, roomCount} = selectTarget(fixed, input, op);
 const row = fixed[target.wall];
 const ctx = {...target, roomCount};
 if (op.op === 'remove') return applyRemove(row, ctx);
 if (op.op === 'shift') return applyShift(row, input, ctx, op.dx);
 return applySplit(row, input, ctx);
}

export function applyOps(fixed, input, ops) {
 const next = structuredClone(fixed);
 for (const op of ops) applyOne(next, input, op);
 return next;
}

export function levelWindows(fixed, level) {
 const base = o => Math.floor((o.b + EPS) / level) * level;
 const copy = structuredClone(fixed);
 const windows = copy.flat().filter(isWin);
 const top = Math.max(2.4, ...windows.map(o => o.t - base(o)));
 for (const o of windows) o.t = gridSnap(base(o) + top);
 return copy;
}

export function flattenWindows(fixed, input) {
 return windowEntries(fixed, input).map(({o, wall, floor, zone}) => ({
  room: zone.id,
  floor,
  wall,
  u: o.u,
  width: o.width,
  b: o.b,
  t: o.t,
 }));
}
