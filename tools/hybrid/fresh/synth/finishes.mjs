import {lab} from './colour.mjs';
import {windowGoal} from './balance.mjs';
import {signedArea,wallBase} from './wings.mjs';
import {requireRule as check} from './rules.mjs';
const eps=1e-8;
const sum=(list,f)=>list.reduce((s,v)=>s+f(v),0);
const overlap=(a,b,c,d)=>Math.max(0,Math.min(b,d)-Math.max(a,c));
const valid=(ok,what)=>check(ok,'Зоны отделки · '+what);
const near=(x,y)=>Math.abs(x-y)<eps;

function pair(a,b){
 const start=lab(a),diff=lab(b).map((v,i)=>v-start[i]);
 return {from:a,to:b,lightness:diff[0],delta:Math.hypot(...diff)};
}
function clip(points,axis,bound,sign){
 const out=[];
 let a=points.at(-1);
 for(const b of points){
  const u=sign*(a[axis]-bound),v=sign*(b[axis]-bound);
  if((u>=0)!==(v>=0))out.push(a.map((x,i)=>x+(b[i]-x)*u/(u-v)));
  if(v>=0)out.push(b);
  a=b;
 }
 return out;
}
function polygon(w,z){
 let pts=[...wallBase(w,false),...w.top.slice().reverse()];
 for(const [axis,min,max] of [[0,z.from,z.to],[1,z.bottom,z.top]]){
  pts=clip(clip(pts,axis,min,1),axis,max,-1);
 }
 return pts;
}
function presets(h){
 const {finish,secondary,level}=h.c;
 if(finish==='plain')return [];
 if(finish==='wings')valid(h.blocks.length,'сначала добавьте крыло');
 const list=[];
 for(const w of h.walls){
  if(finish==='wings'&&!w.block||finish==='entry'&&w.index)continue;
  const z={wall:w.index,from:0,to:w.length,bottom:0,top:Math.max(...w.top.map(p=>p[1])),role:'accent',material:secondary};
  if(finish==='base')z.top=level;
  if(finish==='entry'){
   const door=w.openings.find(o=>o.kind==='entry');
   const half=door.width/2+h.r.pier;
   z.from=Math.max(0,door.u-half);z.to=Math.min(w.length,door.u+half);
   // Expand only outwards. A wider upstairs row may expose another jamb.
   const openings=h.metrics.details[w.index].items.map(d=>{
    const a=opening(d.outer),v=h.detail.paintReveal;
    return {...a,from:Math.max(0,a.from-v),to:Math.min(w.length,a.to+v)};
   });
   for(let i=0;i<openings.length;i++){
    const hits=openings.filter(o=>horizontal(z,o)>eps);
    const left=Math.min(z.from,...hits.map(o=>o.from)),right=Math.max(z.to,...hits.map(o=>o.to));
    if(left===z.from&&right===z.to)break;
    z.from=left;z.to=right;
   }
  }
  list.push(z);
 }
 return list;
}
const fields=['wall','from','to','bottom','top','role','material'];
function validate(lib,h,bands){
 for(const [i,z] of bands.entries()){
  valid(z&&fields.every(k=>Object.hasOwn(z,k))&&Object.keys(z).length===fields.length,'проверьте поля полосы '+(i+1));
  const w=h.walls[z.wall];
  valid(Number.isInteger(z.wall)&&w,'нет стены');
  valid(typeof z.material==='string'&&Object.hasOwn(lib.materials,z.material)&&
   ['main','accent','plinth','door','trim','roof'].includes(z.role),'проверьте покрытие и роль');
  valid([z.from,z.to,z.bottom,z.top].every(Number.isFinite)&&z.from>=0&&z.from<z.to&&z.to<=w.length+eps&&
   z.bottom>=0&&z.bottom<z.top,'полоса выходит за границы стены');
  for(const a of bands.slice(0,i))if(z.wall===a.wall){
   valid(overlap(a.from,a.to,z.from,z.to)<eps||overlap(a.bottom,a.top,z.bottom,z.top)<eps,'полосы пересекаются');
  }
 }
}
function opening(o){return {from:o.u-o.width/2,to:o.u+o.width/2,bottom:o.b,top:o.t}}
const horizontal=(a,b)=>overlap(a.from,a.to,b.from,b.to);
const vertical=(a,b)=>overlap(a.bottom,a.top,b.bottom,b.top);
function end(w,z,u,others){
 if(near(u,0)||near(u,w.length))return 'corner';
 for(const o of w.openings.map(opening)){
  if(vertical(o,z)<eps)continue;
  if(near(u,o.from)||near(u,o.to))return 'opening';
  if(u>o.from&&u<o.to)return 'inside';
 }
 if(others.some(a=>a!==z&&vertical(a,z)>eps&&(near(u,a.to)||near(u,a.from))))return 'joint';
 return 'field';
}
function zone(h,w,z,list){
 const points=polygon(w,z),gross=signedArea(points),behind=[];
 w.openings.forEach((o,index)=>{
  const box=opening(o),area=horizontal(box,z)*vertical(box,z);
  if(area>eps)behind.push({index,area,through:z.from<box.from&&z.to>box.to});
 });
 const area=gross-sum(behind,o=>o.area);
 valid(area>eps,'нет видимой части на стене '+(w.index+1));
 const ends=[z.from,z.to].map(u=>end(w,z,u,list));
 return {...z,points,gross,area,behind,ends};
}
// For the projecting sill alone the trim perimeter has two upward-facing returns.
function edges(o,inner){
 const a=opening(o),b=opening(inner??o);
 const lines=[[0,a.top,a.from,a.to,1]];
 if(o.kind==='window')lines.push([0,a.bottom,a.from,a.to,-1]);
 for(const sign of [-1,1]){
  const x=sign<0?a.from:a.to,u=sign<0?b.from:b.to;
  if(!inner)lines.push([1,x,a.bottom,a.top,sign]);
  else lines.push([1,x,a.bottom,b.bottom,sign],[1,u,b.bottom,a.top,sign],
   [0,b.bottom,Math.min(x,u),Math.max(x,u),1]);
 }
 if(inner)lines[0]=[0,a.top,b.from,b.to,1];
 return lines;
}
function boundary(lines,zones){
 const parts=zones.map(z=>sum(lines,([vertical,pos,lo,hi,sign])=>{
  const [a,b,x,y]=vertical?[z.from,z.to,z.bottom,z.top]:[z.bottom,z.top,z.from,z.to];
  const outside=pos+sign*eps;
  return a<=outside&&outside<b?overlap(x,y,lo,hi):0;
 }));
 const total=sum(lines,([,,lo,hi])=>hi-lo);
 return {parts,main:Math.max(0,total-sum(parts,n=>n))};
}
function visible(items,area,zones){
 const borders=items.map(d=>boundary(edges(d.outer,d.kind==='window'&&!d.parts.some(p=>p.layer==='jamb')?d.inner:null),zones));
 const pieces=items.flatMap(d=>d.parts.filter(p=>['jamb','head','sill'].includes(p.layer)));
 const trim=sum(pieces,p=>p.width*p.height);
 for(const z of zones){
  const cover=sum(pieces,p=>overlap(p.x,p.x+p.width,z.from,z.to)*overlap(p.y,p.y+p.height,z.bottom,z.top));
  valid(cover<=z.area+eps,'обрамление за контуром');
  z.exposed=Math.max(0,z.area-cover);
 }
 const main=area-trim-sum(zones,z=>z.exposed);
 valid(main>=-eps,'ошибка площади после обрамления');
 return {area:area-trim,main:Math.max(0,main),trim,borders};
}
export function finishes(lib,h){
 const {c}=h;
 valid(typeof c.texture==='boolean'&&typeof c.finish==='string'&&Object.hasOwn(lib.finishes,c.finish),'неизвестный режим');
 valid(Array.isArray(c.bands),'нужен массив полос');
 valid(typeof c.secondary==='string'&&Object.hasOwn(lib.materials,c.secondary),'проверьте второе покрытие');
 const bands=[...presets(h),...c.bands];
 validate(lib,h,bands);
 const walls=h.walls.map((w,i)=>{
  const list=bands.filter(z=>z.wall===i),zones=list.map(z=>zone(h,w,z,list));
  const {envelopeArea,openArea}=h.metrics.walls[i],area=envelopeArea-openArea;
  const main=area-sum(zones,z=>z.area);
  valid(main>=-eps,'ошибка площади');
  const borders=w.openings.map(o=>boundary(edges(o),zones));
  return {wall:i,area,main:Math.max(0,main),zones,borders,visible:visible(h.metrics.details[i].items,area,zones)};
 });
 const palette=choose(lib,h,walls),p=h.colors;
 const zones=walls.flatMap(w=>w.zones);
 for(const z of zones){
  const color=p[z.role];
  Object.assign(z,{color,roof:pair(color,p.roof),trim:pair(color,p.trim),main:pair(color,p.main)});
 }
 h.coatings=Object.fromEntries([...new Set(zones.map(z=>z.material))].map(k=>[k,lib.materials[k]]));
 const exposed=sum(walls,w=>w.visible.area),exposedMain=sum(walls,w=>w.visible.main);
 return {area:sum(walls,w=>w.area),main:sum(walls,w=>w.main),exposed,exposedMain,walls,zones,palette,roof:pair(p.main,p.roof),trim:pair(p.main,p.trim)};
}

