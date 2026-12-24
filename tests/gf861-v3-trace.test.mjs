import test from 'node:test';
import assert from 'node:assert/strict';
import {verifyBatch,verifyPatchRound} from '../tools/hybrid/gf861/v3/analysis/verify.mjs';

test('mismatched and repeated niche proposals are detected without running the engine',()=>{
 const batch={rank:Array(36).fill({utility:1}),dsls:Array.from({length:36},(_,style)=>({style}))};
 assert.doesNotThrow(()=>verifyBatch(batch));
 batch.dsls[35]=batch.dsls[0];
 assert.throws(()=>verifyBatch(batch),/duplicate/);
 batch.dsls.pop();
 assert.throws(()=>verifyBatch(batch));
});

test('rejects a future parent and an edit outside its logged delta',()=>{
 const trials=[1,2,3].map(slot=>({slot,dsl:{style:slot},result:{ok:true},eligible:true}));
 const actions=trials.map(({slot})=>({base:slot,changes:{style:10+slot}}));
 for(const [i,p] of actions.entries())trials.push({slot:i+4,patch:p,dsl:{...p.changes}});
 const log={actions,parents:[1,2,3],choices:[0,1,2]};
 assert.doesNotThrow(()=>verifyPatchRound(trials,log,3));
 trials[3].dsl.style=42;
 assert.throws(()=>verifyPatchRound(trials,log,3));
 trials[3].dsl.style=11;
 actions[0].base=4;
 assert.throws(()=>verifyPatchRound(trials,log,3));
});
