import test from 'node:test';
import assert from 'node:assert/strict';
import {guard,selectJoint} from '../tools/hybrid/fresh/arch35/joint.mjs';

const base={light:155.2,axes:.6,privateRays:2,checks:[2,3,1],counts:[6,5,6],codes:[10]};
const good={...base,checks:[1,3,1]};
test('старая потеря света h36 запрещена даже при сокращении нарушений',()=>{
 const bad={...good,light:89};
 assert.ok(guard(base,bad).includes('свет'));
 assert.equal(selectJoint(base,[bad,base]),base);
 assert.equal(selectJoint(base,[good,bad]),good);
});
test('пропуск метрики, смена знаменателя, потеря детали и обмен нарушений',()=>{
 for(const delta of [{axes:null},{light:null},{light:NaN},{privateRays:3},{axes:.59},
  {counts:[6,4,6]},{codes:[]},{checks:[0,4,0]}]){
  assert.ok(guard(base,{...good,...delta}).length);
 }
 assert.deepEqual(guard({...base,axes:null},{...good,axes:null}),[]);
});
test('приоритет сокращения нарушений, затем свет, затем первый',()=>{
 const a={...good,light:166},b={...good,light:165};
 assert.equal(selectJoint(base,[b,a,{...a}]),a);
 const fewer={...good,checks:[1,1,1]};
 assert.equal(selectJoint(base,[b,fewer]),fewer);
});
