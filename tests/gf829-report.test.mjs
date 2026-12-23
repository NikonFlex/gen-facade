import test from 'node:test';
import assert from 'node:assert/strict';
import {diagnostics,side} from '../tools/hybrid/gf829/report.mjs';
const a={ok:true,extra:0,a:90,repair:null,changes:[[0,0]]};
const b={...a,ok:false,reason:'Изменился состав прежнего декора'};
const doc={id:'a',rows:[b,a],base:{a:80},blocked:{}};
test('distinguish a real selection problem from a mandatory outcome',()=>{
 const docs=[doc,{id:'b',rows:[a,a]},{id:'c',rows:[b,{...a,extra:2}]},{id:'d',rows:[]}];
 const result=diagnostics(docs,{a:{net:[1,0],rule:[0,1]}});
 assert.deepEqual(result.mixed,['a']);
 assert.deepEqual(result.costBarrier,['c']);
 assert.equal(result.net,1);
 assert.equal(result.rule,0);
});
test('refusals show protected house, cause and original prediction',()=>{
 const picks=[{ok:.8,decor:.13}];
 const detail={lost:[{label:'Ставни',wall:2}],added:[]};
 const rejected=side(doc,0,picks,detail);
 assert.equal(rejected.a,80);
 assert.equal(rejected.prob,.8);
 assert.match(rejected.reason,/Ставни.*2/);
 assert.equal(side(doc,undefined,[]).prob,null);
 assert.equal(side(doc,undefined,[]).index,-1);
});
