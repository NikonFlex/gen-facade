import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runTask,choose} from '../tools/hybrid/gf861/v3/exam.mjs';
import {intents} from '../tools/hybrid/gf861/v3/corpus.mjs';
const read=f=>JSON.parse(readFileSync('outputs/gf861-v3/'+f+'.json'));
test('one candidate per latent niche, no simulator',()=>{
 const s=Array.from({length:36},(_,i)=>({utility:i}));
 assert.deepEqual(choose(s),[35,34,33,32,31,30,29,28,27]);
});
test('a syntactically invalid proposal still costs one slot; no grader label to the repair model',async()=>{
 const house=read('mini').houses[0],{graph,rows}=read('train/'+house.id);
 const seen=[];
 const ctx={house,graph,cache:new Map(),brief:{id:'classic'}, infer:async req=>{
  seen.push(req);
  return {ms:1,choices:[0,1,2],predictions:[]};
 }};
 const dsls=rows.slice(0,36).map(r=>r.dsl);dsls[0]={};
 const init={dsls,intent:intents.light,rank:dsls.map((_,i)=>({utility:i})),times:{}};
 const a=await runTask(ctx,'a',init);
 assert.equal(a.trials.length,9);assert.equal(a.trials[0].result.calls,0);
 assert.equal(a.trials[0].result.ok,false);assert.equal(seen.length,0);
 const c=await runTask(ctx,'c',init);
 assert.equal(c.trials.length,9);assert.equal(seen.length,2);
 assert.deepEqual(c.trials.slice(0,3).map(t=>t.dsl),a.trials.slice(0,3).map(t=>t.dsl));
 for(const [i,req] of seen.entries()){
  assert.ok(!('brief' in req));assert.deepEqual(req.intent,intents.light);
  assert.ok(req.parents.every(t=>t.slot<=3*(i+1)&&t.passport.failedChecks.every(k=>['livingLux','wide'].includes(k))));
 }
});
