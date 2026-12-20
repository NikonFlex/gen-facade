import test from 'node:test';
import assert from 'node:assert/strict';
import {homes,validate} from '../tools/hybrid/fresh/volumes.mjs';

test('six distinct studies, exterior openings and one entrance',()=>{
 assert.equal(homes.length,6);
 for(const h of homes){
   validate(h);
   assert.equal(h.cards.length, h.id===6 || h.id===2?3:4);
   const broken=structuredClone(h);
   broken.parts.flatMap(p=>p.rows.flat()).find(Boolean)[0]=-1;
   assert.throws(()=>validate(broken),/край/);
 }
});
test('shared edges, pitch, levels, courtyard and clear passage',()=>{
 const [l,u,s,t,b,o]=homes.map(h=>h.parts);
 assert.notEqual(l[0].roof[1],.5);
 assert.equal(u[2].x-u[1].X,7);
 assert.equal(s[1].y-s[0].y,1.5);
 assert.equal(t[0].rows[0][0][0],t[0].rows[0].find(o=>o[2]>3&&o[0]===3)[0]);
 assert.equal(b[0].Y,b[2].y);
 assert.equal(b[1].x-b[0].X,4);
 assert.equal(o[0].points.length,8);
});
test('a window through a joint is rejected',()=>{
 const h=structuredClone(homes[1]);
 h.parts[0].rows[0].push([1.5,1,.6,2.4,1,'window']);
 assert.throws(()=>validate(h),/примыкание/);
});
test('the design choices are in the model, including cases with unequal axes',()=>{
 const [l,u,s,t,b,o]=homes.map(h=>h.parts);
 const openings=p=>p.rows.flat();
 const exits=p=>openings(p).filter(v=>v[5]==='exit');
 assert.equal(exits(l[0]).length+exits(l[1]).length,2);
 assert.equal(l[0].rows[0][0][0],(l[0].X-l[0].x)/2);
 assert.ok(Math.abs((l[0].X-l[0].x)*l[0].roof[1]-2.1)<1e-8);
 assert.equal(u[1].Z-u[1].z,6);
 assert.equal(u[1].rows[1][1][5],'exit');
 assert.equal(u[2].rows[3][0][5],'exit');
 assert.deepEqual(s.map(p=>p.rows[0][0][3]+p.y),[2.55,4.05]);
 const [main,rear]=t;
 const axis=main.x+main.rows[0][0][0];
 assert.equal(axis,main.x+(main.X-main.x)*main.roof[1]);
 assert.equal(axis-(rear.x+rear.X)/2,.75);
 assert.equal(b[0].Z-b[2].Z,2);
 assert.equal(b[2].z-b[0].z,2);
 assert.equal(openings(o[0]).length,7);
 for(const [,w,low,top] of openings(o[0]))assert.deepEqual([w,low,top],[2.85,.45,2.55]);
});
test('steps and posts do not occupy opening approaches',()=>{
 for(const [index,box] of [[1,[3.30,3.44,.89,1.03]],[2,[-3,0,3,4.8]]]){
  const h=structuredClone(homes[index]);
  h.forecourt={obstacles:[box]};
  assert.throws(()=>validate(h),/подход/);
 }
});
