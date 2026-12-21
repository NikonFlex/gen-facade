import test from 'node:test';
import assert from 'node:assert/strict';
import {makePlan,checkPlan,planSvg} from '../tools/hybrid/fresh/arch35/plan.mjs';
import {makePlan as baseline} from '../tools/hybrid/fresh/arch34/plan.mjs';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {load} from '../tools/hybrid/fresh/world33/cases.mjs';
import {prepare,proposals} from '../tools/hybrid/fresh/arch34/selection.mjs';
import {existsSync} from 'node:fs';

const kinds=['bar','wing','court'];
function loopCount({partitions,rooms}){
 return partitions.reduce((n,p)=>n+p.doors.length,0)-rooms.length+1;
}

for(const plan of kinds)test('3.5 · прямой проход из кухни в гостиную · '+plan,()=>{
 const c={plan,floors:2,width:14,depth:11};
 const alt=makePlan(c,35100),control=makePlan(c,35100,false);
 assert.deepEqual(makePlan(c,35100),alt);
 assert.notEqual(alt.scheme,control.scheme);
 assert.deepEqual(control.floors,baseline(c,35100).floors);
 assert.equal(loopCount(control.floors[0]),0);
 assert.equal(loopCount(alt.floors[0]),1);
 assert.equal(loopCount(alt.floors[1]),0);
 const [one,two]=alt.floors.map(f=>f.rooms.find(r=>r.name==='Лестница'));
 assert.deepEqual(one.box,two.box);
 const {rooms,partitions}=alt.floors[0];
 const pair=['Кухня','Гостиная'].map(name=>rooms.find(r=>r.name===name).box);
 assert.ok(partitions.some(({a,b,doors})=>doors.length&&pair.every(([x,y,u,v])=>
   a[0]>=x&&a[1]>=y&&b[0]<=u&&b[1]<=v)));
});

const path=process.env.STUDIO31??'tmp/gf31/site';
test('3.5 · планы на входах 3.4, проверка подмены перегородки и выхода',{skip:!existsSync(path+'/index.html')},()=>{
 const {lib}=load(path);
 for(const [i,plan] of kinds.entries())for(const floors of [1,2]){
  const slot={style:i+1,plan,floors};
  const {input}=prepare(proposals(lib,slot)[0],slot,0);
  const design=makePlan(input,35100),h=generate(lib,{...input,rooms:design.zones,decor:{items:[]}});
  checkPlan(design,h);
  assert.match(planSvg(design,h,1),/Гостиная/);
  const absent=structuredClone(design);
  absent.floors[0].partitions.find(p=>p.doors.length).doors=[];
  assert.throws(()=>checkPlan(absent,h),/перегород|двер/);
  const entry=h.walls[0].openings.find(o=>o.kind==='entry');
  entry.kind='exit';
  assert.throws(()=>checkPlan(design,h),/вход|выход/);
 }
});
