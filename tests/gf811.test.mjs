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
import {decorFlags} from '../tools/hybrid/gf811/decor.mjs';
test('The same code elsewhere cannot conceal missing wall detail or tight shutters',()=>{
 const make=(u,wall,opening)=>({walls:[{length:5},{length:4}],decor:{parts:[
  {wall:0,id:20},{wall,id:20},{wall:1,id:47,opening,points:[[u,1],[2,2]]}
 ]}});
 const base=make(.325,1,1);
 assert.deepEqual(decorFlags(base,make(.325,1,1)),[]);
 assert.deepEqual(decorFlags(base,make(.2,1,1)),[]);
 assert.deepEqual(decorFlags(base,make(.125,0,1)).map(x=>x.kind).sort(),['lost','shutter']);
 assert.deepEqual(decorFlags(base,make(.325,1,2)).map(x=>x.kind).sort(),['added','lost']);
});
import {fallback,summary} from '../tools/hybrid/gf811/score.mjs';
test('The review queue cannot count as automatic success or borrow a fifth action',()=>{
 const base={lux:200,a:90,garden:false};
 const doc={base,actions:[1,2,3,5].map(code=>({code,x:{delta:1,shift:0},issues:code===1?[{}]:[],outside:[]})),
  replies:Object.fromEntries([1,2,3,5].map(code=>[code,{lux:code===5?200:250,ok:true,a:90,garden:true}]))};
 const run={trace:[{code:1},{code:2},{code:5}]};
 const result=fallback(doc,run,10,{1:[],2:[{kind:'lost'}],5:[]});
 assert.equal(result.pick,5);
 assert.equal(result.s,30);
 assert.equal(summary([result]).full,0);
 assert.throws(()=>fallback(doc,run,10,{}));
});
