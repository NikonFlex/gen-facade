import assert from 'node:assert/strict';
import {geometryOnly} from './core.mjs';
import lib from './library.json' with {type:'json'};
const c=lib.neighbourExample;
console.log('floor\tuse\tgap\ttop\tangle\tnearLux\tdeepLux\tmaxStepDiff');
for(const use of ['living'])for(const floor of [1,2,3]){
 const at=(neighbours,step)=>{
  const h=geometryOnly(lib,{...c,rooms:c.rooms.map(r=>({...r,use})),neighbours,
   sightlines:{...c.sightlines,floor},daylight:{...c.daylight,floor,step}});
  assert.deepEqual(h.walls.map(w=>w.openings),c.fixed);
  if(neighbours.length&&step===.05)assert.deepEqual(h.metrics.neighbours.without.points.map(p=>p.lux),clear);
  const win=h.metrics.neighbours?.windows.find(w=>w.floor===floor);
  if(win){assert.equal(win.use,use);assert.equal(win.own,false)}
  return {angle:win?.first.angle,lux:h.metrics.daylight.points.map(p=>p.lux)};
 };
 const run=(gap,top,previous)=>{
  const n=gap?[{id:'A',bounds:[0,8+gap,12,14+gap],top}]:[];
  const {angle,lux}=at(n,.05),coarse=at(n,.1).lux;
  const diff=Math.max(...lux.map((x,i)=>Math.abs(x-coarse[i])));
  assert.ok(lux.every((x,i)=>x>=0&&x<=(previous?.[i]??Infinity)+1e-8));
  console.log([floor,use,gap||'-',top||'-',angle?.toFixed(3)??'-',...lux.map(x=>x.toFixed(3)),diff.toFixed(3)].join('\t'));
  return lux;
 };
 const clear=run();
 for(const gap of [3,4,8,12]){
  let last=clear;
  for(const top of [3,6,9,12])last=run(gap,top,last);
 }
}
// A partition separates two equal rooms. Swap uses without moving either window.
for(const floor of [1,2,3]){
 const fixed=[[{...c.fixed[0][0],u:3}],[],c.fixed[2].flatMap(o=>[9,3].map(u=>({...o,u}))),[]];
 const sightlines={...c.sightlines,floor,partitions:[{a:[6,0],b:[6,8],doors:[]}]};
 const points=[3,9].flatMap(x=>c.daylight.points.map(p=>({...p,x,id:x+p.id})));
 const neighbours=[{id:'A',bounds:[0,12,6,18],top:6}];
 const pair=(uses,step)=>{
  const rooms=uses.map((use,i)=>({wall:2,floor,id:'room'+i,use,from:6-i*6,to:12-i*6}));
  const h=geometryOnly(lib,{...c,entryAt:.25,rooms,sightlines,fixed,neighbours,daylight:{...c.daylight,points,floor,step}});
  assert.deepEqual(h.walls.map(w=>w.openings),fixed);
  const r=h.metrics.neighbours;
  const lux=h.metrics.daylight.points.map(p=>p.lux);
  const free=r.without.points.map(p=>p.lux);
  for(let i=0;i<2;i++){
   assert.ok(Math.abs(free[i]-free[i+2])<1e-6);
   assert.ok(lux[i+2]<=free[i+2]+1e-6&&lux[i+2]>=lux[i]-1e-6);
   assert.ok(lux[i]<=free[i]+1e-7);
  }
  return lux;
 };
 const uses=['living','bedroom'],fine=pair(uses,.05),coarse=pair(uses,.1);
 assert.deepEqual(fine,pair([...uses].reverse(),.05));
 for(const i of [0,1]){
  const values=fine.slice(i*2,i*2+2);
  const diff=Math.max(...values.map((v,j)=>Math.abs(v-coarse[i*2+j])));
  const angle=Math.atan2(6-(floor-1)*3.2-1.6,4)*180/Math.PI;
  console.log([floor,'pair-'+uses[i],i?'-':4,6,i?'-':angle.toFixed(3),...values.map(v=>v.toFixed(3)),diff.toFixed(3)].join('\t'));
 }
}
