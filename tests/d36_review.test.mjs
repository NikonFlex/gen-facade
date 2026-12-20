import test from 'node:test';
import assert from 'node:assert/strict';
import {schedule,result} from '../tools/hybrid/fresh/d36_pairs.mjs';
import {report} from '../tools/hybrid/fresh/d36_review.mjs';

test('only offered alternatives enter the denominator, separated by factor',()=>{
 const responses=schedule(783).map((p,i)=>{
  const code=i%2?'a':'skip';
  return {...p,ms:1000,views:[0],code,selection:result(p,code)};
 });
 const r=report({role:'lay',seed:783,study:'D36-v1',responses});
 assert.equal(r.pages.length,12);
 const sum=k=>r.counts.reduce((s,v)=>s+v[k],0);
 assert.equal(sum('shown'),24);
 assert.equal(sum('decided'),12);
 assert.equal(sum('won'),6);
 for(const p of r.pages)assert.equal(p.images.length,2);
});
