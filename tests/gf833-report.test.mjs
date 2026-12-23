import test from 'node:test';
import assert from 'node:assert/strict';
import {choices,explain} from '../tools/hybrid/gf833/report.mjs';
test('the first stage counts only executed probes and a new solution stops retries',()=>{
 const bad={ok:false,reason:'x'}, ok={ok:true,reason:'',a:80,extra:0};
 const first={indices:[1],rows:[null,bad,null]};
 const order={net:[2,0,1],control:[0,1,2],old:[1,0,2],rule:[0,2,1]};
 const m=choices(first,[bad,bad,ok],order);
 assert.equal(m.net.attempts,2);
 assert.equal(m.net.second.length,1);
 assert.equal(m.control.row,null);
 assert.equal(m.rule.attempts,3);
 assert.equal(m.best.attempts,4);
 assert.equal(m.best.row,ok);
 assert.equal(choices({...first,rows:[null,ok,null]},[],order).net.second.length,0);
});
test('focus gives exact placement and distinguishes no probe',()=>{
 assert.match(explain([{reason:'x',detail:{added:[{wall:2,opening:5,label:'Ставни'}]}}]),/Ставни.*2.*5/);
 assert.match(explain([]),/не было/i);
});
test('empty menu explains blocked groups without measured rows',async()=>{
 const {preliminary}=await import('../tools/hybrid/gf833/report.mjs');
 assert.equal(preliminary({blocked:{'остекление; симметрия':2,остекление:1}},{a:60}),'остекление, симметрия');
});
