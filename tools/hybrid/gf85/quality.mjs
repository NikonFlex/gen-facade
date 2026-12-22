import assert from 'node:assert/strict';
import {lab} from '../fresh/synth/colour.mjs';

export const recommendations = [
 ['Ритм окон','Согласовать шаг осей внутри ряда',.35],
 ['Высота верха окон','Выровнять верх окон одного этажа',.15],
 ['Доля остекления','Проверить размеры окон относительно стены',[.08,.50]],
 ['Основное покрытие','Уменьшить площадь вторичной отделки',.40],
 ['Силуэт кровли','Сравнить другой подъём и материал кровли',[6,45]],
 ['Вставка и пояс','Изменить оттенок только у двери',.10]
];
const spread=ns=>Math.max(...ns)-Math.min(...ns);
const sum=ns=>ns.reduce((x,y)=>x+y,0);
const eps=1e-8;

function contacts(h,zones) {
 if(h.c.finish!=='entry') return [];
 const values=[];
 for(const a of zones) {
  if(a.material!=='wood'||a.exposed<=0||!h.walls[a.wall].openings.some(o=>
   o.kind==='entry' && o.u>=a.from && o.u<=a.to)) continue;
  for(const b of zones) {
   if(b.wall!==a.wall||a===b||b.exposed<=0) continue;
   const overlapX=Math.min(a.to,b.to)-Math.max(a.from,b.from);
   const overlapY=Math.min(a.top,b.top)-Math.max(a.bottom,b.bottom);
   if(!(Math.abs(overlapX)<eps&&overlapY>eps||Math.abs(overlapY)<eps&&overlapX>eps)) continue;
   const bg=lab(b.color);
   values.push(Math.hypot(...lab(a.color).map((v,i)=>v-bg[i])));
  }
 }
 return values;
}

export function diagnostics(old,h) {
 assert.equal(old.length,6);
 const rhythm=[],lines=[],ratios=[];
 const {level,floors,roof}=h.c;
 for(const wall of h.walls) {
  const wins=wall.openings.filter(o=>o.kind==='window');
  if(!wins.length) continue;
  ratios.push(sum(wins.map(o=>o.width*(o.t-o.b)))/(wall.length*level*floors));
  const rows=Object.groupBy(wins,o=>Math.floor((o.b+eps)/level));
  for(const row of Object.values(rows)) {
   if(row.length>=2) lines.push(spread(row.map(o=>o.t)));
   if(row.length<3) continue;
   const centers=row.map(o=>o.u).sort((a,b)=>a-b);
   const gaps=centers.slice(1).map((x,i)=>x-centers[i]);
   rhythm.push(spread(gaps)*gaps.length/sum(gaps));
  }
 }
 const f=h.metrics.finishes;
 const simple=['shed','gable'].includes(roof)&&!h.c.fold&&!h.blocks?.length&&h.planes.length===(roof==='shed'?1:2);
 const angles=simple?h.planes.map(([a,b])=>Math.atan(Math.hypot(a,b))*180/Math.PI):[];
 const values=[rhythm,lines,ratios,[f.exposedMain/f.exposed],angles,contacts(h,f.zones)];
 const extra=recommendations.map(([label,repair,limit],i)=>{
  const readings=values[i];
  assert.ok(readings.every(Number.isFinite));
  const pass=readings.length?readings.every(x=>Array.isArray(limit)?
   x>=limit[0]-eps&&x<=limit[1]+eps:i<2?x<=limit+eps:x>=limit-eps):null;
  return {label,pass,repair,limit,readings};
 });
 const rules=[...old,...extra];
 const grade=xs=>100*xs.filter(x=>x.pass).length/xs.filter(x=>x.pass!==null).length;
 return {rules,a:grade(rules),a6:grade(old)};
}
