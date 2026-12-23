import test from 'node:test';
import assert from 'node:assert/strict';
import {foldRetry} from '../tools/hybrid/gf830/fold.mjs';

test('prefer folding only for decor refusal on shuttered walls without reading labels',()=>{
 const rows=[null,null,{fold:true},{fold:true}].map((repair,i)=>({
  repair,features:{decor_shutter_parts:16},rule:5-i,extra:+(i===2)
 }));
 assert.equal(foldRetry(rows,0,'decor',1),3);
 assert.equal(foldRetry(rows,0,'privacy',1),1);
 assert.equal(foldRetry(rows,2,'decor',1),1);
 rows[0].features.decor_shutter_parts=0;
 assert.equal(foldRetry(rows,0,'decor',1),1);
 assert.equal(foldRetry([], -1,null,-1),-1);
 assert.throws(()=>foldRetry([...rows,{ok:true}],0,'decor',1));
});
