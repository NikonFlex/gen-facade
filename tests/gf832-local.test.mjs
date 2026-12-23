import {test} from 'node:test';
import assert from 'node:assert/strict';
import {splitBoards,localConfig} from '../tools/hybrid/gf832/local.mjs';

test('folded boards keep their count and pitch, with one shorter layer for odd leaves',()=>{
 for(const n of [3,4,5,6,9]){
  const m=splitBoards(n,0.12*n);
  assert.equal(m.counts[0]+m.counts[1],n);
  assert.equal(m.counts[0]-m.counts[1],n%2);
  assert(Math.abs(m.width-.12*m.counts[0])<1e-12);
 }
 assert.throws(()=>splitBoards(0,.5));
});
test('only relevant conflicts may yield an installation',()=>{
 const r={changes:[[1,0]],repair:null};
 const h={decor:{parts:[{wall:0,opening:0,id:55},{wall:1,opening:0,id:47}]}};
 assert.equal(localConfig(h,r,[]),null);
 assert.equal(localConfig(h,r,[{wall:1,opening:0,id:47}]).rail,false);
 assert.equal(localConfig(h,r,[{wall:1,opening:0,id:128}]),null);
 assert.equal(localConfig(h,r,[{wall:0,opening:0,id:55}]),null);
});

test('actual two-layer shutter preserves all five boards on each leaf and never spawns a second pair',async()=>{
 const {build}=await import('../tools/hybrid/fresh/synth/trim21.mjs');
 const openings=[2,6].map(u=>({kind:'window',u,b:.9,t:2.1,width:1.2}));
 const w={index:0,start:[0,0],end:[8,0],length:8,top:[[0,3],[8,3]],openings};
 const h={walls:[w],r:{},colors:{accent:'#49635a',trim:'#ede3cd'},
  metrics:{details:[{items:openings.map(o=>({outer:o,parts:[]}))}]},
  c:{level:3,floors:1,gf824:{walls:[0],original:[[0,0,1.1]],fold:true,
    local32:{walls:[0],sites:[[47,0,0]],fold:[[47,0,0]]}}}};
 const parts=build(h,w,47,{scale:1});
 assert.equal(parts.length,10);
 assert(parts.every(p=>p.opening===0));
 const zs=[...new Set(parts.map(p=>p.z))];
 assert.equal(zs.length,2);
 assert.deepEqual(zs.map(z=>parts.filter(p=>p.z===z).length).sort(),[4,6]);
 for(const p of parts){
  const xs=p.points.map(([x])=>x);
  assert(Math.abs(Math.max(...xs)-Math.min(...xs)-.116)<1e-8);
 }
});
