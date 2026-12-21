// Plan geometry (X,Y) becomes (X,-Z) on the ground in Three.js.
import {stairSpec} from './approach.mjs';
import {plots,inside,overlaps} from './yardGeometry.mjs';
import {terrainProfile,stairway,earthworks} from './yardTerrain.mjs';
import {routePlan,routeOptions,checkRoute,yardSite} from './yardRoute.mjs';
import {styles,sizeOf} from './yardGarden.mjs';
export {plots,styles};
export const houseInput={grade:0,site:yardSite};

function footprint({id,x,z,s}){
 const [w,d]=sizeOf(id,s);
 return [x-w/2,z-d/2,x+w/2,z+d/2];
}
function fits(ring,used,box){
 return inside(ring,box)&&used.every(other=>!overlaps(box,other,.24));
}
function crossesWall([,z,,v]){
 return z<terrainProfile.wall+.16&&v>terrainProfile.wall-.16;
}
export function validate(plan){
 const {ring,zones,items,beds=[],route,lawn}=plan;
 const used=[...(plan.reserved??[])];
 if(used.some(r=>!inside(ring,r)))throw Error("Пристройка за границей участка");
 for(const [key,box] of Object.entries(zones)){
  if(!inside(ring,box)||used.some(other=>overlaps(box,other)))throw Error('Недоступная зона '+key);
  used.push(box);
 }
 if(route&&!lawn)throw Error("Нет лужайки");
 if(lawn){
  if(lawn[2]-lawn[0]<3-1e-8||lawn[3]-lawn[1]<3-1e-8)throw Error("Лужайка меньше 3 × 3 м");
  if(!inside(ring,lawn)||used.some(r=>overlaps(r,lawn)))throw Error('Недоступная лужайка');
  if(!route)throw Error('Нет дорожки');
  used.push(lawn,...checkRoute(plan));
 }
 if(plan.terrain){
  stairway(route,plan.terrain.sign);
  if([...Object.values(zones),lawn,...(plan.reserved??[])].some(crossesWall))throw Error('Зона на подпорной стенке');
 }
 const occupied=[...used];
 for(const bed of beds){
  if((plan.terrain&&crossesWall(bed))||!inside(ring,bed)||occupied.some(box=>overlaps(box,bed)))throw Error('Недоступный цветник');
  occupied.push(bed);
 }
 for(const item of items){
  const box=footprint(item);
  if((plan.terrain&&crossesWall(box))||!fits(ring,used,box))throw Error('Конфликт посадки '+JSON.stringify(item));
  if(item.role&&item.role!=='edge'){
   const [x,z,u,v]=box;
   if(!beds.some(([a,b,c,d])=>a<=x&&b<=z&&c>=u&&d>=v))throw Error('Посадка вне цветника');
  }else if(beds.some(bed=>overlaps(box,bed)))throw Error('Конфликт посадки с цветником');
  used.push(box);
 }
}
export const yardModes=['before','after','adaptive','terrain'];
// A projecting upper storey shades planting space but leaves the entrance at grade.
function overhangs(h){
 return (h?.storeys.slice(1)??[]).flatMap(({pts})=>{
  const front=Math.max(...pts.map(p=>-p[1]));
  if(front<=0)return [];
  const xs=pts.map(p=>p[0]);
  return [[Math.min(...xs),0,Math.max(...xs),front]];
 });
}
export function entrance(h){
 if(!h)return {house:[0,-8,12,0],porch:[3.4,0,8.6,2.4],entry:[5.35,2.4,6.65,9]};
 // Reserve the entire bounding rectangle, even across a recess. Rays still use the walls.
 const extra=(h.decks??[]).filter(d=>!d.original);
 const upper=h.storeys.slice(1).concat(extra);
 const pts=[...h.storeys[0].pts,...upper.flatMap(d=>d.pts.map(([x,y])=>[x,Math.max(0,y)]))];
 const xs=pts.map(p=>p[0]),zs=pts.map(p=>-p[1]);
 const house=[Math.min(...xs),Math.min(...zs),Math.max(...xs),Math.max(...zs)||0];
 const {x,foot,width}=stairSpec(h),half=Math.min(width,houseInput.site.width)/2;
 const reach=h.landing/2+.1;
 const porch=[x-reach,0,x+reach,foot];
 const entry=[x-half,foot,x+half,houseInput.site.depth];
 const reserved=extra.filter(d=>d.pts.some(p=>p[1]<0)).map(({pts})=>{
  const xs=pts.map(p=>p[0]);
  return [Math.min(...xs),0,Math.max(...xs),Math.max(...pts.map(p=>-p[1]))];
 });
 return reserved.length?{house,porch,entry,reserved}:{house,porch,entry};
}
function checkApproach(h,{entry}){
 if(h?.c.grade)throw Error('Дом, крыльцо и двор требуют уклон основания 0%');
 const path=h?.metrics?.approach;
 if(!path)return;
 const x=(entry[0]+entry[2])/2;
 if(path.site.obstacles.length||Math.abs(path.site.width-(entry[2]-entry[0]))>1e-8||
    path.site.depth!==entry[3]||path.site.gateWidth!==houseInput.site.gateWidth||
    Math.abs(path.site.gate-x)>1e-8||path.yard.some(p=>Math.abs(p[0]-x)>1e-8))
  throw Error('Дом, крыльцо и заданный подход требуют общей прямой дорожки');
}
export function alternatives(plot,style,sign=0,h){
 const mode=sign?'terrain':'adaptive';
 const base=entrance(h);
 if(![-1,0,1].includes(sign))throw Error('Неизвестный рельеф');
 checkApproach(h,base);
 const {reserved=[],...main}=base;
 if([...Object.values(main),...reserved].some(r=>!inside(plot.ring,r)||sign&&crossesWall(r)))
  throw Error('Дом, крыльцо или вход пересекают границу участка или подпорную стенку');
 const shade=overhangs(h);
 if(shade.some(box=>!inside(plot.ring,box)))throw Error('Дом, крыльцо или консоль за границей участка');
 return routeOptions(plot.ring,style,base,!!sign).map(route=>
  buildLayout(plot,style,{mode,sign,shade},route));
}
export function layout(plot,style,{mode='adaptive',sign=1}={},candidate){
 return buildLayout(plot,style,{mode,sign,shade:[]},candidate);
}
function buildLayout(plot,style,{mode,sign,shade},candidate){
 if(!yardModes.includes(mode))throw Error('Неизвестный режим участка');
 const {ring}=plot;
 const {left}=style;
 const base=entrance();
 const terraced=mode==='terrain';
 const routing=terraced||mode==='adaptive'?candidate??routePlan(ring,style,base,terraced):null;
 const terrain=terraced?{sign,...earthworks(ring,sign)}:null;
 const zones=routing?.zones??{
  ...base,parking:[.2,3.35,3.6,9],link:[3.6,4,5.35,5],
  side:[6.65,2.55,12,3.5],walk:[12,-12.5,13,3.5],
  rear:[left+6,-12.5,12,-11.5],retreat:[left,-14,left+6,-10]
 };
 const area=Math.abs(ring.reduce((sum,[x,z],j)=>{
  const [u,v]=ring[(j+1)%ring.length];return sum+x*v-z*u;
 },0))/2;
 if(mode==='before')return baseline(plot,style,zones,area);
 const items=[],used=[...Object.values(zones),...(routing?.reserved??[]),...shade],beds=[];
 if(routing)used.push(...checkRoute({ring,...routing}));
 // Leave a strip of grass beyond the entry and keep tall crowns off the facade.
 const lawn=routing?.lawn??[8.7,3.8,12.25,8.35],front=[zones.house[0],0,zones.house[2],9];
 function place(id,x,z,s,role){
  const item={id,x,z,s,role},box=footprint(item);
  if(terrain&&crossesWall(box))return false;
  if(overlaps(box,lawn,routing?.lawn ? .24 : 0)||id<=155&&overlaps(box,front)||!fits(ring,used,box))return false;
  items.push(item);used.push(box);
  return true;
 }
 // Matching low borders in the gap between the parking link and the gate.
 const [entryLeft,,entryRight,gate]=zones.entry;
 const linkEnd=zones.link[3],flanks=[entryLeft-.87,entryRight+.87];
 const borders=flanks.filter(x=>{
  const bed=[x-.74,linkEnd+.09,x+.74,gate-.09];
  if(!inside(ring,bed)||[...used,lawn].some(r=>overlaps(r,bed)))return false;
  beds.push(bed);
  return true;
 });
 style.border.forEach((id,j)=>{
  const z=linkEnd+(gate-linkEnd)*(j+.5)/style.border.length;
  const scale=Math.min(.91,1.21/sizeOf(id,1)[0]);
  for(const x of borders)place(id,x,z,scale,'entry');
 });
 // Frame the porch, keeping all high foliage outside the front elevation.
 for(const x of [front[0]+1.73,front[2]-1.73]){
  const bed=[x-1.42,.33,x+1.42,1.76];
  if(!inside(ring,bed)||[...used,...beds,lawn].some(r=>overlaps(r,bed)))continue;
  beds.push(bed);
  for(const dx of [-.7,.7])place(style.border[1],x+dx,1.05,.56,'porch');
 }
 const [x0,z0,x1]=zones.retreat;
 beds.push([x0,z0-1.68,x1,z0-.28]);

 style.back.forEach((id,j)=>{
  const width=(x1-x0)/style.back.length;
  const dz=style.soft?[.15,-.16,.09][j]:0;
  const scale=style.soft?[.93,1,.76][j]:1;
  place(id,x0+(j+.5)*width,z0-.98+dz,Math.min(scale,(width-.31)/sizeOf(id,1)[0]),'retreat');
 });
 used.push(...beds);
 // A group follows the local fence tangent. Drop a solitary remnant at a notch.
 for(let edge=1;edge<ring.length;edge++){
  const [a,b]=ring[edge],[c,d]=ring[(edge+1)%ring.length];
  const length=Math.hypot(c-a,d-b),tx=(c-a)/length,tz=(d-b)/length;
  const count=Math.max(1,Math.round(length/style.step));
  for(let n=0;n<count;n++){
   const group=style.groups[(n+edge)%style.groups.length];
   const phase=3*edge+5*n;
   const shift=style.regular?0:.78*Math.sin(phase);
   const depth=style.regular?0:1.55*(1+Math.cos(phase));
   const center=(n+.5)*length/count+shift,start=items.length;
   const spacing=style.regular?2.55:2.38;
   const offsets=[[-spacing/2,1.78],[spacing/2,style.regular?1.78:2.17],[0,4],[-spacing,3.95]];
   // When a route displaces the leading tree, slide the whole cluster along the fence.
   for(const shiftAlong of routing?[0,1.35,-1.35]:[0]){
    group.forEach((id,j)=>{
     const [along,inward]=offsets[j],t=center+along+shiftAlong;
     const offset=inward+depth+(style.regular?0:.48*Math.sin(phase+j));
     const x=a+tx*t+tz*offset,z=b+tz*t-tx*offset;
     const scale=style.regular ? .92 :.89+.15*Math.sin(phase+2*j);
     if(j>=2&&!items.slice(start).some(p=>Math.hypot(p.x-x,p.z-z)<3.6))return;
     place(id,x,z,scale,'edge');
    });
    if(items.length>=start+2&&(!routing||items.slice(start).some(p=>p.id<=155)))break;
    while(items.length>start){items.pop();used.pop()}
   }
  }
 }
 const plan={ring,zones,items,area,beds,...routing};
 if(terrain)plan.terrain=terrain;
 validate(plan);
 return plan;
}