// Weight wall/roof comparisons by exposed wall area and wall/trim by contact length.
function choose(lib,h,walls){
 const {paletteTarget:target,theme,colors,balanceGoal:goal}=h.c;
 valid(!goal||target===null,'центр и контраст задаются отдельно');
 valid(goal===null||goal&&Object.keys(goal).every(k=>['wall','offset','minContrast'].includes(k))&&
  Number.isInteger(goal.wall)&&walls[goal.wall]&&Number.isFinite(goal.offset)&&Math.abs(goal.offset)<=.5&&
  Number.isFinite(goal.minContrast)&&goal.minContrast>=0&&goal.minContrast<=1,'центр · проверьте стену, смещение и минимум контраста');
 const weights=new Map();
 function add(k,area,border){
  const v=weights.get(k)??{role:k,area:0,border:0};
  v.area+=area;v.border+=border;weights.set(k,v);
 }
 for(const w of walls){
  add('main',w.visible.main,sum(w.visible.borders,b=>b.main));
  w.zones.forEach((z,i)=>add(z.role,z.exposed,sum(w.visible.borders,b=>b.parts[i])));
 }
 const roles=[...weights.values()],area=sum(roles,v=>v.area),border=sum(roles,v=>v.border);
 const keys=target===null?[]:Object.keys(target);
 valid(target===null||typeof target==='object'&&!Array.isArray(target)&&keys.length>0&&
  keys.every(k=>['roof','trim'].includes(k)&&Number.isFinite(target[k])&&target[k]>=0&&target[k]<=1),'задайте контраст от 0 до 1');
 valid(!keys.includes('trim')||border>eps,'нет рам для оценки контраста');
 const paint=t=>({...t.colors,door:t.accent_trim??t.colors.door??t.colors.trim,glass:h.r.glass,...colors});
 const candidates=(target===null&&!goal?[theme]:Object.keys(lib.themes).map(Number)).map(id=>{
  const p=paint(lib.themes[id]);
  const roof=sum(roles,v=>v.area*pair(p[v.role],p.roof).delta)/area;
  const trim=border>eps?sum(roles,v=>v.border*pair(p[v.role],p.trim).delta)/border:null;
  if(goal)return {id,roof,trim,...windowGoal(h,walls[goal.wall],p,goal)};
  const loss=sum(keys,k=>Math.abs((k==='roof'?roof:trim)-target[k]));
  return {id,roof,trim,loss};
 });
 const eligible=candidates.filter(v=>v.loss!==null);
 valid(eligible.length,'центр · нет окон с заданным контрастом');
 const best=eligible.reduce((a,b)=>b.loss<a.loss-1e-12||Math.abs(b.loss-a.loss)<=1e-12&&b.id===theme?b:a);
 h.colors=paint(lib.themes[best.id]);
 return {selected:best.id,roles,candidates};
}
