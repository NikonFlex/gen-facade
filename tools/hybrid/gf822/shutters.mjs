import {isDeepStrictEqual as same} from 'node:util';
import {facts} from '../gf819/surface.mjs';
import {composition, projection} from '../gf820/scan.mjs';
import {why} from '../gf820/why.mjs';

const EPS = 1e-6;
const SHUTTER_CODES = [45, 47];
const AREA_CAP = 0.25;

const sorted = parts => parts.map(p => JSON.stringify(p)).sort();

function shutterWindows(nodes, h, wall) {
 return nodes
  .filter(n =>
   h.decor.parts.some(p => p.wall === wall && p.opening === n.index && SHUTTER_CODES.includes(p.id)),
  )
  .map(n => n.index);
}

function coveragePercent(selected, nodes) {
 return nodes.length ? (100 * selected.length) / nodes.length : 0;
}

export function checkShutters(state, mid, h, opt) {
 const {wall, nodes} = state;
 const code = opt?.code ?? 0;
 const midArea = facts(mid).area;

 if (code === 0) {
  const selected = shutterWindows(nodes, h, wall);
  const existing = h.decor.parts.filter(p => p.wall === wall && SHUTTER_CODES.includes(p.id));
  const area = existing.length ? projection(existing) / midArea : 0;
  return {ok: true, shutters: coveragePercent(selected, nodes), selected, area};
 }

 const fail = reason => ({ok: false, reason});
 const parts = h.decor.parts.filter(p => p.id === code);
 if (!parts.length) {
  const raw = h.decor.log?.find(r => r.id === code && r.wall === wall)?.reason || 'Деталь не появилась';
  return fail(why(h, wall, code, opt.scale, raw));
 }

 if (JSON.stringify(sorted(h.decor.parts.filter(p => p.id !== code))) !== JSON.stringify(sorted(mid.decor.parts))) {
  return fail('Изменились прежние детали');
 }
 if (!same(h.walls, mid.walls)) return fail('Изменились стены');
 if (!same(h.planes, mid.planes)) return fail('Изменились плоскости');
 if (!same(h.metrics.finishes, mid.metrics.finishes)) return fail('Изменилась отделка');
 if (!same(h.decor.rooftop, mid.decor.rooftop)) return fail('Изменились элементы крыши');

 const added = [...new Set(parts.map(t => t.opening))];
 for (const index of added) {
  const n = nodes.find(o => o.index === index);
  const group = parts.filter(t => t.opening === index);
  if (!n || group.some(t => t.wall !== wall)) return fail('Деталь вне нужного окна');
  const xs = group.flatMap(t => t.points.map(([x]) => x));
  if (Math.abs((Math.min(...xs) + Math.max(...xs)) / 2 - n.u) > EPS) {
   return fail('Смещение детали с оси окна');
  }
 }

 const compReason = composition(state, added);
 if (compReason) return fail(compReason);

 const area = projection(parts) / midArea;
 if (area > AREA_CAP + EPS) {
  return fail('Декор перекрывает больше четверти открытой площади по оценке сверху');
 }

 const selected = shutterWindows(nodes, h, wall);
 return {ok: true, shutters: coveragePercent(selected, nodes), selected, area};
}
