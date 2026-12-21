import {test} from 'node:test';
import assert from 'node:assert/strict';
import {summarize} from '../tools/hybrid/fresh/bench22/summary.mjs';
function candidate(fixed){
 return {ids:[174],coverage:.5,vertical:1,regular:1,windows:fixed?17:12,area:.2,conflicts:0,skips:4,overlaps:0};
}
const rows=[0,1].map(fixed=>({fixed,i:0,batch:Array.from({length:5},()=>candidate(fixed))}));
test('Контроли журналов',()=>{
 assert.throws(()=>summarize([...rows,rows[0]],1));
 assert.throws(()=>summarize(rows.slice(1),1));
 const changed=structuredClone(rows);
 changed[1].batch[3].vertical=.001;
 assert.throws(()=>summarize(changed,1));
 const edited=structuredClone(rows);
 edited[0].batch[1].ids.push(999);
 assert.throws(()=>summarize(edited,1));
});
test('Отказы сохраняются и не улучшают частоты',()=>{
 const changed=structuredClone(rows);
 changed[0].batch[0]={error:'отказ'};
 changed[1].batch=Array(5).fill({error:'отказ'});
 const [free,locked]=summarize(changed,1);
 assert.equal(free.all.n,4);
 assert.equal(free.first.pick[1],1);
 assert.equal(locked.all.n,0);
 assert.equal(locked.errors['отказ'],5);
 assert.equal(locked.emptyPlans,1);
});
