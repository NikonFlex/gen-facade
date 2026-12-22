import {isDeepStrictEqual as same} from 'node:util';

const EPS = 1e-6;
const SUPPORTED_ROOFS = new Set(['gable', 'shed']);
const VENT_ID = 128;

const OLD_VENT_BRANCH = `  const u=freeAxis(h,w,a,b,.14,(a+b)/2),t=y+.07+.78*s;
  if(u===undefined)return;
  box(u-.08,u+.08,y-.28,y-.12,0,.39);
  box(u-.08,u+.08,y-.12,t,.23,.16);
  box(u-.12,u+.12,t,t+.05*s,.21,.2);`;

const NEW_VENT_BRANCH = `  const u=freeAxis(h,w,a,b,.14,(a+b)/2);
  if(u===undefined)return;
  if(h.c.gf84Vent===true){
   const edgeY=elevation(w.top,u),t=edgeY+.07+.78*s;
   box(u-.08,u+.08,edgeY-.46,edgeY-.30,0,.82);
   box(u-.08,u+.08,edgeY-.30,t,.66,.16);
   box(u-.12,u+.12,t,t+.05*s,.64,.20);
   return;
  }
  const t=y+.07+.78*s;
  box(u-.08,u+.08,y-.28,y-.12,0,.39);
  box(u-.08,u+.08,y-.12,t,.23,.16);
  box(u-.12,u+.12,t,t+.05*s,.21,.2);`;

const OLD_REQUIRED_LINE = ` const required=id===127||id===128?'flat':[110,112,113,114,115,130].includes(id)?'rake':'low';
 if(type!==required)return [];`;

const NEW_REQUIRED_LINE = ` const gf84Mode=h.c.gf84Vent===true&&id===128&&!h.c.fold&&!h.blocks?.length&&(h.c.roof==='gable'||h.c.roof==='shed');
 const required=id===127||id===128?'flat':[110,112,113,114,115,130].includes(id)?'rake':'low';
 if(!gf84Mode&&type!==required)return [];`;

const OLD_DISPATCH_LINE = `  if(type==='rake')gable(ctx);
  else horizontal(ctx);`;

const NEW_DISPATCH_LINE = `  if(gf84Mode)horizontal(ctx);
  else if(type==='rake')gable(ctx);
  else horizontal(ctx);`;

export function patchRoof(source) {
 if (typeof source !== 'string') throw new TypeError('patchRoof ожидает строку исходника roof21.mjs');
 for (const [needle, label] of [
  [OLD_VENT_BRANCH, 'блок id===128'],
  [OLD_REQUIRED_LINE, 'проверка required'],
  [OLD_DISPATCH_LINE, 'диспетчеризация horizontal/gable'],
 ]) {
  if (!source.includes(needle)) {
   throw new Error(`Не найден ожидаемый фрагмент roof21.mjs: ${label}`);
  }
 }
 return source
  .replace(OLD_VENT_BRANCH, NEW_VENT_BRANCH)
  .replace(OLD_REQUIRED_LINE, NEW_REQUIRED_LINE)
  .replace(OLD_DISPATCH_LINE, NEW_DISPATCH_LINE);
}

function partBox(p) {
 const us = p.points.map(q => q[0]);
 const ys = p.points.map(q => q[1]);
 const l = Math.min(...us);
 const r = Math.max(...us);
 const low = Math.min(...ys);
 const high = Math.max(...ys);
 const z = Number(p.z);
 const depth = Number(p.depth);
 return {
  wall: p.wall,
  id: p.id,
  l,
  r,
  u: (l + r) / 2,
  width: r - l,
  low,
  high,
  height: high - low,
  z,
  depth,
  zMax: z + depth,
  color: p.color,
 };
}

function wallElevation(top, u) {
 for (let i = 1; i < top.length; i++) {
  const [a, ya] = top[i - 1];
  const [b, yb] = top[i];
  if (u <= b + EPS && b - a > EPS) return ya + ((yb - ya) * (u - a)) / (b - a);
 }
 return null;
}

function groupAssemblies(parts) {
 const ventParts = (parts ?? []).filter(p => p.id === VENT_ID).map(partBox);
 const byWall = new Map();
 for (const p of ventParts) {
  if (!byWall.has(p.wall)) byWall.set(p.wall, []);
  byWall.get(p.wall).push(p);
 }
 const assemblies = [];
 for (const [wall, list] of [...byWall.entries()].sort((a, b) => a[0] - b[0])) {
  const clusters = [];
  for (const p of list.sort((a, b) => a.u - b.u || a.low - b.low)) {
   let group = clusters.find(g => Math.abs(g.u - p.u) <= 0.02);
   if (!group) {
    group = {wall, u: p.u, parts: []};
    clusters.push(group);
   }
   group.parts.push(p);
  }
  for (const g of clusters) {
   g.parts.sort((a, b) => a.low - b.low || a.z - b.z);
   g.key = `${wall}:${g.u.toFixed(3)}`;
   assemblies.push(g);
  }
 }
 return assemblies;
}

