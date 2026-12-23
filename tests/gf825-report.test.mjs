import test from 'node:test';
import assert from 'node:assert/strict';
import {summarize,attempts} from '../tools/hybrid/gf825/report.mjs';
const a={id:'a',base:{a:70},blocked:{},rows:[
 {ok:false,reason:'обзор',extra:0},{ok:true,a:85,extra:3,repair:{spacing:true}},{ok:true,a:90,extra:1}]};
const b={id:'b',base:{a:80},blocked:{симметрия:1},rows:[]};
const orders={a:{net:[1,0,2],rule:[0,2,1],direct:[0,1,2]},b:{net:[],rule:[],direct:[]}};
test('first success stops, empty house counts, rollback retains A',()=>{
 const r=summarize([a,b],orders);
 assert.equal(r.possible,1);
 assert.equal(r.empty,1);
 assert.equal(r.one.rule.a,75);
 assert.equal(r.one.net.s,50);
 assert.equal(r.two.net.probes,1);
 assert.equal(r.two.rule.extra,1);
 assert.equal(r.two.net.extra,3);
 assert.deepEqual(r.one.paired,{wins:['a'],losses:[],ties:1});
 assert.equal(r.two.paired.ties,2);
 assert.equal(r.mixed.one.net.success,1);
 assert.equal(attempts(a,[1,0,2],2).length,1);
});
test('reject corrupt rankings and silent refusals',()=>{
 assert.throws(()=>summarize([a,b],{...orders,a:{...orders.a,rule:[1,1,0]}}));
 assert.throws(()=>summarize([{...a,rows:[{},...a.rows.slice(1)]},b],orders));
});
