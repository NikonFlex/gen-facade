import test from 'node:test';
import assert from 'node:assert/strict';
import {check,repair} from '../tools/hybrid/gf819/review.mjs';
const full={s:100,a:90,minimum:.3,image:'a',reduce:false};
const base={...full,s:15};
test('full compliance needs every window and observable change unless already satisfied',()=>{
 assert(!check(full,base,false));
 assert(check(full,full,false));
 assert(!check({...full,minimum:.24},base,true));
 assert(!check({...full,minimum:null},base,true));
 assert(check(full,base,true));
});
test('fallback is accepted only with material, scope and visual confirmation',()=>{
 const row={net:{...full,minimum:.1},base,direct:{...full,image:'b'},allowed:false};
 const images={a:'same',b:'other'};
 assert.equal(repair(row,images,null).source,'direct');
 row.direct.reduce=true;
 assert.equal(repair(row,images,null).source,'hold');
 row.direct.reduce=false;
 row.direct.a=80;
 assert.equal(repair(row,images,null).source,'hold');
});

import {explain} from '../tools/hybrid/gf819/review.mjs';
test('unavailable finish names the locked belt even after rollback',()=>{
 const c={allowed:false,job:'brick',checked:{source:'hold',reason:'Откат'}};
 const original={belt:true,base:{f:{mainShare:0}}};
 explain(c,original);
 assert.match(c.checked.reason,/закрывает/);
 assert.match(c.checked.reason,/разреш/);
});
