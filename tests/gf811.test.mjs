import test from 'node:test';
import assert from 'node:assert/strict';
import {linked,reviewable,otherRooms} from '../tools/hybrid/gf811/menu.mjs';

const win=(u,b,width=1)=>({kind:'window',u,b,t:2.4,width,panes:2});
const base={input:{level:3,fixed:[[win(1,.4),win(4,.9,1.2),{...win(7,0),kind:'entry'}],
 [win(2,.9,1.2),win(6,1.5,.7)]],rooms:[
 {id:'a',floor:1,wall:0,from:0,to:2,use:'living'},
 {id:'b',floor:1,wall:0,from:2,to:5,use:'bedroom'},
 {id:'c',floor:1,wall:1,from:0,to:3,use:'kitchen'},
 {id:'d',floor:1,wall:1,from:3,to:7,use:'bath'}]},yard:{}};
test('Head alignment propagates across types and rows, keeping doors fixed',()=>{
 const first=structuredClone(base);
 first.input.fixed[0][0].t=2.5;
 const p=linked(base,first,false);
 assert.deepEqual(p.input.fixed.map(xs=>xs.map(o=>o.t)),[[2.5,2.5,2.4],[2.5,2.5]]);
 assert.deepEqual(otherRooms(base,p),['b','c','d']);
 assert.equal(first.input.fixed[0][1].t,2.4);
 assert.equal(base.input.fixed[0][0].t,2.4);
});
test('Only partial mirror loss can be sent for review',()=>{
 const m={rule:'симметрия',before:.65,after:.64};
 assert.ok(reviewable([m],.2,.2));
 for(const issues of [[],[m,{rule:'верх'}],[{...m,before:1}],[{...m,after:0}],[{...m,before:NaN}]])
  assert.equal(reviewable(issues,.2,.2),false);
 assert.equal(reviewable([m],.2,.21),false);
});
import {selectPairs} from '../tools/hybrid/gf811/blind.mjs';
test('The blind set balances strata without repeating homes',()=>{
 const pool=['line','mirror','clean'].flatMap(group=>[1,2,3,4].map(id=>({id,group,wall:1,code:5})));
 const picked=selectPairs(pool,1);
 assert.equal(picked.length,3);
 assert.equal(new Set(picked.map(x=>x.id)).size,3);
 assert.deepEqual(selectPairs(pool.toReversed(),1),picked);
 assert.throws(()=>selectPairs(pool,2));
});
