import {minimumWidth} from './details.mjs';
import {splitAtDoors} from './decks.mjs';
// Inputs are explicit wall intervals. No inference of interior partitions or solar exposure.
import {requireRule} from './rules.mjs';
import {contactArea,blocked} from './wings.mjs';
const eps=1e-8;
const fields=['id','wall','floor','from','to','use','floorArea','glassTarget','sill','head','optional'];
const sortZones=(a,b)=>a.floor-b.floor||a.wall-b.wall||a.from-b.from;
const ordered=zones=>zones.slice().sort(sortZones);
function validateZone(h,z,layout){
 requireRule(Object.keys(z).every(k=>fields.includes(k)),'Неизвестный параметр зоны');
 if('id' in z)requireRule(typeof z.id==='string'&&z.id.trim()&&z.id===z.id.trim(),'Неверное имя комнаты');
 if('optional' in z)requireRule(typeof z.optional==='boolean','Неверный признак optional');
 const use=layout.uses[z.use];
 if('sill' in z||'head' in z){
  const b='sill' in z?z.sill:use.sill??h.style.sill;
  const t='head' in z?z.head:use.head??h.style.head;
  requireRule(use.limit!==0&&Number.isFinite(b)&&Number.isFinite(t)&&b>=.12&&t-b>=.4-eps&&t<=h.c.level-h.r.lintel,'Недопустимые отметки окна зоны');
 }
}
function groups(zones){
 const byId=new Map();
 for(const z of ordered(zones)){
  const key=z.id??z;
  if(!byId.has(key))byId.set(key,{id:z.id??null,floor:z.floor,zones:[],floorArea:null,glassTarget:null});
  const group=byId.get(key);
  requireRule(group.floor===z.floor,'У комнаты разные этажи');
  for(const field of ['floorArea','glassTarget'])if(field in z){
   requireRule(Number.isFinite(z[field])&&z[field]>0,'Проверьте '+field);
   requireRule(group[field]===null||group[field]===z[field],'Конфликт '+field+' внутри комнаты');
   group[field]=z[field];
  }
  group.zones.push(z);
 }
 return [...byId.values()];
}
// Optimistic bound: one undivided pane per uninterrupted interval.
function glassCeiling(h,z,frame,use){
 const {edge,bar}=frame;
 const {c,r}=h,w=h.walls[z.wall],free=c.fixed===null&&!c.keep.some(item=>item.wall===z.wall);
 const gap=free?r.pier/2:0;
 const left=Math.max(z.from+gap,w.margins[0]),right=Math.min(z.to-gap,w.length-w.margins[1]);
 const glassWidth=width=>Math.max(0,width-2*edge);
 const height=(z.head??(c.level-r.lintel))-(z.sill??.12)-2*edge-h.detail.cuts.length*bar;
 const sill=z.sill??(free?use.sill??h.style.sill:null);
 if(w.join&&sill!==null){
  const cut=blocked(w,(z.floor-1)*c.level+sill,r.corner,r.roofGap);
  if(cut){
   const bands=free?splitAtDoors(h,w,z.floor,left,right,sill):[[left,right]];
   return height*bands.reduce((s,[a,b])=>s+glassWidth(Math.min(b,cut[0])-a)+glassWidth(b-Math.max(a,cut[1])),0);
  }
 }
 const bands=free?splitAtDoors(h,w,z.floor,left,right,sill):[[left,right]];
 return height*bands.reduce((s,[a,b])=>s+glassWidth(b-a),0);
}
export function checkRooms(h,layout,roles,frame){
 const floors=new Map();

 for(const z of h.c.rooms)validateZone(h,z,layout);
 for(const room of groups(h.c.rooms)){
  const {floor,floorArea,glassTarget}=room;
  const total=(floors.get(floor)??0)+(floorArea??0);
  requireRule(total<=h.storeys[floor-1].area+eps,'Площадь комнат превышает площадь этажа');
  floors.set(floor,total);
  if(glassTarget===null)continue;
  requireRule(floorArea!==null,'Для цели стекла нужна площадь пола');
  const ceiling=room.zones.reduce((v,z)=>{
   if(roles[z.wall]==='blank'||layout.uses[z.use].limit===0)return v;
   return v+glassCeiling(h,z,frame,layout.uses[z.use]);
  },0);
  requireRule(glassTarget*floorArea<=ceiling+eps,'Цель стекла превышает доступную площадь зоны');
 }
}
export function runCut(h,w,base,row,z){
 if(!w.join)return null;
 const from=Math.max(w.join.from,z.from),to=Math.min(w.join.to,z.to);
 if(from>=to)return null;
 const active=row.filter(o=>o.kind==='window'&&o.u+o.width/2>from&&o.u-o.width/2<to);
 const bottom=active.length?Math.min(...active.map(o=>o.b)):base+(z.sill??h.style.sill);
 const cut=blocked(w,bottom,0,h.r.roofGap);
 if(!cut)return null;
 const a=Math.max(from,cut[0]),b=Math.min(to,cut[1]);
 return a<b?[a,b]:null;
}
function zoneReport(h,z,measure){
 const base=(z.floor-1)*h.c.level;
 const row=h.walls[z.wall].openings.filter(o=>Math.floor(o.b/h.c.level)===z.floor-1&&
  o.u+o.width/2>z.from+eps&&o.u-o.width/2<z.to-eps);
 const formats=[];
 for(const o of row){
  requireRule(o.u-o.width/2>=z.from-eps&&o.u+o.width/2<=z.to+eps,'Проём пересекает границу комнаты');
  if(o.kind!=='window')continue;
  for(const [field,value] of [['sill',o.b],['head',o.t]]){
   requireRule(!(field in z)||Math.abs(value-base-z[field])<eps,'Окно нарушает отметки зоны');
  }
  formats.push({wall:z.wall,u:o.u,width:o.width,height:o.t-o.b,sill:o.b-base,head:o.t-base});
 }
 formats.sort((a,b)=>a.u-b.u);
 const w=h.walls[z.wall];
 const cut=runCut(h,w,base,row,z)?.map(x=>x-z.from);
 const covered=contactArea(w,base,h.c.level,z.from,z.to);
 return {wall:z.wall,from:z.from,to:z.to,use:z.use,role:h.brief.roles[z.wall],formats,
  ...measure(row.map(o=>({...o,u:o.u-z.from})),z.to-z.from,h.c.level,cut?[cut]:null,covered)};
}
function heightReport(zones){
 const items=zones.flatMap(z=>z.formats).sort((a,b)=>b.width-a.width||a.wall-b.wall||a.u-b.u);
 const primary=items[0]??null;
 const others=items.filter(o=>o.wall!==primary.wall);
 const heights=items.map(o=>o.height);
 const heightSpan=others.length?Math.max(...heights)-Math.min(...heights):null;
 const crossWall=others.length?others.map(o=>({...o,heightDelta:o.height-primary.height})):null;
 const crossWallSpan=crossWall?Math.max(...crossWall.map(o=>Math.abs(o.heightDelta))):null;
 return {primary,heightSpan,crossWallSpan,crossWall};
}
export function roomReports(h,measure,totals){
 return groups(h.c.rooms??[]).map(room=>{
  const zones=room.zones.map(z=>zoneReport(h,z,measure));
  const stats=totals(zones);
  const glassToFloor=room.floorArea===null?null:stats.glassArea/room.floorArea;
  const error=room.glassTarget===null?null:Math.abs(glassToFloor-room.glassTarget);
  return {...room,zones,...stats,glassToFloor,error,...heightReport(zones)};
 });
}

