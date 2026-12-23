import {test} from 'node:test';
import assert from 'node:assert/strict';
import {compare} from '../tools/hybrid/gf832/report.mjs';
test('four attempts per policy, stop on first success and include successes outside budget for reachability',()=>{
 const bad={ok:false,reason:'x'},win={ok:true,a:85,extra:1};
 const order={old:[0,1],rule:[2,1,0],net:[1,0,2],control:[0,2,1]};
 const r=compare([bad,bad,win],[0,1],[bad,bad,{...win,a:95}],order);
 assert.equal(r.rule.attempts,3);
 assert.equal(r.net.attempts,4);
 assert.equal(r.control.attempts,4);
 assert.equal(r.net.row,null);
 assert.equal(r.best.row.a,95);
 assert.equal(r.old.row,null);
 assert.equal(compare([win],[0],[],order).net.attempts,1);
});
