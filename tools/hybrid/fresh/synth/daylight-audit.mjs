import assert from 'node:assert/strict';
import lib from './library.json' with {type:'json'};
import {geometryOnly} from './core.mjs';
function settings(plan,shape,offset,partition){
 const c=structuredClone(lib.lightExample);
 const width=shape==='wide'?1.6:1.2,height=1.92/width;
 for(const o of c.fixed[0])if(o.kind==='window'){
  o.u+=offset;
  o.width=width+.14;o.b=1.5-height/2-.07;o.t=1.5+height/2+.07;
 }
 if(plan==='court'){
  c.plan=plan;c.depth=12;
  c.fixed.push([{...lib.lightExample.fixed[0][0],u:2.4}],[],[],[]);
 }
 if(partition)c.sightlines.partitions=[{a:[5.1,0],b:[5.1,3.8],doors:[]}];
 return c;
}
function sample(c,step){
 const h=geometryOnly(lib,{...c,daylight:{...c.daylight,step}});
 assert.deepEqual(h.walls.map(w=>w.openings),c.fixed);
 const {windowArea,glassArea,daylight}=h.metrics;
 assert.ok(Math.abs(glassArea-(c.plan==='court'?3:2)*1.92)<1e-8);
 assert.ok(Math.abs(windowArea-(c.plan==='court'?3:2)*1.34*1.74)<1e-8);
 return daylight.points.map(p=>p.lux);
}
console.log('plan shape offset partition canopy kitchen center living max_step_diff'.split(' ').join('\t'));
for(const plan of ['bar','court'])for(const shape of ['tall','wide'])for(const offset of [-1,0,1]){
 const c=settings(plan,shape,offset,false);
 const open=sample(c,.05);
 for(const partition of [0,1])for(const canopy of [0,1]){
  const input={...settings(plan,shape,offset,partition),canopy:!!canopy};
  const coarse=sample(input,.1),fine=sample(input,.05);
  assert.ok(fine.every((v,i)=>v>=0&&v<=open[i]+1e-8));
  const diff=Math.max(...fine.map((v,i)=>Math.abs(v-coarse[i])));
  console.log([plan,shape,offset,partition,canopy,...[...fine,diff].map(x=>x.toFixed(5))].join('\t'));
 }
}
