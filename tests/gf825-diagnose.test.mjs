import test from 'node:test';
import assert from 'node:assert/strict';
import {minimal} from '../tools/hybrid/gf825/diagnose.mjs';

test('post hoc minimal intervention never reads success as a ranking feature',()=>{
 const rows=[{extra:0,ok:true},{extra:1,ok:true},{extra:0,ok:false}];
 assert.equal(minimal(rows,[1,2,0]),2);
 assert.equal(minimal([],[]),undefined);
});
