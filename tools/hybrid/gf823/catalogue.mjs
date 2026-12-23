import {findRoom, roundMeters} from '../gf5/geometry.mjs';
import {screen} from '../gf810/menu.mjs';

const DELTA = 0.1;
const WIDTH_EPS = 1e-7;

export function expand(project, changes) {
 const next = structuredClone(project);
 const fixed = next.input?.fixed;
 if (!Array.isArray(fixed)) throw new Error('Нет данных проёмов');
 const seen = new Set();
 for (const [wall, index] of changes) {
  const key = `${wall}:${index}`;
  if (seen.has(key)) continue;
  seen.add(key);
  const o = fixed[wall]?.[index];
  if (!o || o.kind !== 'window') {
   throw new Error(`Проём [${wall}, ${index}] не является окном`);
  }
  o.width = roundMeters(o.width + DELTA);
 }
 return next;
}

function buildGroups(project) {
 const {fixed, rooms, level} = project.input;
 if (!Array.isArray(fixed) || !Array.isArray(rooms)) {
  throw new Error('Нет данных окон или комнат');
 }
 const mandatory = [];
 const aux = [];

 for (let wall = 0; wall < fixed.length; wall++) {
  const clusters = [];
  for (let index = 0; index < fixed[wall].length; index++) {
   const o = fixed[wall][index];
   if (o.kind !== 'window') continue;
   const room = findRoom(rooms, level, wall, o);
   const entry = {wall, index, living: room.use === 'living'};
   const group = clusters.find(g => Math.abs(g.width - o.width) <= WIDTH_EPS);
   if (group) group.items.push(entry);
   else clusters.push({width: roundMeters(o.width), items: [entry]});
  }
  for (const g of clusters) {
   if (g.items.some(x => x.living)) mandatory.push(g);
   else aux.push(g);
  }
 }
 return {mandatory, aux};
}

function compareChanges(a, b) {
 if (a.extra !== b.extra) return a.extra - b.extra;
 return a.order - b.order;
}

export function catalogue(project, h) {
 const {mandatory, aux} = buildGroups(project);
 if (!mandatory.length) throw new Error('В доме нет окон гостиных');
 if (aux.length >= 31) throw new Error('Слишком много вспомогательных групп для полного перебора');
 const total = 1 << aux.length;
 const blocked = {};
 const variants = [];
 const baseChanges = mandatory.flatMap(g => g.items);

 for (let mask = 0; mask < total; mask++) {
  const picked = [...baseChanges];
  for (let bit = 0; bit < aux.length; bit++) {
   if (mask & (1 << bit)) picked.push(...aux[bit].items);
  }
  picked.sort((a, b) => a.wall - b.wall || a.index - b.index);
  const changes = picked.map(x => [x.wall, x.index]);
  const extra = picked.filter(x => !x.living).length;
  const candidate = expand(project, changes);
  const issues = screen(h, candidate);
  if (issues.length) {
   const reason = [...new Set(issues.map(x => x.rule))].join('; ');
   blocked[reason] = (blocked[reason] ?? 0) + 1;
  } else {
   variants.push({changes, extra, order: mask});
  }
 }

 variants.sort(compareChanges);
 return {
  total,
  blocked,
  variants: variants.map(({changes, extra}) => ({changes, extra})),
 };
}
