import {sightPlan,interior,pointInPlan,hit} from './sightlines.mjs';
import {passageParameters} from './wing-links.mjs';
import {requireRule} from './rules.mjs';

const eps=1e-8;
const cmp=(a,b)=>a<b?-1:a>b?1:0;
const check=(ok,msg)=>requireRule(ok,'Активность · '+msg);
const fields=['floor','items','tolerance','samples'];
const itemFields=['room','id','use','x','y'];
const name=v=>typeof v==='string'&&v.trim()&&v===v.trim();

export function activity(h,settings,uses){
 check(h&&typeof h==='object'&&Array.isArray(h.storeys)&&Array.isArray(h.walls)&&
  h.metrics&&Array.isArray(h.metrics.rooms),'нужен дом');
 check(settings&&typeof settings==='object'&&!Array.isArray(settings)&&
  Object.keys(settings).every(k=>fields.includes(k)),'параметры');
 const {floor,items,tolerance,samples=1}=settings;
 check(Number.isInteger(samples)&&samples>0&&samples<=17&&samples%2===1,'число проб по ширине');
 const {minWidth,minHeight}=passageParameters(h.c.passageSize);
 check(Number.isInteger(floor)&&floor>=1&&floor<=h.storeys.length,'этаж');
 check(Array.isArray(items)&&items.length<=256,'ведомость оборудования');
 check(Number.isFinite(tolerance)&&tolerance>=0,'допуск');
 const rooms=h.metrics.rooms.filter(r=>r.floor===floor&&typeof r.id==='string'&&r.id);
 const ids=new Set(rooms.map(r=>r.id)),seen=new Set(),byRoom=new Map();
 const pts=h.storeys[floor-1].pts;
 for(const it of items){
  check(it&&typeof it==='object'&&!Array.isArray(it)&&Object.keys(it).every(k=>itemFields.includes(k)),'формат оборудования');
  check(name(it.room)&&ids.has(it.room),'адрес комнаты');
  check(name(it.id)&&!seen.has(it.id),'идентификатор оборудования');
  check(typeof it.use==='string'&&it.use.trim()&&it.use===it.use.trim()&&(!uses||Object.hasOwn(uses,it.use)),'назначение оборудования');
  check(Number.isFinite(it.x)&&Number.isFinite(it.y)&&pointInPlan(pts,[it.x,it.y])===true,'координаты оборудования');
  seen.add(it.id);
  if(!byRoom.has(it.room))byRoom.set(it.room,[]);
  byRoom.get(it.room).push(it);
 }
 const source=h.c?.sightlines;
 const plan=source&&source.floor===floor?sightPlan(h):null;
 const known=!!plan?.known;
 if(known)for(const it of items){
  const q=[it.x,it.y];
  check(!plan.parts.some(p=>hit(p.a,p.b,q,q)),'оборудование на перегородке');
 }
 const windows=new Map();
 for(const room of rooms)for(const z of room.zones??[]){
  const zone=typeof z.use==='string'&&z.use.trim()?z.use.trim():null;
  for(const f of z.formats??[]){
   const key=room.id+'\0'+f.wall+'\0'+f.u;
   check(!windows.has(key),'двойная разметка окна');
   const w=h.walls[f.wall],t=w.length?f.u/w.length:0;
   windows.set(key,{room:room.id,wall:f.wall,u:f.u,width:f.width,zone,
    x:w.start[0]+(w.end[0]-w.start[0])*t,y:w.start[1]+(w.end[1]-w.start[1])*t});
  }
 }
 const list=[...windows.values()].sort((a,b)=>cmp(a.room,b.room)||a.wall-b.wall||a.u-b.u);
 const summary={total:list.length,match:0,mismatch:0,unknown:0};
 const out=list.map(w=>{
  const result={room:w.room,wall:w.wall,u:w.u,width:w.width,x:w.x,y:w.y,zone:w.zone,
   equipment:null,equipmentId:null,distance:null,state:'unknown',reason:null};
  const itemsForRoom=byRoom.get(w.room)??[];
  if(!w.zone)result.reason='no-zone';
  else if(!known)result.reason='plan';
  else if(!itemsForRoom.length)result.reason='no-equipment';
  else{
   const visible=[],wall=h.walls[w.wall];
   for(let j=0;j<samples;j++){
    const shift=((j+.5)/samples-.5)*w.width/wall.length;
    const p=[w.x+shift*(wall.end[0]-wall.start[0]),w.y+shift*(wall.end[1]-wall.start[1])];
    for(const it of itemsForRoom){
     const q=[it.x,it.y];
     if(!interior(pts,p,q))continue;
     const clear=plan.parts.every(part=>{
      const r=hit(p,q,part.a,part.b);
      if(!r)return true;
      const u=r.u*part.length;
      return !r.along&&part.doors.some(d=>d.bottom<=eps&&d.top-d.bottom>=minHeight-eps&&
       d.to-d.from>=minWidth-eps&&u>d.from+eps&&u<d.to-eps);
     });
     if(clear)visible.push({it,p,d:Math.hypot(it.x-p[0],it.y-p[1])});
    }
   }
   if(!visible.length)result.reason='blocked';
   else{
    visible.sort((a,b)=>a.d-b.d||cmp(a.it.id,b.it.id));
    const min=visible[0].d,near=visible.filter(v=>v.d<=min+tolerance+eps);
    result.distance=min;
    if(new Set(near.map(v=>v.it.use)).size>1)result.reason='tie';
    else{
     const best=visible[0].it;
     result.origin=visible[0].p;
     result.equipment=best.use;
     result.equipmentId=best.id;
     result.state=w.zone===best.use?'match':'mismatch';
    }
   }
  }
  summary[result.state]++;
  return result;
 });
 const grouped=rooms.map(r=>{
  const row=out.filter(w=>w.room===r.id);
  return {id:r.id,windows:row.length,zones:[...new Set(row.map(w=>w.zone))],
   equipment:[...new Set(row.map(w=>w.equipment))],unknown:row.filter(w=>w.state==='unknown').length};
 });
 return {floor,tolerance,samples,plan:known,windows:out,rooms:grouped,summary};
}
