import test from 'node:test';
import assert from 'node:assert/strict';
import {compare} from '../tools/hybrid/fresh/corpus36/light.mjs';

test('3.6 · изменение минимума отдельно от потемневших точек и видимости спален',()=>{
 const first={applied:[],lux:{a:250,b:109.7,c:310},rays:{b:3},light:109.7,privateRays:3};
 const after={applied:[],lux:{b:111.2222,c:300,a:240},rays:{b:2},light:111.2222,privateRays:2};
 assert.deepEqual(compare(first,after,first),{
  before:109.7,after:111.2222,raysBefore:3,raysAfter:2,lower:2,points:3});
 assert.throws(()=>compare(first,after,{...first,lux:{...first.lux,a:249}}));
 assert.throws(()=>compare(first,{...after,rays:{a:2}},first));
 assert.throws(()=>compare(first,{...after,lux:{a:100,b:105}},first));
});
