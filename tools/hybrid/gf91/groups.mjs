import {findRoom} from '../gf5/geometry.mjs';
import {isRefusalError} from '../gf6/engine.mjs';
import {
 checkCandidate,
 projectFor as gf9ProjectFor,
 trial as gf9Trial,
} from '../gf9/engine.mjs';

const GROUP_SCOPES = new Set([2, 3]);
const BASE_SCOPES = new Set([0, 1]);

export function livingWalls(state) {
 const {fixed, rooms, level} = state.ctx.project.input;
 const areas = new Map();
 fixed.forEach((xs, i) => {
  let area = 0;
  for (const o of xs) {
   if (o.kind !== 'window') continue;
   if (findRoom(rooms, level, i, o).use !== 'living') continue;
   area += o.width * (o.t - o.b);
  }
  if (area > 0) areas.set(i, area);
 });
 return [...areas.entries()]
  .sort((a, b) => b[1] - a[1] || a[0] - b[0])
  .map(([i]) => i);
}

function checkScope(action) {
 if (!action || typeof action !== 'object') {
  throw new TypeError('action должен быть объектом');
 }
 const {scope, dw, up} = action;
 if (!BASE_SCOPES.has(scope) && !GROUP_SCOPES.has(scope)) {
  throw new TypeError(`Недопустимый scope: ${String(scope)}`);
 }
 if (GROUP_SCOPES.has(scope) && dw === 0 && up === 0) {
  throw new TypeError('Для scope=2 и scope=3 запрещена нулевая геометрия');
 }
 return scope;
}

export function projectFor(state, action) {
 const scope = checkScope(action);
 if (BASE_SCOPES.has(scope)) return gf9ProjectFor(state, action);
 const next = gf9ProjectFor(state, {...action, scope: 0});
 const walls = livingWalls(state);
 if (!walls.length) throw new TypeError('В плане нет окон гостиной');
 const target = scope === 2 || walls.length === 1 ? walls[0] : walls[1];
 const baseFixed = state.ctx.project.input.fixed;
 for (let i = 0; i < baseFixed.length; i++) {
  if (i !== target) next.input.fixed[i] = structuredClone(baseFixed[i]);
 }
 return next;
}

export function trial(state, action) {
 const scope = checkScope(action);
 if (BASE_SCOPES.has(scope)) return gf9Trial(state, action);
 const project = projectFor(state, action);
 try {
  return checkCandidate(state, project, action);
 } catch (error) {
  if (!isRefusalError(error)) throw error;
  return {ok: false, reason: error.message};
 }
}
