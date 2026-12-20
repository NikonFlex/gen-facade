import {basis,doorsOn} from './decks.mjs';
import {requireRule} from './rules.mjs';
const check=(v,msg)=>requireRule(v,'Привязка конька · '+msg);
const eps=1e-8;
export function doorAxes(h,w){
 const {fixed,keep,floors,level}=h.c;
 const row=fixed?.[w.index]??(Array.isArray(keep)&&keep.find(k=>k?.wall===w.index)?.openings);
 if(Array.isArray(row))return row.filter(o=>o&&['entry','exit'].includes(o.kind))
  .map(o=>({u:o.u,floor:1+Math.floor(o.b/level)})).sort((a,b)=>a.floor-b.floor||a.u-b.u);
 return Array.from({length:floors},(_,i)=>doorsOn(h,w,i+1)).flat();
}
export function lockRidge(h,limits){
 const {ridgeLock:lock,width,roof}=h.c;
 check(roof==='gable'&&lock&&typeof lock==='object'&&Object.keys(lock).every(k=>['wall','anchor','index'].includes(k)),'нужны двускатная крыша и цель');
 const {wall,anchor,index}=lock,w=h.walls[wall];
 check(Number.isInteger(wall)&&w&&!w.block&&Math.abs(w.start[0]-w.end[0])>eps,'нужна поперечная стена основного корпуса');
 check(['wall','wing','door'].includes(anchor)&&(index===undefined||anchor==='door'&&Number.isInteger(index)),'тип оси или номер двери');
 let u=w.length/2;
 if(anchor==='wing'){
  check(w.join,'нет крыла на стене');
  u=(w.join.from+w.join.to)/2;
 }
 if(anchor==='door'){
  const doors=doorAxes(h,w);
  check(doors.length===1||index!==undefined,'укажите номер двери по этажу и координате');
  u=doors[index??0]?.u;
  check(Number.isFinite(u),'нет выбранной двери');
 }
 const x=basis(w).point(u,0)[0],r=x/width,[min,max]=limits.ridgeAt;
 check(r>=min-eps&&r<=max+eps,'ось вне диапазона конька');
 return {wall,anchor,u,x,ridgeAt:Math.max(min,Math.min(max,r))};
}
