import {test} from 'node:test';
import assert from 'node:assert/strict';
import {guard} from '../tools/hybrid/gf861/v2/training/run.mjs';

test('rejects unknown split, coarse match, near or exact test pair',()=>{
 const h={id:'u01'},make=p=>({audit:{u01:{strict_vs_tests:p}}});
 assert.throws(()=>guard({id:'q01'},make({})));
 for(const p of [{},{coarse:true,near:false,distance:.2},{coarse:false,near:true,distance:.05},
   {coarse:false,near:false,distance:.01}])assert.throws(()=>guard(h,make(p)));
 guard(h,make({coarse:false,near:false,distance:.07}));
});
