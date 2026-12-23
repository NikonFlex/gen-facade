import {test} from 'node:test';
import assert from 'node:assert/strict';
import {initial,prior} from '../tools/hybrid/gf831/base.mjs';
test('fold after refusal, do not inspect later results',()=>{
 const rows=[0,1,2].map(i=>({changes:[[0,1]],extra:0,repair:i===2?{fold:true}:null,features:{decor_shutter_parts:5},rule:5-i}));
 const first={ok:false,reason:'Изменился состав прежнего декора'};
 assert.deepEqual(initial(rows,first),[0,2]);
 assert.deepEqual(initial(rows,{ok:true}),[0]);
 assert.deepEqual(initial([],undefined),[]);
 assert.deepEqual(prior(rows,[first,{ok:true},{ok:false,reason:'x'}],4),[0,2,1]);
 assert.throws(()=>initial([{...rows[0],ok:false}],first));
});
