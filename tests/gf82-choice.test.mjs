import test from 'node:test';
import assert from 'node:assert/strict';
import {score, choose} from '../tools/hybrid/gf82/choice.mjs';

const facts = {roofChanged:true,wood:false,red:true,japanese:true,covered:true,belt:false,contrast:true};
const signals = {living:410,checks:[1,0,0]};
const base = {living:400};
const row = {facts,signals};
test('S measures each wish on the actual house and caps light, A counts six recommendations', () => {
 const result = score('garden',row,base);
 assert.equal(result.s,65);
 assert.equal(result.a,100*4/6);
 assert.equal(score('roof',row,base).s,50);
 assert.equal(score('color',row,base).s,50);
 assert.equal(score('garden',{facts,signals:{...signals,living:450}},base).s,100);
 assert.throws(()=>score('roof',{facts:{...facts,wood:undefined},signals},base));
 assert.throws(()=>score('garden',row,{living:0}));
 assert.throws(()=>score('color',{facts,signals:{...signals,checks:[]}},base));
});
const trial = (s,a,n=1,ok=true)=>({s,a,ok,fields:Array(n).fill('field')});
test('No method compensates a refusal. Equal S uses A, Pareto removes dominated options',()=>{
 const rows=[trial(0,80,0),trial(100,100,1,false),trial(100,10),trial(100,20),trial(95,90),trial(40,40)];
 const {picks,front,withoutA}=choose(rows);
 assert.deepEqual(picks,{direct:0,customer:3,weighted:4,pareto:4});
 assert.deepEqual(front,[3,4]);
 assert.equal(withoutA,2);
 assert.throws(()=>choose([rows[1],rows[1]]));
 assert.throws(()=>choose([rows[0],trial(null,0)]));
});
test('Ties prefer fewer changes then stable order. Direct cannot borrow a later option',()=>{
 const rows=[trial(0,80,0),trial(50,90,3),trial(50,90),trial(50,90)];
 assert.deepEqual(choose(rows).picks,{direct:1,customer:2,weighted:2,pareto:2});
});
