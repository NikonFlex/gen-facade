import {test} from 'node:test';
import assert from 'node:assert/strict';
import {select,firstPair,masked} from '../tools/hybrid/gf833/data.mjs';
test('reserve excludes previous outlines and keeps all unique primary slots before replacing',()=>{
 const make=(key,shape='t')=>({key,shape});
 const prev=['x'];
 const slots=[make('x'),make('b'),make('b','bar')];
 const backups=[make('b'),make('z','bar'),make('c')];
 assert.deepEqual(select(prev,slots,backups).map(d=>d.key),['c','b','z']);
 assert.throws(()=>select(prev,slots,backups.slice(1,2)));
});
test('second real check follows a refusal, success stops and empty list still computes base',()=>{
 const rows=[2,1,0].map(rule=>({rule,extra:0,changes:[[0,rule]],features:{}}));
 const item={id:'a',key:'k'};
 const seen=[];
 const fake=(_,doc)=>{
  seen.push(doc.rows.length);
  return {...doc,base:{a:80},rows:doc.rows.map(r=>({...r,ok:r.rule!==2,reason:r.rule===2?'geometry':''}))};
 };
 const out=firstPair(item,{rows},fake);
 assert.deepEqual(out.indices,[0,1]);
 assert.equal(out.rows[2],null);
 assert.deepEqual(firstPair(item,{rows:rows.slice(1)},fake).indices,[0]);
 assert.deepEqual(firstPair(item,{rows:[]},fake).indices,[]);
 assert.deepEqual(seen,[1,1,1,0]);
});
test('location ablation keeps the same width, strips labels and leaves the original intact',()=>{
 const r={features:{z:3,loc_a:1}};
 assert.deepEqual(masked(r,'control').features,{z:3,loc_a:0});
 assert.deepEqual(masked(r,'old').features,{z:3});
 assert.equal(r.features.loc_a,1);
 assert.throws(()=>masked({...r,ok:true},'net'));
});
test('the replay loads the reserve only for duplicate contours',()=>{
 let calls=0;
 const reserve=()=>{calls++;return [{key:'b'}];};
 assert.deepEqual(select([],[{key:'a'}],reserve),[{key:'a'}]);
 assert.equal(calls,0);
 assert.deepEqual(select(['a'],[{key:'a'}],reserve),[{key:'b'}]);
 assert.equal(calls,1);
});