// Reserve half the spare gap for each neighbour so simultaneous changes cannot collide.
function adjustable(ctx,z){
 const {h,layout}=ctx,w=h.walls[z.wall],pier=h.r.pier;
 const floor=w.openings.filter(o=>Math.floor(o.b/h.c.level)===z.floor-1);
 const items=[];
 for(const [i,o] of floor.entries()){
  if(o.kind!=='window'||o.u<z.from||o.u>z.to)continue;
  const left=Math.max(z.from+pier/2,w.margins[0]);
  const right=Math.min(z.to-pier/2,w.length-w.margins[1]);
  let max=2*Math.min(o.u-left,right-o.u);
  const band=splitAtDoors(h,w,z.floor,left,right,o.b-(z.floor-1)*h.c.level).find(([a,b])=>o.u>=a&&o.u<=b);
  if(band)max=Math.min(max,2*(o.u-band[0]),2*(band[1]-o.u));
  for(const p of [floor[i-1],floor[i+1]])if(p){
   const spare=Math.abs(o.u-p.u)-(o.width+p.width)/2-pier;
   max=Math.min(max,o.width+spare);
  }
  if(ctx.kept.has(z.wall))items.push({o,base:o.width,max:o.width,min:o.width});
  else items.push({o,base:o.width,max:Math.max(o.width,max),min:Math.max(layout.minWidth,minimumWidth(h,o.panes))});
 }
 return items;
}
export function fitRooms(ctx,glass){
 for(const r of groups(ctx.h.c.rooms)){
  if(r.glassTarget===null)continue;
  const items=r.zones.flatMap(z=>adjustable(ctx,z));
  const wanted=r.glassTarget*r.floorArea;
  let low=0,high=ctx.layout.maxStretch;
  for(let i=0;i<32;i++){
   const scale=(low+high)/2;
   let area=0;
   for(const {o,base,min,max} of items){
    o.width=Math.max(min,Math.min(max,base*scale));
    area+=glass(o);
   }
   if(area<wanted)low=scale;else high=scale;
  }
 }
}
