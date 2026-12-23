import test from 'node:test';
import assert from 'node:assert/strict';
import {catalogue} from '../tools/hybrid/gf91/data.mjs';
import {evaluateOrders,validateList} from '../tools/hybrid/gf91/eval.mjs';
import {select} from '../tools/hybrid/gf91/panel.mjs';

test('skip all historical and within-panel repeats before choosing the requested count',()=>{
 const rows=['old','one','old','one','two','three'].map(key=>({key}));
 assert.deepEqual(select(rows,new Set(['old']),2).map(r=>r.key),['one','two']);
});

const actions=catalogue('brick');
const groups=actions.map((a,i)=>({...a,alias:i===1?0:i}));
const job={goal:5,material:'brick',locked:true};
const legal=[0,2,4,8].map(i=>actions[i]);

test('check four distinct inputs, locked scope and finish before execution',()=>{
 validateList(groups,job,legal);
 const replace=a=>[legal[0],a,...legal.slice(2)];
 assert.throws(()=>validateList(groups,job,legal.slice(1)));
 assert.throws(()=>validateList(groups,{...job,locked:false},replace(actions[1])));
 assert.throws(()=>validateList(groups,job,replace(actions[5])));
 assert.throws(()=>validateList(groups,job,replace({...actions[2],theme:3})));
});

test('same cache, independent refusal accounting, stop on joint success',()=>{
 const doc={base:{lux:100},groups};
 const cases=[{job,methods:{net:legal,top:legal}}];
 let count=0;
 const measure=a=>{
  count++;
  if(a.scope===0)return {ok:false,reason:'geometry'};
  return {ok:true,lux:105,outside:[],finish:{brick:100}};
 };
 const result=evaluateOrders(doc,cases,measure,JSON.stringify);
 assert.equal(count,2);
 assert.equal(result.unique,2);
 assert.deepEqual(result.traces[0].net,result.traces[0].top);
 assert.equal(result.traces[0].net.length,2);
});

test('diagnostic sweep follows all frozen trials and reuses measurements without extra attempts',async()=>{
 const {complete}=await import('../tools/hybrid/gf91/eval.mjs');
 const doc={base:{lux:100},groups};
 const cases=[{job,methods:{net:legal,top:legal}}];
 const calls=[];
 const measure=a=>{
  calls.push(a);
  return {ok:false,reason:a.material};
 };
 const {experiment,diagnostic}=complete(doc,cases,measure,JSON.stringify);
 assert.deepEqual(calls.slice(0,4),legal);
 assert.equal(experiment.unique,4);
 assert.equal(experiment.traces[0].top.length,4);
 assert.equal(calls.length,60);
 assert.equal(diagnostic.unique,60);
 assert.equal(diagnostic.outcomes.wood.length,20);
});
