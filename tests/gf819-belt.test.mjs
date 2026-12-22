import test from 'node:test';
import assert from 'node:assert/strict';
import {assess,paintBelts,selected,verifyBelts} from '../tools/hybrid/gf819/belt.mjs';

const zone={wall:0,from:0,to:10,bottom:0,top:3.3,material:'stone',role:'accent'};
const colors={main:'#b88a54',trim:'#f2efe9',accent:'#f2efe9',roof:'#44322d'};
function wall(share=0){
 const visible={area:20,main:share*20,borders:[{main:4,parts:[0]},{main:0,parts:[6]}]};
 const zones=[{...zone,color:colors.accent,exposed:20*(1-share)}];
 return {
  colors:{...colors},c:{theme:17,material:'wood',finish:'base',secondary:'stone',level:3.3},
  walls:[{index:0,length:10,openings:[{kind:'entry'},{kind:'window'}]}],
  decor:{parts:[{color:colors.accent}]},
  metrics:{finishes:{walls:[{zones,visible}],zones}}
 };
}
function repainted(h){
 const after=structuredClone(h);
 after.c.finish='plain';
 Object.assign(after.metrics.finishes.zones[0],{role:'roof',color:h.colors.roof});
 return after;
}

test('probe targets only incomplete strictly sized wood requests on houses with belts',()=>{
 const row={allowed:false,belt:true,job:'wood',methods:{oracle:{s:85}}};
 assert(selected(row));
 for(const patch of [{allowed:true},{belt:false},{job:'brick'},{methods:{oracle:{s:100}}}])
  assert(!selected({...row,...patch}));
});

test('same belt bounds and material with roof colour, no side effects on the palette',()=>{
 const h=wall(),base={input:{...h.c},yard:{garden:'3'}};
 const original=structuredClone(base);
 const proposal=paintBelts(base,h);
 assert.deepEqual(proposal,{...base,input:{...h.c,finish:'plain',bands:[{...zone,role:'roof'}]}});
 assert.deepEqual(base,original);
 assert.throws(()=>paintBelts({input:{...h.c,bands:[zone]}},h));
 verifyBelts(h,repainted(h));
 for(const change of [
  x=>x.metrics.finishes.zones[0].top=.6,
  x=>x.metrics.finishes.zones[0].material='brick',
  x=>x.metrics.finishes.zones[0].color=colors.accent,
  x=>x.metrics.finishes.zones[0].exposed--,
  x=>x.decor.parts[0].color=colors.roof,
  x=>x.colors.accent=colors.roof
 ]){
  const corrupt=repainted(h);
  change(corrupt);
  assert.throws(()=>verifyBelts(h,corrupt));
 }
});

test('contrast alone cannot replace missing wood, or make a disappearing belt acceptable',()=>{
 const hidden=assess(repainted(wall()));
 assert.equal(hidden.s,30);
 assert.equal(hidden.share,0);
 assert.match(hidden.reason,/скрыто/);
 const enough=repainted(wall(.51));
 const full=assess(enough);
 assert.equal(full.s,100);
 assert.equal(full.ok,true);
 assert.equal(full.contrast,full.minimum);
 enough.colors.roof=colors.main;
 enough.metrics.finishes.zones[0].color=colors.main;
 const fail=assess(enough);
 assert.equal(fail.ok,false);
 assert.match(fail.reason,/пояс/);
});
