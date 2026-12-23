import test from 'node:test';
import assert from 'node:assert/strict';
import {matched} from '../tools/hybrid/gf11/control.mjs';

test('common height removes duplicate proposals and only exact unchanged keys can reuse measurements',()=>{
 const make=(u,t)=>[[{u,b:.9,t,kind:'window',width:1}]];
 const old={fixed:make(1,2.4),result:{ok:true}};
 const base={fixed:make(2,2.3),result:{ok:false}};
 const doc={id:'a',scene:{input:{level:3}},groups:{base:[1]},options:[old,base]};
 const calls=[];
 const proposals=[{fixed:make(1,2.3)},{fixed:make(1,2.4)},{fixed:make(3,2.5)}];
 const record=matched(doc,proposals,fixed=>{calls.push(fixed);return {ok:true}});
 assert.equal(record.groups.control.length,2);
 assert.equal(record.groups.base.length,1);
 assert.equal(record.reused,1);
 assert.equal(calls.length,2);
 assert.deepEqual(calls[1],make(2,2.4));
 assert.deepEqual(base.fixed,make(2,2.3));
});
