import {lab} from './colour.mjs';
// D93 · Знаковое смещение центра площади проёмов от середины стены.
// Геометрия берётся из готового h: composition.walls[i].centroid,
// composition.walls[i].windowCentroid, metrics.details и metrics.finishes.
const eps=1e-8;
const sum=(list,fn)=>list.reduce((total,item)=>total+fn(item),0);
const area=o=>o.width*(o.t-o.b);

const lightness=hex=>lab(hex)[0];
function metric(u,length){
 if(!Number.isFinite(u)||!Number.isFinite(length)||length<=eps)return {offset:null,abs:null};
 const offset=(u-length/2)/length;
 return {offset,abs:Math.abs(offset)};
}
// Inner rectangle only. Trim outside the opening affects the contact lengths.
function surface(o,item,colors){
 const a=area(o);
 const door=o.kind==='entry';
 const fill=door?a-sum(item.parts,p=>p.width*p.height):item.glass;
 return ((a-fill)*lightness(colors.trim)+fill*lightness(door?colors.door:colors.glass))/a;
}
function contacts(border,zones,colors){
 const list=[];
 const main=Number.isFinite(border?.main)?border.main:0;
 if(main>eps)list.push({length:main,color:colors.main});
 const parts=border?.parts??[];
 for(let i=0;i<Math.min(parts.length,zones.length);i++){
  if(Number.isFinite(parts[i])&&parts[i]>eps)list.push({length:parts[i],color:colors[zones[i].role]});
 }
 return list;
}
function contrast(item,o,border,zones,colors){
 const value=surface(o,item,colors);
 const list=contacts(border,zones,colors),total=sum(list,c=>c.length);
 if(total<=eps)return null;
 return sum(list,c=>c.length*Math.abs(value-lightness(c.color)))/total;
}
function weightedCenter(h,wall,colors,windowsOnly){
 if(!wall)return null;
 const i=wall.wall,w=h.walls[i],details=h.metrics.details[i].items;
 let total=0,moment=0,minContrast=Infinity;
 w.openings.forEach((o,j)=>{
  if(windowsOnly&&o.kind!=='window')return;
  const c=contrast(details[j],o,wall.visible.borders[j],wall.zones,colors);
  minContrast=Math.min(minContrast,c??0);
  const weight=area(o)*(c??0);
  total+=weight;moment+=weight*o.u;
 });
 return total>eps?{...metric(moment/total,w.length),minContrast}:null;
}

export function windowGoal(h,wall,colors,goal){
 const w=weightedCenter(h,wall,colors,true);
 const reason=!w?'Нет веса окон':w.minContrast<goal.minContrast?'Низкий контраст':null;
 return {offset:w?.offset??null,minContrast:w?.minContrast??null,reason,loss:reason?null:Math.abs(w.offset-goal.offset)};
}

export function balance(h){
 const walls=h.walls.map((w,index)=>{
  const composed=h.composition.walls[index],wall=h.metrics.finishes?.walls[index];
  const all=metric(composed.centroid?.x,w.length),windows=metric(composed.windowCentroid?.x,w.length);
  const weighted=weightedCenter(h,wall,h.colors,false);
  if(weighted)weighted.windows=weightedCenter(h,wall,h.colors,true);
  return {wall:index,all,windows,weighted};
 });
 return {walls};
}
