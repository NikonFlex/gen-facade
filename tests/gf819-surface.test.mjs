import test from 'node:test';
import assert from 'node:assert/strict';
import {lab} from '../tools/hybrid/fresh/synth/colour.mjs';
import {facts,makeProject,verifyZones} from '../tools/hybrid/gf819/surface.mjs';

const request={material:'brick',theme:7,reduce:false};
const reduce={...request,reduce:true};
const original={theme:2,material:'plaster',finish:'base',secondary:'stone',level:3.3,bands:[]};
const colors={main:'#eeeeee',trim:'#000000',accent:'#987654'};
function sample(){
 const walls=[4,8].map((length,index)=>({index,length,openings:[]}));
 walls[1].openings=['window','entry','window'].map(kind=>({kind}));
 const zones=walls.map(({index,length})=>({wall:index,from:0,to:length,bottom:0,top:original.level,
  role:'accent',color:colors.accent,material:original.secondary,exposed:5}));
 const borders=[{main:1,parts:[2]},{main:100,parts:[0]},{main:0,parts:[1]}];
 const entry={wall:1,zones:[zones[1]],visible:{main:5,area:10,borders}};
 return {c:{...original},walls,colors,metrics:{finishes:{walls:[{},entry],zones}}};
}

test('facts weight only window contacts on the entry wall, clipping roundoff',()=>{
 const h=sample();
 const distance=c=>Math.hypot(...lab(c).map((v,i)=>v-lab(colors.trim)[i]));
 const expected=(distance(colors.main)+3*distance(colors.accent))/4;
 assert.deepEqual(facts(h),{wall:1,area:10,mainShare:.5,main:colors.main,trim:colors.trim,
  material:'plaster',contrast:expected,windowCount:2});
 h.metrics.finishes.walls[1].visible.main=1e-14;
 assert.equal(facts(h).mainShare,0);
 h.metrics.finishes.walls[1].visible.borders[0]={main:0,parts:[0]};
 h.metrics.finishes.walls[1].visible.borders[2]={main:0,parts:[0]};
 assert.equal(facts(h).contrast,null);
 h.walls[1].openings[0].kind='entry';
 assert.throws(()=>facts(h));
});

test('project preserves inputs, handles explicit colours and narrows only an eligible belt',()=>{
 const h=sample();
 const base={input:{...original,colors:{accent:'#000000'}},yard:{garden:'3'}};
 const saved=structuredClone(base);
 const plain=makeProject(base,request);
 assert.deepEqual(plain,{...base,input:{...original,theme:7,material:'brick',colors:{}}});
 const p=makeProject(base,reduce,h);
 assert.equal(p.input.finish,'plain');
 assert.deepEqual(p.input.bands,[4,8].map((to,wall)=>({
  wall,from:0,to,bottom:0,top:.6,role:'accent',material:'stone'
 })));
 p.yard.garden='4';
 assert.deepEqual(base,saved);
 for(const patch of [{finish:'plain'},{bands:[{}]}])
  assert.throws(()=>makeProject({input:{...original,...patch}},reduce,h));
 assert.throws(()=>makeProject(base,reduce));
});

test('verifyZones detects missing strips, extra strips, hidden strips and material changes',()=>{
 const h=sample();
 const next=structuredClone(h);
 next.c=makeProject({input:h.c},reduce,h).input;
 Object.assign(next.metrics.finishes.zones[0],{top:.6,exposed:2});
 Object.assign(next.metrics.finishes.zones[1],{top:.6,exposed:3});
 verifyZones(h,next,reduce);
 assert.throws(()=>verifyZones(h,next,request));
 for(const patch of [{material:'brick'},{top:.7},{from:.1},{exposed:0},{wall:0}]){
  const corrupt=structuredClone(next);
  Object.assign(corrupt.metrics.finishes.zones[1],patch);
  assert.throws(()=>verifyZones(h,corrupt,reduce));
 }
 const shifted=structuredClone(h);
 shifted.metrics.finishes.zones[0].exposed-=1;
 assert.throws(()=>verifyZones(h,shifted,request));
 for(const zones of [[...next.metrics.finishes.zones,{}],next.metrics.finishes.zones.slice(1)]){
  const corrupt=structuredClone(next);
  corrupt.metrics.finishes.zones=zones;
  assert.throws(()=>verifyZones(h,corrupt,reduce));
 }
});
