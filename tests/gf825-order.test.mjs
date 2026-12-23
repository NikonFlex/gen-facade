import test from 'node:test';
import assert from 'node:assert/strict';
import {lock} from '../tools/hybrid/gf825/order.mjs';

test('lock requires unlabeled menus, matched houses and finite predictions',()=>{
 const items=[{id:'one',key:'a'},{id:'empty',key:'b'}];
 const docs=[{...items[0],rows:[{rule:2},{rule:3}]},{...items[1],rows:[]}];
 const scores={one:[.5,.5],empty:[]};
 const run=(s=scores)=>lock(items,s,id=>docs.find(d=>d.id===id));
 assert.deepEqual(run().one,{direct:[0,1],rule:[1,0],net:[0,1]});
 assert.deepEqual(run().empty.net,[]);
 assert.throws(()=>run({...scores,more:[]}));
 assert.throws(()=>run({...scores,one:[1,NaN]}));
 docs[0].rows[0].ok=false;
 assert.throws(()=>run());
});
