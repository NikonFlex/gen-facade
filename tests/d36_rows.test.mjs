import {test} from 'node:test';
import assert from 'node:assert/strict';
import {homes} from '../tools/hybrid/fresh/volumes.mjs';
import {profile,review} from '../tools/hybrid/fresh/d36.mjs';
import {series,observe,diagnose,targets} from '../tools/hybrid/fresh/d36_rows.mjs';

test('five equal-area experiments, abstain for the lantern',()=>{
 for(const h of homes){
  if(h.id===6){
   assert.deepEqual(series(h),{});
   assert.equal(diagnose([]).choice,'few');
   continue;
  }
  const v=series(h),original=profile(h,h);
  const target=targets[h.id];
  assert.deepEqual(Object.keys(v),['top','middle','low']);
  const initial=observe(h,target);
  assert.equal(diagnose(initial).choice,'ambiguous');
  for(const [key,x] of Object.entries(v)){
   review(h,x);
   assert.equal(profile(h,x).area,original.area);
   const row=observe(x,target);
   assert.equal(diagnose(row).choice,key);
   assert.equal(diagnose([...row].reverse()).choice,key);
   assert.equal(Math.round(row.reduce((s,[b,t])=>s+b+t,0)*500/row.length),1500);
   assert.deepEqual(row.map(([b,t])=>Math.round((t-b)*1000)),
    observe(v.top,target).map(([b,t])=>Math.round((t-b)*1000)));
  }
 }
});
test('with tolerance reject ties and patterns outside the three choices',()=>{
 assert.equal(diagnose([[.4,2.4],[.42,2.41]],25).choice,'ambiguous');
 assert.equal(diagnose([[.4,2.4],[.65,2.6],[.51,2.38]],25).choice,'other');
 assert.equal(diagnose([[.4,2.4],[.8,2.41]],25).choice,'top');
});
