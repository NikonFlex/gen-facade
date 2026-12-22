import test from 'node:test';
import assert from 'node:assert/strict';
import {sample} from '../tools/hybrid/gf818/scan.mjs';

test('sample replaces repeats by nearest same-floor reserve without duplicating homes',()=>{
 const rows=Array.from({length:48},(_,i)=>({id:i,key:String(i),floors:i%2+1}));
 const set=sample(rows,new Set(['0','3']));
 assert.equal(set.length,24);
 assert.deepEqual(set.slice(0,4).map(x=>x.id),[2,1,4,7]);
 assert.equal(new Set(set.map(x=>x.key)).size,24);
 assert.throws(()=>sample(rows,new Set(rows.map(x=>x.key))));
});

import {verifyTrace} from '../tools/hybrid/gf818/audit.mjs';
test('traces keep the prefix, the best full project and a shared four-call budget',()=>{
 const doc={base:{lux:100},reasons:{},actions:[1,2,3,4,5].map(code=>({
  code,result:{ok:true,lux:code===3?103:110,garden:true,a:code*10},x:{shift:0,delta:code}
 }))};
 const run=(pick,...ids)=>({s:100,a:pick*10,pick,trace:ids.map(code=>({code,reason:''}))});
 const initial=run(1,1);
 verifyTrace(doc,5,initial,run(2,1,2,3));
 for(const bad of [run(3,1,2,3),run(2,2),run(2,1,2,2),run(5,1,2,3,4,5)])
  assert.throws(()=>verifyTrace(doc,5,initial,bad));
});

import {reject} from '../tools/hybrid/gf818/style.mjs';
test('flower boxes must appear, cannot consume light, decor or another rule',()=>{
 const original={a:80,flags:[true,false],lux:100};
 const additions=[{kind:'added',id:54,opening:2}];
 const next={...original,flowers:true,japanese:true};
 assert.equal(reject(original,next,additions),'');
 for(const change of [{lux:99},{flags:[false,true]},{flowers:false},{japanese:false}])
  assert(reject(original,{...next,...change},additions));
 for(const f of [{kind:'lost',id:54},{kind:'added',id:56},{kind:'added',id:54,opening:null}])
  assert(reject(original,next,[...additions,f]));
});
