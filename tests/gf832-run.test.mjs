import {test} from 'node:test';
import assert from 'node:assert/strict';
import {propose32,orders,measure,read,prior,enrich,menu} from '../tools/hybrid/gf832/run.mjs';

test('same candidates except for the baseline, ties follow rule, empty menus',()=>{
 assert.deepEqual(orders({baseline:1,rows:[{rule:2},{rule:3},{rule:1}]},[{ok:.5},{ok:.5},{ok:.8}]),
 {old:[0],rule:[1,0,2],net:[2,1,0]});
 assert.deepEqual(orders({baseline:0,rows:[]},[]),{old:[],rule:[],net:[]});
 assert.throws(()=>orders({baseline:0,rows:[]},[{ok:.3}]));
});

test('development railing remains in place after widening and proposal ignores later labels',async()=>{
 const {panel}=await import('../tools/hybrid/gf831/base.mjs');
 const item=panel().find(i=>i.id==='671-h42');
 const old=read('outputs/gf831/old/'+item.id+'.json');
 const seen=prior(enrich(item,menu(item)).rows,old.rows);
 assert(old.rows.length>seen.length);
 const restricted={...old,rows:old.rows.map((r,i)=>{
  if(seen.includes(i))return r;
  return new Proxy(r,{get(){throw Error('Read past the two attempts');}});
 })};
 const doc=propose32(item,restricted);
 const row=doc.rows.find(r=>!r.adjust&&r.repair?.local32?.rail);
 assert(row);
 assert(!('ok' in row));
 assert.equal(measure(item,{...doc,rows:[row]}).rows[0].ok,true);
});
