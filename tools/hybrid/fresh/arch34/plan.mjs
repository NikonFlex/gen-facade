import library from '../synth/library.json' with {type:'json'};
import {conflicts} from './audit.mjs';
import {pointInPlan} from '../synth/sightlines.mjs';
const eps=1e-7;
function check(ok,msg){if(!ok)throw Error('План · '+msg)}
const dims=([x,y,a,b])=>[a-x,b-y];
const area=box=>dims(box).reduce((a,b)=>a*b);
const mid=([x,y,a,b])=>[(x+a)/2,(y+b)/2];

function longitudinal(c,floor,seed){
 const rooms=[],w=c.width,d=c.depth,up=floor===2;
 const a=w/2-1.35,b=w/2+1.35,y=d*(.57+.025*(seed%3));
 const add=(name,use,box,hub=false)=>{
  rooms.push({id:floor+'-'+(rooms.length+1),name,use,box,center:mid(box),area:area(box),hub});
 };
 add(up?'Холл':'Прихожая','storage',[a,0,b,y],true);
 add(up?'Спальня':'Кухня',up?'bedroom':'kitchen',[0,0,a,y-2.1]);
 add('Санузел','bath',[0,y-2.1,a,y]);
 if(c.floors===2)add('Лестница','storage',[b,0,w,2]);
 add('Спальня','bedroom',[b,c.floors===2?2:0,w,y]);
 add(up?'Семейная':'Гостиная','living',[0,y,w/2,d]);
 add('Спальня','bedroom',[w/2,y,w,d]);
 return rooms;
}
const isHub=r=>r.hub||r.name==='Коридор';

function spaces(c,pts,floor,seed){
 if(c.plan==='bar')return longitudinal(c,floor,seed);
 const rooms=[],w=c.width,d=c.depth,up=floor===2;
 const y=c.plan==='wing'?pts[2][1]:pts[4][1];
 const t=y-1.25,sign=seed%2===0;
 const add=(name,use,box)=>{
  if(sign&&box[3]<=t)box=[w-box[2],box[1],w-box[0],box[3]];
  rooms.push({id:floor+'-'+(rooms.length+1),name,use,box,center:mid(box),area:area(box)});
 };
 const a=w/2-1.05,b=w/2+1.05,k=c.floors===2?2:0;
 add(up?'Спальня':'Кухня',up?'bedroom':'kitchen',[0,0,a-1.8,t]);
 add('Санузел','bath',[a-1.8,0,a,t]);
 add(up?'Холл':'Прихожая','storage',[a,0,b,t]);
 if(k)add('Лестница','storage',[b,0,b+k,t]);
 add('Спальня','bedroom',[b+k,0,w,t]);
 add('Коридор','storage',[0,t,w,y]);
 const end=c.plan==='wing'?pts[3][0]:pts[5][0];
 add(up?'Семейная':'Гостиная','living',[0,y,end,d]);
 if(c.plan!=='wing')add('Спальня','bedroom',[pts[3][0],y,w,d]);
 return rooms;
}

// Every shared edge is a partition. By default only edges onto the hall contain a door.
function partition(a,b,passage){
 const [x,y,u,v]=a.box,[l,t,r,d]=b.box;
 const left=Math.max(x,l),right=Math.min(u,r),top=Math.max(y,t),bottom=Math.min(v,d);
 if(right<left-eps||bottom<top-eps)return null;
 check(right-left<eps||bottom-top<eps,'наложение помещений');
 const length=Math.hypot(right-left,bottom-top);
 if(length<eps)return null;
 const doors=[];
 if(passage?passage(a,b):[a,b].some(isHub)){
  check(length>=1.2,'мало места у двери');
  const stair=[a,b].find(r=>r.name==='Лестница');
  const offset=stair?(stair.id.startsWith('1-')?.53:length-.53):length/2;
  doors.push({from:offset-.45,to:offset+.45,bottom:0,top:2.1});
 }
 return {a:[left,top],b:[right,bottom],doors};
}

