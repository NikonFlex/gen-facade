import test from 'node:test';
import assert from 'node:assert/strict';
import {result,summarize} from '../tools/hybrid/gf830/report.mjs';
const no={ok:false,reason:'Снижение света',extra:0};
const yes={ok:true,reason:'',extra:2,a:95};
const order={first:0,second:{light:{static:1,rule:2,blind:1,feedback:2}}};
function one(id,rows){
 return result({id,base:{a:80},rows},rows.length?order:{first:-1});
}
test('count recoveries only after failures and account for empty menus and rollbacks',()=>{
 const docs=[one('a',[no,no,yes]),one('b',[yes,no,no]),one('c',[])];
 const r=summarize(docs);
 assert.equal(r.possible,2);
 assert.equal(r.empty,1);
 assert.deepEqual(r.mixed,['a']);
 assert.equal(r.first.full,1);
 assert.equal(r.methods.feedback.full,2);
 assert.equal(r.methods.feedback.attempts,3);
 assert.equal(r.methods.feedback.extra,4);
 assert.equal(r.methods.feedback.meanA,90);
 assert.equal(r.methods.blind.meanA,85);
 assert.deepEqual(r.paired.blind.wins,['a']);
 assert.deepEqual(r.paired.rule.losses,[]);
 assert.deepEqual(r.methods.feedback.recovered,['a']);
});
test('reject repeated or missing moves and duplicates',()=>{
 assert.throws(()=>one('a',[no,no]));
 assert.throws(()=>result({id:'b',base:{a:80},rows:[no,yes]},
  {first:0,second:{light:{rule:0,feedback:1,blind:1,static:1}}}));
 const d=one('c',[]);
 assert.throws(()=>summarize([d,d]));
});
