import {test} from 'node:test';
import assert from 'node:assert/strict';
import {summary,label} from '../tools/hybrid/gf824/report.mjs';
test('report counts complete outcomes separately from width and counts side effects',()=>{
 const old={width:0,s:50,a:70,extra:0};
 const best={...old,width:100,s:83,extra:0,loss:0,priorLoss:0,changes:[[0,1],[1,1]],shadows:{initialLoss:{loss:0},previousLoss:{loss:0}},
  repair:{fold:true,boards:false,spacing:false,walls:[1]}};
 const docs=[{id:'a',old,status:'gain',best,rows:[best]},
  {id:'b',status:'blocked',old,best:old,rows:[]}];
 const r=summary(docs);
 assert.equal(r.best.width,1);
 assert.equal(r.best.full,0);
 assert.equal(r.noExtra,1);
 assert.equal(r.living,2);
 assert.match(label(best.repair),/став/i);
 assert.throws(()=>summary([...docs,docs[0]]));
 assert.throws(()=>summary([{...docs[0],best:{...best,priorLoss:1}}]));
});

test('show which elements were fitted and reject losses with the additional shadows',()=>{
 assert.match(label({walls:[3],spacing:true},[13]),/реек/);
 assert.doesNotMatch(label({walls:[3],spacing:true},[13]),/балок/);
 assert.match(label({walls:[7],spacing:true},[17]),/балок/);
 const old={width:0,s:66,a:80,extra:0};
 const best={...old,width:100,s:100,loss:0,priorLoss:0,changes:[[0,1]],repair:{walls:[0],boards:true},
 shadows:{initialLoss:{loss:0},previousLoss:{loss:0.1}}};
 assert.throws(()=>summary([{id:'b',status:'gain',old,best,rows:[best]}]));
});
