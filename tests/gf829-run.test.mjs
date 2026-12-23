import test from 'node:test';
import assert from 'node:assert/strict';
import {orders, verifyMenu} from '../tools/hybrid/gf829/run.mjs';

const rows=[{extra:1,rule:5},{extra:0,rule:1},{extra:0,rule:2},{extra:0,rule:2}];
const scores=[.99,.9,.8,.1].map(ok=>({ok,decor:0.1}));

test('one budget and deterministic ties, no choice for empty menu',()=>{
 assert.deepEqual(orders(rows,scores),{rule:[2,3,1,0],net:[1,2,3,0]});
 assert.deepEqual(orders([],[]),{rule:[],net:[]});
 assert.throws(()=>orders(rows,scores.slice(1)));
 assert.throws(()=>orders(rows,scores.map(s=>({...s,decor:1.1}))));
 assert.throws(()=>orders(rows,scores.map(s=>({...s,ok:NaN}))));
});
test('refuse label leakage and disallowed proposal material before ranking',()=>{
 const doc={rows:[{extra:0,changes:[[0,0]],cm:10,shifts:[0],repair:null,rule:0,features:{x:1}}]};
 verifyMenu(doc);
 assert.throws(()=>verifyMenu({...doc,base:{}}));
 for(const field of ['reason','ok','hash','a','flags','loss']){
  assert.throws(()=>verifyMenu({rows:[{...doc.rows[0],[field]:0}]}));
 }
});
