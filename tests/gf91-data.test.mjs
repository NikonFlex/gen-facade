import test from 'node:test';
import assert from 'node:assert/strict';
import {openHouse,read} from '../tools/hybrid/gf9/data.mjs';
import {catalogue,describe,sample} from '../tools/hybrid/gf91/data.mjs';

test('five sizes by four scopes with the fixed theme for the requested finish',()=>{
 const actions=catalogue('brick');
 assert.equal(actions.length,20);
 assert.equal(new Set(actions.map(x=>JSON.stringify(x))).size,20);
 assert(actions.every(x=>x.theme===7&&x.material==='brick'&&!!x.dw!==!!x.up));
 assert.throws(()=>catalogue('glass'));
});
test('proposals are unmeasured, aliases cost no probes and the test source stays blind',()=>{
 const item=read('train.json')[0],state=openHouse(item);
 const doc=describe(state);
 assert.equal(doc.groups.length,20);
 assert.ok(doc.groups.every(g=>g.x.every(Number.isFinite)&&!('result' in g)));
 assert.equal(doc.base.hash,read('train/'+item.id+'.json').base.hash);
 let calls=0;
 const r=sample(state,'brick',()=>({ok:false,reason:String(++calls)}));
 assert.equal(r.length,20);
 assert.equal(calls,new Set(doc.groups.map(g=>g.alias)).size);
 for(const [i,g] of doc.groups.entries())assert.deepEqual(r[g.alias],r[i]);
});
