import {test} from 'node:test';
import assert from 'node:assert/strict';
import {schedule,result} from '../tools/hybrid/fresh/d36_pairs.mjs';
import {summary} from '../tools/hybrid/fresh/d36_votes.mjs';

function example(seed,role,code){
 const responses=schedule(seed).map(p=>({...p,ms:1000,views:[0,1],code,selection:result(p,code)}));
 return {study:'D36-v1',role,seed,responses};
}
test('report groups separately and protect abstentions',()=>{
 const rows=summary([example(7,'pro','reject'),example(8,'lay','skip'),example(9,'pro','tie')]);
 assert.equal(rows.reduce((n,r)=>n+r.reject,0),12);
 assert.equal(rows.filter(r=>r.role==='lay').reduce((n,r)=>n+r.skip,0),12);
 assert.equal(rows.reduce((n,r)=>n+r.tie,0),12);
 assert.equal(rows.reduce((n,r)=>n+r.first+r.second,0),0);
});
test('reject duplicate sessions, wrong schedule, missing view, and forged winner',()=>{
 const x=example(33,'pro','a');
 assert.throws(()=>summary([x,x]));
 assert.throws(()=>summary([{...x,seed:32}]));
 for(const change of [{selection:null},{views:[]},{a:'unknown'},{white:!x.responses[0].white}]){
  const y=structuredClone(x);
  Object.assign(y.responses[0],change);
  assert.throws(()=>summary([y]));
 }
});
test('retain position, viewing time and changes of view without discarding answers',async()=>{
 const {audit}=await import('../tools/hybrid/fresh/d36_votes.mjs');
 const x=example(33,'pro','a');
 x.responses[0].views=[1];
 assert.deepEqual(audit(x),{seed:33,role:'pro',a:12,b:0,singleView:1,ms:12000});
});