function walls(rooms,passage){
 const out=[];
 for(const [i,a] of rooms.entries())for(const b of rooms.slice(i+1)){
  const p=partition(a,b,passage);
  if(p)out.push(p);
 }
 return out;
}

function intervals(pts,rooms,floor){
 return pts.flatMap((start,wall)=>{
  const end=pts[(wall+1)%pts.length],along=start[0]===end[0]?1:0,cross=1-along;
  const length=Math.abs(end[along]-start[along]),dir=Math.sign(end[along]-start[along]);
  return rooms.flatMap(({id,use,box,area:floorArea})=>{
   if(![box[cross],box[cross+2]].some(v=>Math.abs(v-start[cross])<eps))return [];
   const range=[box[along],box[along+2]].map(v=>dir*(v-start[along]));
   const from=Math.max(0,Math.min(...range)),to=Math.min(length,Math.max(...range));
   return to-from>eps?[{id,use,wall,floor,from,to,floorArea,optional:true}]:[];
  });
 });
}

export function makePlan(input,seed,layout=spaces,passage){
 const pts=(input.points??library.plans[input.plan].points).map(([x,y])=>[x*input.width,y*input.depth]);
 const floors=Array.from({length:input.floors},(_,i)=>{
  const rooms=layout(input,pts,i+1,seed);
  return {floor:i+1,rooms,partitions:walls(rooms,passage)};
 });
 return {pts,floors,zones:floors.flatMap(f=>intervals(pts,f.rooms,f.floor))};
}

function verifyFloor(plan,f,h,passage){
 const {rooms,partitions,floor}=f;
 check(Math.abs(rooms.reduce((s,r)=>s+area(r.box),0)-h.storeys[floor-1].area)<eps,'расхождение площадей');
 check(JSON.stringify(walls(rooms,passage))===JSON.stringify(partitions),'некорректная дверь или перегородка');
 for(const r of rooms){
  check(Math.min(...dims(r.box))>=1.2-eps&&pointInPlan(plan.pts,mid(r.box)),'контур или размер комнаты');
  if(r.use!=='storage')check(h.metrics.rooms.some(v=>v.id===r.id&&v.windows>0),'нет окна '+r.name);
 }
 const reachable=new Set([rooms.find(r=>r.name===(floor===1?'Прихожая':'Лестница'))]);
 check(!reachable.has(undefined),'нет начала маршрута');
 for(const a of reachable)for(const b of rooms){
  if(!reachable.has(b)&&partition(a,b,passage)?.doors.length)reachable.add(b);
 }
 check(reachable.size===rooms.length,'изолированная комната');
 const zones=intervals(plan.pts,rooms,floor);
 check(JSON.stringify(zones)===JSON.stringify(plan.zones.filter(z=>z.floor===floor)),'подмена границ');
 for(const w of h.walls){
  const total=zones.filter(z=>z.wall===w.index).reduce((s,z)=>s+z.to-z.from,0);
  check(Math.abs(total-w.length)<eps,'пробелы в назначении стен');
 }
}

export function checkPlan(plan,h,passage){
 check(JSON.stringify(plan.pts)===JSON.stringify(h.pts)&&plan.floors.length===h.c.floors,'другой контур или этаж');
 for(const f of plan.floors)verifyFloor(plan,f,h,passage);
 if(h.c.floors===2){
  const [a,b]=plan.floors.map(f=>f.rooms.find(r=>r.name==='Лестница')?.box);
  check(a&&JSON.stringify(a)===JSON.stringify(b),'расхождение лестниц');
 }
 check(!conflicts(h,plan.zones).length,'проём на перегородке');
 const entry=h.walls[0].openings.find(o=>o.kind==='entry');
 const id=plan.floors[0].rooms.find(r=>r.name==='Прихожая').id;
 check(entry&&plan.zones.some(z=>z.id===id&&!z.wall&&entry.u>z.from&&entry.u<z.to),'вход вне прихожей');
}

export {planSvg} from './planDraw.mjs';
