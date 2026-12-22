import assert from 'node:assert/strict';
import {lightGeometry} from '../fresh/arch34/light.mjs';
import {daylightStudy} from '../fresh/synth/daylight.mjs';
import {localPoint21} from '../fresh/synth/decor21.mjs';
import {sightPlan} from '../fresh/synth/sightlines.mjs';

const solids=new Set([39,40,45,47,54]);
const rooms=new Set(['living','kitchen','bedroom']);
const height=.85;
const illumination={transmission:.7,outdoor:10000,sky:'overcast',step:.1};

function envelope(w,p){
 const u=p.points.map(point=>point[0]),y=p.points.map(point=>point[1]);
 const l=Math.min(...u),r=Math.max(...u),b=Math.min(...y),t=Math.max(...y);
 const size=[r-l,t-b,p.depth];
 assert(size.every(v=>Number.isFinite(v)&&v>0)&&Number.isFinite(p.z));
 const center=localPoint21(w,(l+r)/2,(b+t)/2,p.z+p.depth/2);
 const angle=Math.atan2(w.end[1]-w.start[1],w.end[0]-w.start[0]);
 return {center,size,angle};
}

export function decorBoxes(h){
 // finishBoxes already covers the ordinary surrounds and eaves. Keep each
 // relief part separate so that windows between the shutters remain clear.
 return (h.decor?.parts??[]).filter(p=>solids.has(p.id)).map(p=>envelope(h.walls[p.wall],p));
}

function measure(h,level,boxes){
 const {floor,partitions}=level;
 const points=level.rooms.filter(r=>rooms.has(r.use)).map(({id,center:[x,y]})=>({id,x,y,height}));
 if(!points.length)return [];
 const sightlines={floor,partitions,tolerance:.1,goal:'observe'};
 const daylight={floor,points,...illumination};
 const c={...h.c,sightlines,daylight};
 // The sky integral only casts upward rays from above the measurement point.
 const z=(floor-1)*c.level+height;
 const platforms=h.platforms.concat(boxes.filter(b=>b.center[1]+b.size[1]/2>z));
 const scene={...h,c,platforms,metrics:{...h.metrics}};
 scene.metrics.sightlines=sightPlan(scene);
 return daylightStudy(lightGeometry(scene)).points;
}

export function roomLight(h,plan){
 const boxes=decorBoxes(h);
 const points=plan.floors.flatMap(level=>measure(h,level,boxes));
 const result=Object.fromEntries(points.map(p=>[p.id,p.lux]));
 assert.equal(Object.keys(result).length,points.length,'Повтор номера комнаты');
 return result;
}
