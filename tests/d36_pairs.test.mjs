import {test} from 'node:test';
import assert from 'node:assert/strict';
import {schedule,result} from '../tools/hybrid/fresh/d36_pairs.mjs';

test('randomized study keeps each pair once, no adjacent repeats or colorless tone pairs',()=>{
 const first=schedule(783);
 assert.deepEqual(first,schedule(783));
 assert.notDeepEqual(first,schedule(784));
 for(let seed=1;seed<=120;seed++){
  const cases=schedule(seed);
  assert.equal(cases.length,12);
  assert.equal(new Set(cases.map(p=>p.id)).size,12);
  assert.equal(cases.filter(p=>p.flip).length,6);
  for(const [i,p] of cases.entries()){
   assert.notEqual(p.home,cases[i-1]?.home);
   if(p.factor==='tone')assert.equal(p.white,false);
   assert.notEqual(p.a,p.b);
  }
 }
});
test('undirected answers are never assigned a winner',()=>{
 for(const item of schedule(403)){
  assert.equal(result(item,'a'),item.a);
  assert.equal(result(item,'b'),item.b);
  for(const code of ['tie','reject','skip'])assert.equal(result(item,code),null);
  assert.throws(()=>result(item,'unknown'));
 }
});
test('factors rotate across houses and non-palette conditions are balanced',()=>{
 const seen=Array.from({length:6},()=>new Set());
 for(let seed=1;seed<500;seed++){
  const cases=schedule(seed);
  assert.equal(cases.filter(p=>p.white).length,5);
  for(const p of cases)seen[p.home-1].add(p.factor);
  const six=cases.filter(p=>p.home===6);
  assert.notDeepEqual([six[0].a,six[0].b].sort(),[six[1].a,six[1].b].sort());
 }
 for(const s of seen)for(const k of ['frames','house','tone'])assert.ok(s.has(k));
});
