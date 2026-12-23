import assert from 'node:assert/strict';
import test from 'node:test';
import {pick,checkChanges} from '../tools/hybrid/gf823/run.mjs';

test('local and global choices prioritize S then A then collateral changes',()=>{
 const old={ok:true,s:55,a:75,extra:0};
 const local={ok:true,s:88,a:75,extra:1,remote:false};
 const far={...local,a:85,extra:3,remote:true};
 const rows=[local,far,{...far,extra:5},{...far,ok:false,s:100},{...far,s:80,a:100}];
 assert.equal(pick(old,rows),far);
 assert.equal(pick(old,rows,true),local);
 assert.equal(pick(old,[]),old);
});

test('reject missing living windows, wrong accounting and hidden non-window changes',()=>{
 const old={input:{fixed:[[{kind:'window',width:1}],[{kind:'window',width:1.2}]]},yard:{}};
 const p=structuredClone(old);
 p.input.fixed[0][0].width=1.1;
 p.input.fixed[1][0].width=1.3;
 const variant={changes:[[0,0],[1,0]],extra:1};
 assert.equal(checkChanges(old,p,[[0,0]],variant),true);
 assert.throws(()=>checkChanges(old,p,[[0,0]],{...variant,extra:0}));
 assert.throws(()=>checkChanges(old,p,[[0,0]],{changes:[[1,0]],extra:1}));
 p.yard.plot=99;
 assert.throws(()=>checkChanges(old,p,[[0,0]],variant));
});
