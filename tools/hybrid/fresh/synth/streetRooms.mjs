// Explicit room zones compared with the entry street and one independently
// selected street. Nothing is inferred from window placement or wall roles.
const eps=1e-8;
const fail=reason=>({applicable:false,reason});
const list=value=>Array.isArray(value);
const wallsOf=value=>list(value)&&value.length>0;
const idOf=value=>typeof value==='string'&&value.trim()!=='';

export function streetRooms(h,street='front'){
 if(!h||typeof h!=='object'||!h.c||!h.metrics||!list(h.metrics.rooms)||!list(h.walls))return fail('Нет геометрии дома и комнат');
 const plot=h.c.plot;
 if(!plot||typeof plot!=='object'||!plot.streets||typeof plot.streets!=='object')return fail('Нет plot.streets');
 if(typeof street!=='string'||!Object.hasOwn(plot.streets,street))return fail('Улица «'+street+'» не задана в plot.streets');
 const entryWalls=plot.streets.front,targetWalls=plot.streets[street];
 if(!wallsOf(entryWalls))return fail('Не задана входная улица plot.streets.front');
 if(!wallsOf(targetWalls))return fail('У улицы «'+street+'» нет стен');
 const valid=wall=>Number.isInteger(wall)&&wall>=0&&wall<h.walls.length;
 if(!entryWalls.every(valid)||!targetWalls.every(valid))return fail('Стена улицы вне дома');
 if(!list(h.c.rooms)||!h.c.rooms.length)return fail('Нет явных комнат с id');
 if(h.c.rooms.some(zone=>!zone||!idOf(zone.id)))return fail('У каждой явной комнаты должен быть id');
 if(h.metrics.rooms.some(room=>!room||!idOf(room.id)))return fail('В отчёте есть комната без id');

 const entrySet=new Set(entryWalls),targetSet=new Set(targetWalls);
 const rooms=h.metrics.rooms.map(room=>{
  const zones=(room.zones??[]).map(zone=>({wall:zone.wall,from:zone.from,to:zone.to,use:zone.use,
   windows:list(zone.formats)?zone.formats.length:0}));
  const entry=zones.some(zone=>entrySet.has(zone.wall));
  const target=zones.some(zone=>targetSet.has(zone.wall));
  const corner=street!=='front'&&zones.some(a=>entrySet.has(a.wall)&&zones.some(b=>targetSet.has(b.wall)&&b.wall!==a.wall));
  const count=set=>zones.reduce((n,z)=>n+(set.has(z.wall)?z.windows:0),0);
  return {entryWindows:count(entrySet),streetWindows:count(targetSet),id:room.id,floor:room.floor,uses:[...new Set(zones.map(zone=>zone.use))],zones,entry,street:target,corner};
 });
 const counts={
  rooms:rooms.length,
  entry:rooms.filter(room=>room.entry).length,
  street:rooms.filter(room=>room.street).length,
  corner:rooms.filter(room=>room.corner).length,
  blank:rooms.filter(room=>room.zones.every(zone=>zone.windows===0)).length
 };

 const entryWall=h.walls[0];
 const door=entryWall?.openings?.find(opening=>opening.kind==='entry')??null;
 let proximity;
 if(!door){
  proximity={applicable:false,reason:'Нет входа на входной стене'};
 }else{
  const level=Number.isFinite(h.c.level)&&h.c.level>0?h.c.level:null;
  const windows=(entryWall.openings??[]).filter(opening=>opening.kind==='window'&&opening.b<level).map(opening=>{
   const floor=level===null?null:Math.floor(opening.b/level)+1;
   const left=opening.u-opening.width/2,right=opening.u+opening.width/2;
   const owner=floor===null?null:h.metrics.rooms.find(room=>room.floor===floor&&
    (room.zones??[]).some(zone=>zone.wall===0&&zone.from-eps<=left&&right<=zone.to+eps));
   const distance=Math.abs(opening.u-door.u);
   return {id:owner?.id??null,floor,wall:0,u:opening.u,width:opening.width,
    distance,gap:distance-(opening.width+door.width)/2};
  });
  windows.sort((a,b)=>a.gap-b.gap||a.distance-b.distance||(a.floor??0)-(b.floor??0)||a.u-b.u);
  proximity={applicable:true,entry:{wall:0,u:door.u,width:door.width},windows};
 }

 return {applicable:true,street,walls:{entry:[...entryWalls],street:[...targetWalls]},rooms,proximity,counts};
}
