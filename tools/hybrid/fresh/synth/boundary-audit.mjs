import {geometryOnly} from './core.mjs';
import assert from 'node:assert/strict';
import lib from './library.json' with {type:'json'};
const round=v=>v===null?'-':v.toFixed(5);
const fixed=h=>h.walls.map(w=>w.openings);
const shape=lib.boundaryExample;
console.log('plan profile mode corners concave joints jumps windows edge step excess shifts'.split(' ').join('\t'));
for(const plan of [...Object.keys(lib.plans),'wings'])for(const profile of Object.keys(lib.profiles)){
 const config={...(plan==='wings'?lib.wingExample:{plan,width:12,depth:8,deck:'none'}),profile};
 const h=geometryOnly(lib,config);
 const entry=h.walls[0].openings.filter(o=>o.b<h.c.level);
 let baseline;
 for(const mode of ['room','moved','even']){
  const seam=mode==='moved'?4:6;
  const rooms=shape.rooms.map((z,i)=>({...z,wall:0,floor:2,from:i?seam:0,to:i?12:seam}));
  const row=shape.keep[0].openings.map((o,i)=>({...o,u:mode==='even'?1+2*i:o.u,b:o.b+h.c.level,t:o.t+h.c.level}));
  const c={...config,rooms,keep:[{wall:0,openings:[...entry,...row]}]};
  const a=geometryOnly(lib,c),list=a.metrics.boundaries.flat(),corners=list.map(r=>r.left);
  const win=list.flatMap(r=>r.windows),steps=a.metrics.boundaries[1][0].steps;
  const gap=steps.find(s=>s.kind==='room');
  assert.equal(gap.excess,mode==='room'?1:mode==='moved'?-.5:0);
  assert.equal(win.length,a.metrics.windows);
  assert.ok(win.every(o=>o.edge>=0));
  const copy=geometryOnly(lib,{...a.c,keep:[],fixed:fixed(a),roles:a.brief.roles});
  assert.deepEqual(copy.metrics.boundaries,a.metrics.boundaries);
  for(const [i,r] of a.metrics.boundaries.entries()){
   const pts=a.storeys[i].pts;
   assert.equal(r.length,pts.length);
   for(const [j,z] of r.entries())assert.ok(z.left.point.every((v,k)=>Math.abs(v-pts[j][k])<1e-8));
   assert.ok(Math.abs(r.reduce((s,z)=>s+z.left.angle,0)-180*(r.length-2))<1e-7);
  }
  if(mode==='room')baseline=fixed(a);
  const shifts=fixed(a).flat().filter((o,i)=>o.u!==baseline.flat()[i].u).length;
  if(mode==='moved')assert.deepEqual(fixed(a),baseline);
  console.log([plan,profile,mode,corners.length,corners.filter(k=>k.kind==='concave').length,
   corners.filter(k=>k.joint).length,corners.filter(k=>k.eavesDelta>1e-8).length,
   win.length,round(Math.min(...win.map(w=>w.edge))),round(gap.step),round(gap.excess),shifts].join('\t'));
 }
}
