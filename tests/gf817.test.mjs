import test from 'node:test';
import assert from 'node:assert/strict';
import {solveRow} from '../tools/hybrid/gf817/rows.mjs';
import {extend} from '../tools/hybrid/gf817/scan.mjs';

test('joint move keeps paired windows centred and the pier wide enough',()=>{
 const row=[1.6,3.6].map(u=>({kind:'window',u,b:.5,t:2.5,width:1.6,panes:2}));
 const wall={index:0,openings:row,length:5.2,margins:[.45,.45]};
 const rooms=[{wall:0,from:0,to:5.2,floor:1,use:'living'}];
 const h={c:{level:3,rooms,floors:1},r:{axisTolerance:.15,pier:.4}};
 const env=row.map(()=>({side:.2,top:0}));
 const plans=solveRow(h,wall,env,row.map(o=>({...o,width:1.8})));
 assert.ok(plans.length);
 for(const [a,b] of plans){
  assert.ok(a.u<1.6&&b.u>3.6);
  assert.ok(Math.abs(a.u+b.u-5.2)<1e-7);
  assert.ok(b.u-a.u>=2.2-1e-7);
 }
 assert.deepEqual(solveRow(h,wall,env,row.map(o=>({...o,width:2.3}))),[]);
 assert.equal(row[0].u,1.6);
});

test('reject stale controls before attempting an extension',()=>{
 assert.throws(()=>extend({id:'541-h13'},{id:'551-h13'}),/control/);
});
