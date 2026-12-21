import test from 'node:test';
import assert from 'node:assert/strict';
import {schedule,dimensions,classify} from '../tools/hybrid/fresh/arch37/shape.mjs';

test('48 заданий, каждый тип четырежды на каждом этаже',()=>{
 const jobs=schedule(371000);
 assert.equal(jobs.length,48);
 for(const floors of [1,2]){
  const slots=jobs.filter(j=>j.floors===floors);
  assert.equal(new Set(slots.map(j=>j.style)).size,24);
  for(const name of ['bar','wing','court','t','bay','annex'])
   assert.equal(slots.filter(j=>j.outline===name).length,4);
 }
 assert.throws(()=>schedule(-1));
});

test('Тип восстанавливается по вершинам, при смене зерна меняются размеры',()=>{
 const slots=schedule(371000);
 const first=slots.map(s=>dimensions(s.outline,s.seed));
 assert.deepEqual(first,slots.map(s=>dimensions(s.outline,s.seed)));
 assert.ok(new Set(first.map(g=>[g.width,g.depth].join())).size>=44);
 for(const name of new Set(slots.map(s=>s.outline))){
  const cases=slots.filter(s=>s.outline===name);
  assert.ok(cases.every(s=>JSON.stringify(dimensions(name,s.seed))!==JSON.stringify(dimensions(name,s.seed+10000))));
  for(let i=0;i<200;i++){
   const {width,depth,points}=dimensions(name,i);
   const pts=points.map(([x,y])=>[x*width,y*depth]);
   assert.equal(classify(pts),name);
   assert.ok(pts.flat().every(x=>Math.abs(x*20-Math.round(x*20))<1e-8));
  }
 }
 assert.throws(()=>dimensions('unknown',1));
 assert.throws(()=>classify([[0,0],[1,0],[1,1]]));
});
