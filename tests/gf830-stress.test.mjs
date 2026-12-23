import {test} from 'node:test';
import assert from 'node:assert/strict';
import {branches,aggregate} from '../tools/hybrid/gf830/stress.mjs';
test('each hypothetical refusal leaves the original ranking of other moves intact',()=>{
 const rows=[3,2,1].map(rule=>({rule,cm:10,repair:null,extra:0,changes:[[0,1]],shifts:[0],features:{}}));
 const feedback=Object.fromEntries(['decor','light','privacy','geometry','other'].map(c=>[c,[0,0,1]]));
 const logits=rows.map((r,first)=>({first,blind:[0,1,1],feedback}));
 const orders=branches(rows,logits);
 assert.deepEqual(orders.map(o=>o.second.light.static),[1,0,0]);
 assert.deepEqual(orders.map(o=>o.second.decor.feedback),[2,2,0]);
 assert.throws(()=>branches(rows,logits.toReversed()));
 assert.throws(()=>branches(rows.map(r=>({...r,ok:true})),logits));
});
test('equal weight per house even with correlated first refusals',()=>{
 const row=(id,feedback)=>({id,success:{static:false,blind:false,rule:true,feedback}});
 const s=aggregate([row('a',true),row('a',true),row('b',false)]);
 assert.equal(s.houses,2);
 assert.equal(s.methods.feedback.ok,2);
 assert.equal(s.methods.feedback.perHouse,.5);
 assert.equal(s.methods.feedback.rate,2/3);
 assert.equal(aggregate([]).methods.feedback.rate,null);
});