function boxesOverlap3D(a, b) {
 if (a.wall !== b.wall) return false;
 if (a.r <= b.l + EPS || b.r <= a.l + EPS) return false;
 if (a.high <= b.low + EPS || b.high <= a.low + EPS) return false;
 if (a.zMax <= b.z + EPS || b.zMax <= a.z + EPS) return false;
 return true;
}

function overlapsOpening(box, wall) {
 return (wall.openings ?? []).some(
  o =>
   o.u + o.width / 2 > box.l + EPS &&
   o.u - o.width / 2 < box.r - EPS &&
   o.t > box.low + EPS &&
   o.b < box.high - EPS,
 );
}

function checkAssembly(baseAsm, nextAsm, h, otherParts) {
 const wall = h.walls.find(w => w.index === nextAsm.wall);
 if (!wall) return {ok: false, reason: `Стена ${nextAsm.wall} не найдена`};
 if (nextAsm.parts.length !== 3) {
  return {ok: false, reason: `Ожидалось 3 детали на оси, получено ${nextAsm.parts.length}`};
 }
 const [branch, stack, cap] = nextAsm.parts;
 const edgeY = wallElevation(wall.top, nextAsm.u);
 if (edgeY === null) return {ok: false, reason: 'Не определена высота кромки стены'};

 const baseColor = baseAsm.parts[0]?.color;
 if (nextAsm.parts.some(p => p.color !== baseColor)) {
  return {ok: false, reason: 'Изменён цвет вентиляции'};
 }
 if (branch.width < 0.16 - EPS || stack.width < 0.16 - EPS || cap.width < 0.24 - EPS) {
  return {ok: false, reason: 'Уменьшено сечение вентиляции'};
 }
 if (branch.z > EPS || branch.zMax < 0.82 - EPS) {
  return {ok: false, reason: 'Горизонтальный отвод не соединяет стену с наружной стойкой'};
 }
 if (branch.high > edgeY - 0.30 + EPS) {
  return {ok: false, reason: 'Отвод не ниже свеса/желоба'};
 }
 if (stack.z < 0.66 - EPS || stack.depth < 0.16 - EPS) {
  return {ok: false, reason: 'Стойка не вынесена за пределы желоба'};
 }
 if (Math.abs(stack.low - branch.high) > EPS) {
  return {ok: false, reason: 'Разрыв между отводом и стойкой'};
 }
 if (stack.high <= edgeY + 0.07 - EPS) {
  return {ok: false, reason: 'Стойка не поднята выше кромки крыши'};
 }
 if (Math.abs(cap.low - stack.high) > EPS || cap.z > stack.z + EPS || cap.zMax < stack.zMax - EPS) {
  return {ok: false, reason: 'Козырёк не стыкуется со стойкой'};
 }
 for (const part of nextAsm.parts) {
  if (overlapsOpening(part, wall)) {
   return {ok: false, reason: 'Пересечение вентиляции с проёмом'};
  }
  const hit = otherParts.find(other => boxesOverlap3D(part, other));
  if (hit) {
   return {ok: false, reason: `Пересечение вентиляции с деталью ${hit.id}`};
  }
 }
 return {ok: true, reason: '', edgeY};
}

export function verifyVents(baseH, nextH) {
 const baseAsm = groupAssemblies(baseH?.decor?.parts);
 const nextAsm = groupAssemblies(nextH?.decor?.parts);
 const before = baseAsm.length;
 const after = nextAsm.length;

 if (before === 0) {
  return {ok: false, reason: 'В исходном доме нет вентиляции 128', before, after, axes: []};
 }
 if (!SUPPORTED_ROOFS.has(nextH?.c?.roof) || nextH?.c?.fold || nextH?.blocks?.length) {
  return {ok: false, reason: 'Форма крыши не поддерживается для GF8.4 вентиляции', before, after, axes: []};
 }
 const baseKeys = baseAsm.map(a => a.key).sort();
 const nextKeys = nextAsm.map(a => a.key).sort();
 if (!same(baseKeys, nextKeys)) {
  return {
   ok: false,
   reason: `Несовпадение осей 128: база [${baseKeys.join(',')}], получено [${nextKeys.join(',')}]`,
   before,
   after,
   axes: [],
  };
 }

 const otherParts = (nextH?.decor?.parts ?? []).filter(p => p.id !== VENT_ID).map(partBox);
 const axes = [];
 for (let i = 0; i < baseAsm.length; i++) {
  const b = baseAsm[i];
  const n = nextAsm[i];
  const chk = checkAssembly(b, n, nextH, otherParts);
  axes.push({
   wall: n.wall,
   u: Number(n.u.toFixed(3)),
   ok: chk.ok,
   reason: chk.reason,
   edgeY: chk.edgeY ?? null,
   parts: n.parts.length,
  });
 }
 const bad = axes.find(a => !a.ok);
 return {
  ok: !bad,
  reason: bad ? `Стена ${bad.wall + 1}, u=${bad.u}: ${bad.reason}` : '',
  before,
  after,
  axes,
 };
}
