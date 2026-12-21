import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {generate,roofAt,roofTriangles,sheet,elevation21,Constraint} from '../tools/hybrid/fresh/synth/core.mjs';
import {roofFaces} from '../tools/hybrid/fresh/synth/roof27.mjs';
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

test('2.5 project with a window over a lower wing',async()=>{
 const p=JSON.parse(readFileSync(new URL('./fixtures/roof27.project.json',import.meta.url)));
 const {inspect27}=await study();
 const h=generate(lib,p.input);
 const report=inspect27(h);
 assert.deepEqual(report.joints,[{wall:5,matches:true,clear:true,drop:1,drained:true}]);
 assert.equal(report.supports[0].contacts,4);
 assert.match(sheet(h),/data-gf21="gf21-117-7/);
 const pipe=h.decor.parts.filter(b=>b.id===117);
 for(const part of pipe)for(const pt of part.points)pt[0]+=1;
 assert.equal(inspect27(h).joints[0].drained,false);
 p.input.fixed[5][0].b=4.1;
 assert.throws(()=>generate(lib,p.input),/примыкание/);
});

function checkSeams(triangles,H){
 const key=p=>p.map(x=>Math.round(x*1e6)).join(',');
 const edges=new Map();
 for(const tri of triangles)for(const [i,p] of tri.entries()){
  const q=tri[(i+1)%3];
  if(Math.max(p[1],q[1])<=H+1e-6)continue;
  const a=key(p),b=key(q),id=[a,b].sort().join('/');
  edges.set(id,(edges.get(id)??0)+(a<b?1:-1));
 }
 assert.ok([...edges.values()].every(n=>n===0),'open seam');
}

test('interior seams pair up, including a shifted corner',()=>{
 for(const plan of ['wing','court','bay']){
  const points=structuredClone(lib.plans[plan].points);
  points[2][1]-=plan==='court'?0:.03;
  const h=build({points,roof:'hip',gableForm:'compound'}),mesh=roofTriangles(h,T);
  checkSeams(mesh,h.eaves);
  assert.throws(()=>checkSeams(mesh.slice(1),h.eaves),/open seam/);
 }
});

test('standard profiles still cover a single volume',()=>{
 for(const input of [{roof:'flat'},{roof:'shed'},{roof:'hip'},{},{gableForm:'half'},{gableForm:'cross'},{fold:.6}]){
  const h=build(input),mesh=roofTriangles(h,T);
  near(mesh.reduce((s,t)=>s+area(t),0),108);
  assert.doesNotMatch(sheet(h),/NaN|Infinity|data-form="compound"/);
 }
});

test('court roof stays within each wall in the elevation and sheet',()=>{
 const h=build({plan:'court',roof:'hip',gableForm:'compound'});
 const polygons=svg=>Array.from(svg.matchAll(/data-form="compound"><polygon points="([^"]+)"/g),m=>m[1]);
 const all=[];
 for(const w of h.walls){
  const svg=elevation21(h,w),faces=polygons(svg);
  assert.ok(faces.length>0);
  for(const face of faces)for(const point of face.split(' ')){
   const u=Number(point.split(',')[0]);
   assert.ok(u>=0&&u<=w.length,`wall ${w.index}: ${u} outside [0,${w.length}]`);
  }
  const [left,,width]=svg.match(/viewBox="([^"]+)"/)[1].split(' ').map(Number);
  near(left,-.2);
  near(width,w.length+.4);
  all.push(...faces);
 }
 assert.deepEqual(polygons(sheet(h)),all);
});

test('wall cuts interpolate the slope at both ends',()=>{
 const w={start:[0,0],end:[2,0],length:2};
 const triangles=[[[-1,4,0],[3,4,0],[1,8,-2]]];
 const faces=roofFaces({roofForm:{kind:'compound',triangles}},w);
 assert.equal(faces.length,1);
 assert.deepEqual(faces[0],[[0,4],[2,4],[2,6],[1,8],[0,6]]);
});
