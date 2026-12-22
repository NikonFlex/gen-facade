const eps = 1e-7;

export const roundMeters = x => Math.round(x * 1e9) / 1e9;

export const windowRole = use => (use === 'living' || use === 'bath' ? use : 'standard');

export function isExpectedError(error) {
 if (!error || typeof error !== 'object') return false;
 const name = error.constructor?.name;
 return error.constructor === Error || error.name === 'Constraint' || name === 'Constraint';
}

export function streetWalls(input) {
 const streets = input?.plot?.streets;
 if (streets && typeof streets === 'object') {
  return new Set(Object.values(streets).flat());
 }
 if (Array.isArray(input?.roles)) {
  return new Set(input.roles.flatMap((role, i) => (role === 'street' ? [i] : [])));
 }
 throw new TypeError('Вход требует plot.streets или roles');
}

export function findRoom(rooms, level, wallIndex, opening) {
 const floor = 1 + Math.floor((opening.b + 1e-6) / level);
 const left = opening.u - opening.width / 2;
 const right = opening.u + opening.width / 2;
 const found = rooms.filter(
  z => z.wall === wallIndex && z.floor === floor && left >= z.from - eps && right <= z.to + eps,
 );
 if (found.length !== 1) throw Error('Нарушена граница комнаты');
 return found[0];
}

export function livingMinLux(lux, plan) {
 const ids = plan.floors.flatMap(f => f.rooms.filter(r => r.use === 'living').map(r => r.id));
 if (!ids.length) throw new TypeError('В плане нет гостиной');
 const values = ids.map(id => lux[id]);
 if (!values.every(Number.isFinite)) throw new TypeError('Нет освещённости гостиной');
 return Math.min(...values);
}

export function assertFiniteNumbers(value, path = 'result') {
 if (typeof value === 'number') {
  if (!Number.isFinite(value)) throw new TypeError(`Неконечное число: ${path}`);
  return;
 }
 if (!value || typeof value !== 'object') return;
 for (const [k, v] of Object.entries(value)) assertFiniteNumbers(v, `${path}.${k}`);
}
