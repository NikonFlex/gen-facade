import test from 'node:test';
import assert from 'node:assert/strict';
import {wallStart,wallUV} from '../tools/hybrid/fresh/d40_uv.mjs';

test('D40 · обход от фасада через правую стену к задней и левой',()=>{
 for(const [w,d] of [[9,6],[7.3,4.7]]){
  const starts=[4,0,5,1].map(face=>wallStart(face,w,d));
  assert.equal(starts[0],0);
  [w,d,w].forEach((side,i)=>assert.equal(starts[i]+side,starts[i+1]));
  assert.equal(starts[3]+d,2*(w+d));
 }
 assert.equal(wallStart(2,9,6),0);
 assert.equal(wallStart(3,9,6),0);
});

test('D40 · фаза SVG у карниза и по обе стороны каждого стыка',()=>{
 const at=(face,u,v)=>wallUV(face,u,v,9,3.2,6,1.28,.96);
 assert.deepEqual(at(4,0,1),[0,1]);
 assert.equal(at(0,0,0)[1],1-3.2/.96);
 for(const v of [0,.5,1]){
  for(const [a,b] of [[4,0],[0,5],[5,1]])assert.deepEqual(at(a,1,v),at(b,0,v));
 }
 assert.equal(at(1,1,1)[0]%1,.4375);
});
