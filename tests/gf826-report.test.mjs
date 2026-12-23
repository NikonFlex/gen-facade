import {test} from 'node:test';
import assert from 'node:assert/strict';
import {report} from '../tools/hybrid/gf826/report.mjs';
const a={id:'a',base:{a:80},blocked:{},rows:[
 {ok:false,reason:'декор',extra:0},{ok:true,a:85,extra:1,repair:{link:{shade:true}}}]};
const b={id:'b',base:{a:80},blocked:{остекление:2},rows:[]};
const orders={a:{net:[0,1],rule:[0,1],direct:[0,1],raw:[1,0]},b:{net:[],rule:[],direct:[],raw:[]}};
test('old subset and unfiltered MLP are separate; report actual cost and gains',()=>{
 const r=report([a,b],orders);
 assert.equal(r.prior.possible,0);
 assert.equal(r.full.possible,1);
 assert.equal(r.full.one.net.success,0);
 assert.equal(r.full.two.net.success,1);
 assert.equal(r.full.one.net.probes,1);
 assert.equal(r.full.two.net.probes,2);
 assert.equal(r.raw.one.success,1);
 assert.deepEqual(r.gains,['a']);
 assert.equal(r.full.empty,1);
});
test('reject inconsistent menu prefix and duplicate prediction',()=>{
 assert.throws(()=>report([{...a,rows:a.rows.toReversed()},b],orders));
 assert.throws(()=>report([a,b],{...orders,a:{...orders.a,raw:[1,1]}}));
});
