import test from 'node:test';
import assert from 'node:assert/strict';
import {search} from '../tools/hybrid/gf821/run.mjs';

test('skip existing jobs, stop at full S and never use folding for board shutters',()=>{
 const base={s:0,a:90},calls=[];
 const attempt=a=>{
  calls.push(a);
  return {ok:true,s:a.repair?100:50,a:90};
 };
 const r=search(base,'shutters',attempt);
 assert.equal(r.standard.result.s,50);
 assert.equal(r.repair.result.s,100);
 assert.deepEqual(calls.map(x=>x.code),[45,47,45,47,45]);
 assert.equal(r.repair.scale,1);
 assert.equal(search({...base,s:100},'caps',attempt).trials.length,0);
});
test('refusals never displace a valid proposal and ties retain standard mount',()=>{
 const r=search({s:0,a:80},'flowers',a=>a.scale===1?{ok:false,reason:'нет места'}:{ok:true,s:50,a:80});
 assert.equal(r.standard,r.repair);
 assert.equal(r.trials.length,4);
 assert.throws(()=>search({s:0,a:80},'caps',()=>({ok:true,s:100,a:70})));
});
