import test from 'node:test';
import assert from 'node:assert/strict';
import {category,plan,trace} from '../tools/hybrid/gf830/run.mjs';

const rows=[0,1,2,3].map(i=>({changes:[[0,0],...(i===3?[[1,0]]:[])],extra:+(i===3),rule:8-i,
 repair:i===2?{fold:true}:null,cm:10,features:{x:1},shifts:i===3?[0,0]:[0]}));
const scores={first:0,blind:[99,4,0,1],
 feedback:{decor:[99,1,1,5],geometry:[5,0,0,0],privacy:[0,0,1,2],light:[6,5,4,4],other:[1,1,1,1]}};

test('Freeze alternate branches before seeing results',()=>{
 const p=plan(rows,scores);
 assert.equal(p.first,0);
 assert.deepEqual(p.second.decor,{static:1,rule:2,blind:1,feedback:3});
 assert.deepEqual(p.second.light,{static:1,rule:3,blind:1,feedback:1});
 assert.throws(()=>plan([{...rows[0],ok:false},...rows.slice(1)],scores));
 assert.throws(()=>plan(rows,{...scores,first:1}));
 assert.throws(()=>plan(rows,{...scores,blind:[0,1,NaN,0]}));
});
test('Use only the first rejection, stop at success or exhaustion',()=>{
 const p=plan(rows,scores);
 assert.equal(category('обзор; геометрия'),'privacy');
 assert.equal(category('Потеря света при учёте теней'),'light');
 assert.deepEqual(trace(p,{ok:false,reason:'Изменился состав прежнего декора'}),p.second.decor);
 assert.deepEqual(trace(p,{ok:true}),{static:-1,rule:-1,blind:-1,feedback:-1});
 assert.throws(()=>trace(p,{ok:false,reason:''}));
 for(const n of [0,1]){
  const feedback=Object.fromEntries(Object.keys(scores.feedback).map(k=>[k,Array(n).fill(0)]));
  const order=plan(rows.slice(0,n),{first:n-1,blind:Array(n).fill(1),feedback});
  assert.equal(order.first,n-1);
  assert.deepEqual(trace(order,n?{ok:false,reason:'x'}:undefined),{static:-1,rule:-1,blind:-1,feedback:-1});
 }
});
test('Importing run first preserves GF8.27 engine hooks',async()=>{
 const {projectFor}=await import('../tools/hybrid/gf829/data.mjs');
 const base={input:{fixed:[[{kind:'window',width:1,u:2}]]}};
 const p=projectFor(base,{cm:5,changes:[[0,0]],shifts:[-1]});
 assert.equal(p.input.fixed[0][0].width,1.05);
 assert.equal(p.input.fixed[0][0].u,1.975);
});
