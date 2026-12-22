import test from 'node:test';
import assert from 'node:assert/strict';
import {explainRoof} from '../tools/hybrid/gf82/evidence.mjs';
test('List exact lost details and missing walls, preserve multi-cause decisions',()=>{
 const before={applied:[109,110],outlets:4};
 const after={applied:[110],outlets:2};
 const drain={missingWalls:[4,6],covered:false};
 const result=explainRoof('outlets; applied',before,after,drain);
 assert.match(result.applied,/109/);
 assert.match(result.outlets,/4 → 2/);
 assert.match(result.outlets,/4, 6/);
 assert.throws(()=>explainRoof('applied',before,before,drain));
 assert.throws(()=>explainRoof('outlets',before,before,drain));
 assert.throws(()=>explainRoof('drain-uncovered',before,after,{...drain,covered:true}));
});