// Frozen settings of the first gallery for the paired comparison.
const original={
 nordic:{spacingArea:16,seed:0,grid:false,row:false,ids:[151,158,153,151,156,158,152,151]},
 modern:{spacingArea:25,seed:1,grid:true,row:true,ids:[157,155,157,156,157,155,173]},
 english:{spacingArea:12,seed:2,grid:false,row:false,ids:[172,157,154,172,156,172,173,157]},
 japanese:{spacingArea:19,seed:3,grid:false,row:false,ids:[158,154,156,158,152,156,158,154]},
 mediterranean:{spacingArea:17,seed:4,grid:false,row:true,ids:[155,173,155,156,173,154,155,173]},
 dacha:{spacingArea:13,seed:5,grid:true,row:false,ids:[153,172,154,172,153,156,172,154]},
 woodland:{spacingArea:10,seed:6,grid:false,row:false,ids:[152,151,156,152,153,151,152,156]},
};
function baseline(plot,profile,zones,area){
 const style=original[profile.retreat],{grid}=style,{ring}=plot;
 const used=Object.values(zones),items=[];
 let seed=127+plots.indexOf(plot)*41+style.seed;
 const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296);
 const xs=ring.map(p=>p[0]),zs=ring.map(p=>p[1]);
 const x0=Math.min(...xs),z0=Math.min(...zs),w=Math.max(...xs)-x0,d=9-z0;
 function plant(id,x,z,s){
  const item={id,x,z,s},box=footprint(item);
  if(!fits(ring,used,box))return;
  items.push(item);used.push(box);
 }
 // Keep the entry visible. Formal gardens repeat rows, woodland varies in scale.
 if(style.row)for(let z=4;z<9;z+=1.55)plant(155,8,z,.85);
 for(let n=0;n<800&&items.length<area/style.spacingArea;n++){
  const id=style.ids[n%style.ids.length],x=x0+w*rand(),z=z0+d*rand();
  if(id<=155&&z>0&&x>2&&x<8)continue;
  plant(id,grid?Math.round(x):x,grid?Math.round(z):z,grid ? .84 : .68+.52*rand());
 }
 const plan={ring,zones,items,area};
 validate(plan);
 return plan;
}
