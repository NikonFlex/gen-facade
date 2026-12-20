import {test} from 'node:test';
import assert from 'node:assert/strict';
import {homes,validate} from '../tools/hybrid/fresh/volumes.mjs';
import {variants,review,controls,profile} from '../tools/hybrid/fresh/d36.mjs';

test('D35 accepts the slab crossing, fixed levels reject it',()=>{
 const h=homes[3],bad=structuredClone(h);
 const window=bad.parts[0].rows[1][0];
 window[3]=3.45;
 validate(bad);
 assert.throws(()=>review(h,bad),/этаж/);
});
test('all fixed plans have distinct solutions and isolate the factor',()=>{
 for(const h of homes){
  const before=JSON.stringify(h),v=variants(h);
  assert.equal(new Set(Object.values(v).map(x=>JSON.stringify(x))).size,8);
  const a=profile(h,h);
  for(const [key,x] of Object.entries(v)){
   review(h,x);
   const p=profile(h,x);
   assert.equal(p.area,a.area);
   if(key==='source')assert.equal(p.best,0);
   if(key==='free')assert.ok(p.best>0);
   if(['sparse','dense','chalk','timber'].includes(key))assert.equal(p.shift,0);
   if(!['sparse','dense'].includes(key))assert.equal(p.divisions,a.divisions);
   if(key==='sparse')assert.ok(p.divisions<a.divisions);
   if(key==='dense')assert.ok(p.divisions>a.divisions);
   const reverse=structuredClone(x);
   for(const part of reverse.parts)for(const row of part.rows)row.reverse();
   review(h,reverse);
   assert.deepEqual(profile(h,reverse),p);
  }
  assert.equal(JSON.stringify(h),before);
 }
});
test('controlled errors must be rejected for the expected reason',()=>{
 for(const h of homes){
  const list=controls(h);
  assert.ok(list.length>=8);
  for(const {bad,error} of list)assert.throws(()=>review(h,bad),new RegExp(error));
 }
});
test('gallery preserves high sills and ignores block ordering',()=>{
 for(const h of homes){
  const v=variants(h),copy=structuredClone(h);
  copy.parts.reverse();
  for(const [key,x] of Object.entries(variants(copy))){
   x.parts.reverse();
   assert.deepEqual(x,v[key]);
   h.parts.forEach((p,i)=>p.rows.forEach((r,j)=>r.forEach((o,k)=>{
    if(o[5]==='window'&&o[2]===1.42)assert.deepEqual(x.parts[i].rows[j][k].slice(2,4),o.slice(2,4));
   })));
  }
  assert.throws(()=>review(h,{...v.source,tone:'bad'}),/цвет/);
 }
});
test('separate a high sill from a composition, report uninformative groups',async()=>{
 const {alignment,calibration}=await import('../tools/hybrid/fresh/d36.mjs');
 for(const h of homes){
  for(const key of ['source','center','bottom']){
   const v=variants(h)[key];
   const p=alignment(v,'level',true);
   assert.equal(p.residual,0);
   assert.ok(p.informative>0);
   assert.equal(p[key],p.informative);
   assert.equal(profile(h,calibration(h,key)).best,0);
   const rev=structuredClone(v);
   rev.parts.reverse();
   for(const scope of ['level','block','face'])
    assert.deepEqual(alignment(rev,scope,true),alignment(v,scope,true));
  }
 }
});
