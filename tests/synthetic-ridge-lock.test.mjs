import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import test from 'node:test';
import assert from 'node:assert/strict';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
const make=c=>geometryOnly(lib,{...lib.pedimentExample,...c});
const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-7,x+' vs '+y);
const rows=h=>h.walls.map(w=>w.openings);
test('Три оси задней стены и обратная координата конька',()=>{
 const original=make({}),fixed=rows(original);
 for(const fold of [0,.45])for(const [anchor,u] of Object.entries({wall:8,wing:4.5,door:11.2})){
  const h=make({fixed,fold,ridgeLock:{wall:2,anchor}});
  near(h.c.ridgeAt,1-u/16);
  near(h.composition.walls[2].gable.u,u);
  near(h.composition.walls[0].gable.u,16-u);
  assert.deepEqual(rows(h),fixed);
  assert.deepEqual(h.blocks,original.blocks);
  assert.deepEqual(h.planes,make({ridgeAt:h.c.ridgeAt,fold}).planes);
 }
});
test('Закреплённая дверь смещена относительно площадки',()=>{
 const fixed=rows(make({})),openings=fixed[2],exit=openings.find(o=>o.kind==='exit');
 exit.u-=.12;
 for(const config of [{fixed},{keep:[{wall:2,openings}]}]){
  const h=make({...config,ridgeLock:{wall:2,anchor:'door'}});
  near(h.composition.walls[2].gable.u,exit.u);
  assert.deepEqual(h.walls[2].openings,openings);
 }
});
test('Невыполнимая привязка требует явного отказа',()=>{
 for(const bad of [{anchor:'wing',wall:0},{anchor:'door',wall:1},{anchor:'wall',wall:1},
  {anchor:'wall',wall:5},{anchor:'door',wall:2,index:7},{wall:2,anchor:'wall',other:true},{}])
  assert.throws(()=>make({ridgeLock:bad}),/Привязка/);
 assert.throws(()=>make({roof:'hip',ridgeLock:{wall:0,anchor:'door'}}),/Привязка/);
 assert.throws(()=>make({entryAt:.16,ridgeLock:{wall:0,anchor:'door'}}),/Привязка/);
});
test('Выбор двери на двух этажах и отказ при неоднозначности',()=>{
 const c={deck:'both'},ridgeLock={wall:0,anchor:'door'};
 assert.throws(()=>make({...c,ridgeLock}),/номер двери/);
 const fixed=rows(make(c));
 const exit=fixed[0].find(o=>o.kind==='exit');
 exit.u+=.04;
 fixed[0].reverse();
 const h=make({...c,fixed,ridgeLock:{...ridgeLock,index:1}});
 near(h.metrics.ridgeLock.u,exit.u);
});
test('Косая стена, привязка совместно с подбором высоты',()=>{
 const c={plan:'bar',points:[[0,0],[1,0],[1,.7],[.25,1],[0,1]],wings:[],decks:[],
  ridgeLock:{wall:2,anchor:'wall'},roofView:{azimuth:90,elevation:15,target:.2}};
 const h=make(c);
 near(h.c.ridgeAt,.625);
 near(h.composition.walls[2].gable.u,h.walls[2].length/2);
 assert.ok(h.metrics.roofView.search.candidates.length>1);
});
