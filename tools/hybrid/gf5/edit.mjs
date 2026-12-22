import {findRoom, roundMeters, streetWalls, windowRole} from './geometry.mjs';

function validateInput(project, action) {
 const input = project?.input;
 if (!Array.isArray(input?.fixed) || !input.fixed.length) {
  throw new TypeError('Вход требует непустой project.input.fixed');
 }
 if (!Array.isArray(input.rooms) || !Number.isFinite(input.level) || input.level <= 0) {
  throw new TypeError('Вход требует rooms и положительный level');
 }
 if (!action || !['living', 'standard', 'shift'].every(k => Number.isFinite(action[k]))) {
  throw new TypeError('Действие должно содержать конечные living, standard, shift');
 }
}

function editOpening(opening, role, isStreet, delta) {
 if (opening.kind !== 'window' || role === 'bath') return {...opening};
 const dWidth = role === 'living' ? delta.living : delta.standard;
 const dShift = role === 'standard' && isStreet ? delta.shift : 0;
 const width = roundMeters(opening.width + dWidth);
 const u = roundMeters(opening.u + dShift);
 if (!(width > 0)) throw Error('Неположительная ширина окна');
 return {...opening, width, u};
}

export function apply(project, action) {
 validateInput(project, action);
 const next = structuredClone(project);
 const {fixed, rooms, level} = next.input;
 const streets = streetWalls(next.input);
 const delta = {
  living: action.living / 100,
  standard: action.standard / 100,
  shift: action.shift / 100,
 };
 next.input.fixed = fixed.map((row, wallIndex) => {
  if (!Array.isArray(row)) throw new TypeError(`Стена fixed[${wallIndex}] не является массивом`);
  const isStreet = streets.has(wallIndex);
  return row.map(opening => {
   if (opening.kind !== 'window') return {...opening};
   const room = findRoom(rooms, level, wallIndex, opening);
   return editOpening(opening, windowRole(room.use), isStreet, delta);
  });
 });
 return next;
}
