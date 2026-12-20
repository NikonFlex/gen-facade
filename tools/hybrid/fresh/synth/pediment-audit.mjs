import {geometryOnly} from './core.mjs';
import assert from 'node:assert/strict';
import lib from './library.json' with {type:'json'};

const rows=h=>h.walls.map(w=>w.openings);
const cols=['plan','fold','seed','wall','anchor','axis','x','centreMinusAxis','wingMinusAxis','doorMinusAxis','leftSlope','rightSlope'];
const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-7,JSON.stringify({actual:x,expected:y}));
console.log(cols.join('\t'));
for(const plan of [...Object.keys(lib.plans),'extension','skew']){
 const full=plan==='extension';
 const options=full?lib.pedimentExample:{plan,width:16,depth:10,roof:'gable',grade:0,deck:'none',entryAt:.3};
 if(plan==='skew')Object.assign(options,{plan:'bar',points:[[0,0],[1,0],[1,.7],[.25,1],[0,1]]});
 for(const seed of [0,7,23])for(const fold of [0,.45]){
  const c={...options,fold,seed};
  const base=geometryOnly(lib,c),fixed=rows(base);
  const variants=full?[[2,'wall',8],[2,'wing',4.5],[2,'door',11.2]]:[[0,'wall',8],[0,'door',4.8]];
  if(plan==='skew')variants.push([2,'wall',base.walls[2].length/2]);
  for(const [wall,anchor,axis] of variants){
   const ridgeLock={wall,anchor};
   const h=geometryOnly(lib,{...c,fixed,ridgeLock}),free=geometryOnly(lib,{...c,ridgeLock});
   const w=h.walls[wall],x=w.start[0]+axis*(w.end[0]-w.start[0])/w.length;
   const record=h.metrics.pediments.find(p=>p.wall===wall);
   near(record.axis,axis);near(record.offset,axis-w.length/2);
   if(full)assert.deepEqual(record.alignedWith,[{wall:"centre",door:"door",wing:"projection"}[anchor]]);
   near(h.metrics.ridgeLock.u,axis);
   near(h.composition.walls[wall].gable.u,axis);
   near(free.composition.walls[wall].gable.u,axis);
   near(h.composition.walls[0].gable.u,x);
   assert.deepEqual(rows(h),fixed);
   assert.deepEqual(h.blocks,base.blocks);
   const slopes=h.metrics.roofSection.sides.map(s=>s.lower);
   const door=w.openings.find(o=>o.kind!=='window');
   const row=[plan,fold,seed,wall,anchor,axis,x,w.length/2-axis,w.join?(w.join.from+w.join.to)/2-axis:null,door?door.u-axis:null,...slopes];
   console.log(row.map(v=>v===null?'-':typeof v==='string'?v:+v.toFixed(5)).join('\t'));
  }
 }
}
