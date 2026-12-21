import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {generate,roofAt,roofTriangles,sheet,Constraint} from '../tools/hybrid/fresh/synth/core.mjs';
const lib=JSON.parse(readFileSync(process.env.GF24+'/catalog.json'));
const T=await import(process.env.THREE+'/three.module.js');
const build=input=>generate(lib,{plan:'bar',depth:9,grade:0,deck:'none',roof:'gable',rise:3,...input});
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-6,a+' != '+b);
const area=([[x,,z],[u,,v],[a,,b]])=>((u-x)*(z-b)-(a-x)*(z-v))/2;

for(const [plan,valleys] of Object.entries({bar:0,cut:0,wing:1,court:2,bay:2})){
 test('compound '+plan,()=>{
  const h=build({roof:'hip',gableForm:'compound',plan});
  const tris=roofTriangles(h,T);
  near(tris.reduce((n,t)=>n+area(t),0),h.storeys[0].area);
  near(Math.max(...tris.flat().map(p=>p[1])),h.eaves+3);
  assert.equal(h.roofForm.valleys.length,valleys);
  for(const t of tris){
   assert.ok(area(t)>0);
   const [x,y,z]=[0,1,2].map(i=>t.reduce((s,p)=>s+p[i]/3,0));
   near(roofAt(h,x,-z),y);
   assert.ok(y>=h.eaves);
  }
  for(const w of h.walls)for(const [u,y] of w.top){
   near(y,h.eaves);
   near(roofAt(h,...w.start.map((a,i)=>a+(w.end[i]-a)*u/w.length)),y);
  }
  assert.match(sheet(h),/data-form="compound"/);
  assert.deepEqual(generate(lib,JSON.parse(JSON.stringify(h.c))).roofForm,h.roofForm);
 });
}
test('incompatible roof',()=>{
 assert.throws(()=>build({gableForm:'compound'}),Constraint);
 assert.throws(()=>build({roof:'hip',gableForm:'compound',roofView:{}}),Constraint);
});
const study=()=>import('../tools/hybrid/fresh/synth/study27.mjs');
test('attic section from exported triangles',async()=>{
 const {clearArea}=await study();
 for(const [input,n] of [[{},36],[{fold:.6,breakRun:.3},78],[{gableForm:'cross'},60],[{roof:'flat'},0]]){
  const h=build(input);
  near(clearArea(roofTriangles(h,T),h.eaves+2),n);
 }
});
test('joint, drain and support failures',async()=>{
 const {inspect27,route27}=await study();
 const h=build({wings:[{wall:1,from:1,to:7,depth:3,floors:1,roof:'shed',rise:1}],
  decks:[{wall:2,u:6,span:5,projection:2,floor:1,cover:true}],decor:{required:[116,117,118,119],wall:5}});
 const {joints,supports}=inspect27(h);
 near(joints[0].drop,1);
 assert.ok(joints[0].drained);
 assert.equal(supports[0].contacts,4);
 h.platforms.find(b=>b.part==='support').center[0]+=10;
 assert.equal(inspect27(h).supports[0].contacts,3);
 h.decor.parts=h.decor.parts.filter(p=>p.id!==118);
 assert.equal(inspect27(h).joints[0].drained,false);
 const balcony=build({decks:[{wall:2,u:6,span:5,projection:2,floor:2}]});
 assert.equal(inspect27(balcony).supports[0].status,'unknown');
 assert.ok(route27([4.2,3.2,3.1,3.05,.1],[1,2,3,4],4));
 for(const edges of [[1,2,1],[1,2],[2,3,1]])assert.ok(!route27([4,3,2,1],edges,3));
});
