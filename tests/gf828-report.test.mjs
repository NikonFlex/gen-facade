import test from 'node:test';
import assert from 'node:assert/strict';
import {summarize, changes} from '../tools/hybrid/gf828/report.mjs';

test('coverage and trade-offs are separate, partial success remains partial',()=>{
 const minimal={cm:10,a:60,extra:0},quality={cm:10,a:70,extra:4};
 const cases=[{id:'one',oldCm:10,minimal,quality},{id:'two',oldCm:0,minimal:{...minimal,cm:5},quality:{...minimal,cm:5}}];
 const s=summarize(cases);
 assert.deepEqual(s.gains,['two']);
 assert.deepEqual(s.alternatives,['one']);
 assert.equal(s.minimal.full,1);
 assert.equal(s.quality.partial,1);
 assert.equal(s.quality.meanS,75);
 assert.equal(s.quality.extra,4);
 assert.throws(()=>summarize([{...cases[0],quality:{...quality,cm:5}}]));
 assert.throws(()=>summarize([{...cases[1],oldCm:10}]));
});

test('wall and opening indices are 1-based, with actual width, centre shift and room',()=>{
 const o={kind:'window',width:1.2,u:1.6};
 const base={input:{fixed:[[],[o]]}},after={input:{fixed:[[],[{...o,width:1.25,u:1.575}]]}};
 const ch=changes(base,after,5,0,()=>({use:'living'}));
 assert.deepEqual(ch,[[],[{opening:1,living:true,from:1.2,to:1.25,shift:-.025}]]);
 assert.throws(()=>changes(base,after,10,0,()=>({use:'living'})));
 assert.throws(()=>changes(base,after,5,0,()=>({use:'kitchen'})));
});
