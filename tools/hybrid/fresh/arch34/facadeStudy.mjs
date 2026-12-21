import {lightGeometry} from './light.mjs';
import {hash} from '../pool32.mjs';
import {houseGrammar} from '../windowRows32.mjs';
import {check31} from '../synth/check31.mjs';
import {daylightStudy} from '../synth/daylight.mjs';
import {sightlines,sightPlan} from '../synth/sightlines.mjs';
import {views} from '../synth/views.mjs';
import {conflicts} from './audit.mjs';

export function roles(lib,input){
 const pts=input.points??lib.plans[input.plan].points;
 const street=new Set(Object.values(input.plot.streets).flat());
 return pts.map(([x,y],i)=>{
  if(street.has(i))return 'street';
  const [a,b]=pts[(i+1)%pts.length];
  const dx=(x-a)*input.width;
  return dx>.65*Math.hypot(dx,(y-b)*input.depth)?'garden':'side';
 });
}

function samples(c){
 const [left,front,right]=c.plot.bounds;
 return Array.from({length:21},(_,i)=>[left+i*(right-left)/20,-front,1.6-c.base]);
}
function studyFloor(h,level,leaveOut){
 const {floor,partitions,rooms}=level;
 const sight={floor,partitions,tolerance:.1,goal:'observe'};
 const scene={...h,c:{...h.c,sightlines:sight},metrics:{...h.metrics}};
 const lines=sightlines(scene,sightPlan(scene));
 scene.metrics.sightlines=lines;
 const report={floor,through:lines.clear,pairs:lines.total};
 Object.assign(scene,lightGeometry(scene));
 const points=rooms.filter(r=>['living','kitchen','bedroom'].includes(r.use))
  .map(({id,center:[x,y]})=>({id,x,y,height:.85}));
 if(points.length){
  scene.c.daylight={floor,points,transmission:.7,outdoor:10000,sky:'overcast',step:.1};
  const light=daylightStudy(scene);
  report.lights=light.points.map(({id,x,y,lux})=>({id,x,y,lux}));
  leaveOut.push(()=>{
   const bare=h.metrics.neighbours?daylightStudy(scene,false):light;
   report.lights.forEach((point,i)=>{point.without=bare.points[i].lux});
  });
 }
 const observers=samples(h.c);
 report.sight=rooms.filter(r=>r.use==='bedroom').map(({id,center:[x,y]})=>{
  scene.c.viewStudy={floor,wall:0,eye:[x,y,1.55],observers};
  return {id,...views(scene).street};
 });
 return report;
}

function lighting(h,plan,leaveOut){
 const floors=plan.floors.map(f=>studyFloor(h,f,leaveOut));
 const lights=floors.flatMap(f=>f.lights??[]),rays=floors.flatMap(f=>f.sight??[]);
 const light=lights.length?Math.min(...lights.map(p=>p.lux)):null;
 const privateRays=rays.length?rays.reduce((s,p)=>s+p.clear,0):null;
 const observers=rays.length?rays.reduce((s,p)=>s+p.total,0):null;
 const unavailable=null;
 return {floors,light,privateRays,observers,unavailable};
}

export function diagnose(h,plan,cache){
 if(conflicts(h,plan.zones).length)throw Error('Проём не принадлежит целиком одной комнате');
 if(h.decor?.parts.some(p=>p.cut))throw Error('Вырез в отделке требует отдельного обмера');
 const {windows,applied,skipped,outlets}=check31(h);
 const c=h.c,metrics=h.metrics;
 const requested=new Set([...(c.decor?.items??[]),...(c.decor?.required??[])]);
 const hits=applied.filter(id=>requested.has(id)).length;
 const grammar=houseGrammar(h),offset=metrics.balance.walls[0].all.abs;
 const openings=h.walls.map(w=>w.openings.map(o=>[o.kind,o.u,o.b,o.t,o.width]));
 const rooms=metrics.rooms.map(({id,floor,windows,glassToFloor,glassArea})=>({id,floor,windows,glassArea,glassToFloor}));
 const {exposedMain,zones}=metrics.finishes;
 const materials=new Map([[c.material,exposedMain]]);
 for(const z of zones)materials.set(z.material,(materials.get(z.material)??0)+z.exposed);
 const neighbours=metrics.neighbours?.windows.filter(w=>w.first).length??0;
 // Only the layout knobs vary here. Verify the resulting walls, glazing and
 // obstacles before sharing ray tests between variants of this same plan.
 const key=hash([h.walls,metrics.details,metrics.finishes,h.platforms,metrics.neighbours]);
 if(!cache.has(key)){
  const leaveOut=[];
  cache.set(key,{study:lighting(h,plan,leaveOut),leaveOut});
 }
 return {layout:hash(openings),layoutName:h.choice.selected,windows,grammar,axes:grammar.axis,
  rooms,neighbours,materials:Object.fromEntries(materials),applied,skipped,hits,offset,
  outlets,drain:Number(outlets>0),rayGeometry:key,...cache.get(key).study};
}
