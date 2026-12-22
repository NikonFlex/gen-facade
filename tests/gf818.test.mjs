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

import {openings} from '../tools/hybrid/gf818/views.mjs';
test('flower labels keep original opening indices and do not leak across walls',()=>{
 const h={decor:{parts:[{wall:0,opening:1,id:54},{wall:0,opening:1,id:54}]},
  walls:[0,1].map(()=>({openings:[{kind:'entry'},{kind:'window',u:1,b:.9,width:1}]}))};
 assert.deepEqual(openings(h,0),[{u:1,b:.9,width:1,yes:true}]);
 assert.equal(openings(h,1)[0].yes,false);
});

import {withoutBoxes} from '../tools/hybrid/gf818/paired.mjs';
test('paired rendering removes only planters and does not edit the source house',()=>{
 const house={decor:{parts:[{id:54},{id:44}]}};
 assert.deepEqual(withoutBoxes(house).decor.parts,[{id:44}]);
 assert.equal(house.decor.parts.length,2);
});

import {checkFront,localOnly} from '../tools/hybrid/gf818/review.mjs';
test('tiny visible remnants do not count as a light entrance, new rooms require scope',()=>{
 assert.equal(checkFront({area:45,main:1e-14}).visible,false);
 assert.equal(checkFront({area:45,main:24}).visible,true);
 assert.equal(localOnly(['1-3'],['1-3','1-4']),false);
 assert.equal(localOnly(['1-3'],[]),true);
});
