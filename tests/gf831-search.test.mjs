import {test} from 'node:test';
import assert from 'node:assert/strict';
import {directions,orders,propose} from '../tools/hybrid/gf831/search.mjs';
test('mirror or translate a pair, keeping axes over both floors',()=>{
 const offsets=directions([1,4,1],5);
 assert(!directions([1,2.5,4],5).flat().some(n=>Object.is(n,-0)));
 assert(offsets.some(d=>d.join()==='5,-5,5'));
 assert(offsets.some(d=>d.join()==='-10,-10,-10'));
 assert(offsets.every(d=>d[0]===d[2]));
 assert.equal(new Set(offsets.map(String)).size,offsets.length);
});
test('order by rule or admission, including ties and empty lists',()=>{
 const rows=[{rule:2},{rule:3},{rule:1}];
 assert.deepEqual(orders(rows,[{ok:.2},{ok:.2},{ok:.7}]),{rule:[1,0,2],net:[2,1,0]});
 assert.throws(()=>orders(rows,[]));
 assert.throws(()=>orders(rows,[{ok:0},{ok:NaN},{ok:1}]));
 assert.deepEqual(orders([],[]),{rule:[],net:[]});
});
test('development smoke preserves checks and cannot see untried labels',async()=>{
 const {development,oldDoc,projectFor,menu,enrich,prior}=await import('../tools/hybrid/gf831/base.mjs');
 const item=development().find(i=>i.id==='651-h13'),doc=oldDoc(item.id);
 const clean=enrich(item,menu(item));
 const seen=prior(clean.rows,doc.rows);
 const d=propose(item,doc);
 assert(d.rows.length<=8&&d.rows.length>0);
 for(const r of d.rows){
  assert(r.adjust&&!('ok'in r)&&!('reason'in r));
  assert(Object.values(r.features).every(Number.isFinite));
  assert.equal(projectFor(item.project,r).input.fixed.length,item.project.input.fixed.length);
 }
 for(const [i,row] of doc.rows.entries())if(!seen.includes(i)){row.ok=true;row.reason='';}
 assert.deepEqual(propose(item,doc),d);
});
