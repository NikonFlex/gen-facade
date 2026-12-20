import test from 'node:test';
import assert from 'node:assert/strict';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};

const base={plan:'bar',deck:'terrace',span:8,canopy:true,level:3,profile:'narrow'};
const house=geometryOnly(lib,base);
const fixed=house.walls.map(w=>w.openings);
const make=(scope,extra={})=>geometryOnly(lib,{...base,fixed,casing:'crown',casingFit:{scope},...extra});
test('Один навес · масштаб замены и строгий отказ',()=>{
 assert.throws(()=>make('house',{casingFit:null}),/навес/);
 const stats=['house','wall','floor','window'].map(scope=>{
  const h=make(scope);
  assert.deepEqual(h.walls.map(w=>w.openings),fixed);
  assert.equal(h.metrics.glassArea,house.metrics.glassArea);
  const a=h.metrics.casingFit;
  assert.equal(a.scope,scope);
  assert.ok(a.failures.some(f=>f.reason.includes('навес')));
  for(const item of a.items){
   const d=h.metrics.details[item.wall].items[item.index];
   assert.equal(d.casing,item.casing);
   assert.equal(d.parts.some(p=>p.layer==='head'),item.casing!=='plain');
   assert.deepEqual(d.cells,house.metrics.details[item.wall].items[item.index].cells);
  }
  return a.changed;
 });
 assert.ok(stats[0]>stats[1]&&stats[0]>stats[2]&&stats[1]>stats[3]&&stats[3]>0);
});
test('Запрос явный и только для закреплённых проёмов',()=>{
 for(const bad of [{scope:'x'},{scope:'house',other:1},{scope:'wall',fallback:['crown']},{scope:'wall',allowed:{x:['plain']}}]){
  assert.throws(()=>make('wall',{casingFit:bad}),/Подбор/);
 }
 assert.throws(()=>make('wall',{fixed:null}),/Подбор/);
 assert.throws(()=>make('wall',{casingFit:{scope:'wall',fallback:[]}}),/навес/);
});
test('Взаимный конфликт · синхронное понижение в любом порядке',()=>{
 const cfg=structuredClone(lib);
 cfg.rules.pier=.18;
 const openings=structuredClone(fixed);
 const o={kind:'window',width:1,b:.42,t:2.55,panes:1};
 openings[1]=[2,3.2,6].map(u=>({...o,u}));
 for(const row of [openings[1],openings[1].slice().reverse()]){
  const h=geometryOnly(cfg,{...base,canopy:false,fixed:openings.map((v,i)=>i===1?row:v),casing:'crown',casingFit:{scope:'window'}});
  const result=h.metrics.casingFit.items.filter(i=>i.wall===1).sort((a,b)=>a.u-b.u);
  assert.deepEqual(result.map(i=>i.casing),['board','board','crown']);
 }
});
test('Разрешения комнаты не распространяются на неразмеченные окна',()=>{
 const rooms=[{wall:0,floor:1,from:0,to:12,use:'living'}];
 const h=make('window',{rooms,canopy:false,casingFit:{scope:'window',allowed:{living:['plain']}}});
 for(const item of h.metrics.casingFit.items)assert.equal(item.casing,item.use?'plain':'crown');
 assert.throws(()=>make('house',{rooms,casingFit:{scope:'house',allowed:{living:['crown']}}}),/Не разрешено/);
});
