import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {geometryOnly,roofAt} from '../tools/hybrid/fresh/synth/core.mjs';
import {ids,roofFeature} from '../tools/hybrid/fresh/synth/rooftop21.mjs';

const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const make=(c={})=>geometryOnly(lib,{plan:'bar',width:10,depth:8,rise:4,deck:'none',...c});
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-8,a+' ≠ '+b);
const sub=(a,b)=>a.map((v,i)=>v-b[i]);
const cross=([x,y,z],[a,b,c])=>[y*c-z*b,z*a-x*c,x*b-y*a];
const normal=([a,b,c])=>cross(sub(b,a),sub(c,a));
const key=p=>p.map(x=>Math.round(x*1e8)).join(',');
function boundary(tris){
 const edges=new Map();
 for(const t of tris){
  assert.equal(t.length,3);
  assert.ok(Math.hypot(...normal(t))>1e-10);
  for(let i=0;i<3;i++){
   const a=t[i],b=t[(i+1)%3],edge=key(a)+'/'+key(b);
   if(!edges.delete(key(b)+'/'+key(a))){
    assert.ok(!edges.has(edge),edge);
    edges.set(edge,[a,b]);
   }
  }
 }
 return [...edges.values()];
}
function checkSolid({triangles,color,role}){
 assert.match(color,/^#[a-f0-9]{6}$/i);
 assert.ok(role);
 assert.deepEqual(boundary(triangles),[],role);
 const volume=triangles.reduce((v,t)=>v+normal(t).reduce((s,x,i)=>s+t[0][i]*x,0)/6,0);
 assert.ok(volume>0,role);
}
const vertices=f=>f.solids.flatMap(s=>s.triangles.flat());
const gap=(h,[x,y,z])=>y-roofAt(h.planes,x,-z);
test('gf#833 · только пять позиций, явные отказы при коллизиях и некорректных настройках',()=>{
 assert.deepEqual(ids,[124,125,126,131,132]);
 const h=make();
 assert.equal(roofFeature(h,132),null);
 assert.equal(roofFeature(h,130),null);
 for(const id of [124,125,126]){
  for(const roof of ['flat','hip','shed'])assert.equal(roofFeature(make({roof}),id),null);
  assert.equal(roofFeature(make({rise:1}),id),null);
 }
 for(const id of ids){
  const roof=id===132?'flat':'gable';
  for(const opts of [{scale:0},{scale:NaN},{scale:8},{color:'red'},{material:{}}])
   assert.equal(roofFeature(make({roof}),id,opts),null);
  for(const c of [{plan:'wing'},{wings:[{wall:1,from:1,to:7,depth:4,floors:1,roof:'flat',rise:0}]}])
   assert.equal(roofFeature(make({...c,roof}),id),null);
 }
 assert.equal(roofFeature(make({fold:.5}),131),null);
 assert.equal(roofFeature(make({rise:2}),125),null); // вершина на коньке
 assert.equal(roofFeature(make({rise:2.5}),126),null); // скаты встретятся за коньком
});
for(const id of [124,125,126,131,132])test('gf#833 · '+id+' · сетки, привязка, проекции и площадь',()=>{
 for(const scale of [.8,1,1.1]){
  const h=make({roof:id===132?'flat':'gable',ridgeAt:.42}),before=structuredClone(h);
  const opts={scale,color:'#ab4512',material:null};
  const f=roofFeature(h,id,opts);
  assert.ok(f);
  assert.deepEqual(h,before);
  assert.deepEqual(roofFeature(h,id,opts),f);
  assert.ok(f.solids.some(s=>s.color===opts.color));
  f.solids.forEach(checkSolid);
  const vv=vertices(f),m=h.planes[0][0],r=h.c.width*h.c.ridgeAt;
  near(Math.min(...vv.map(p=>gap(h,p))),0);
  assert.ok(vv.every(([x,y,z])=>x>0&&x<(m?r:h.c.width)&&z<-.49&&z>.49-h.c.depth&&y>h.eaves-1e-8));
  assert.ok(f.projection.some(p=>p.wall===0));
  if(m)assert.ok(f.projection.some(p=>p.wall===3));
  for(const {wall,points,color} of f.projection){
   assert.match(color,/^#[a-f0-9]{6}$/i);
   assert.ok(points.length>=3);
   for(const [u,y] of points){
    assert.ok(u>=0&&u<=h.walls[wall].length);
    assert.ok(h.walls[wall].openings.every(o=>y>o.t));
    assert.ok(vv.some(([x,v,z])=>Math.abs(v-y)<1e-8&&Math.abs([x,-z,h.c.width-x,h.c.depth+z][wall]-u)<1e-8));
   }
  }
  if(id===131){
   assert.equal(f.triangles,null);
   assert.ok(f.solids.some(s=>s.role==='cell'));
   continue;
  }
  for(const role of ['frame','glass','reveal'])assert.ok(f.solids.some(s=>s.role===role),role);
  const edges=boundary(f.triangles);
  for(const t of f.triangles){
   assert.ok(normal(t)[1]>0);
   for(const p of t)near(gap(h,p),0);
   if(m)assert.ok(t.every(([x])=>x<=r+1e-9)||t.every(([x])=>x>=r-1e-9));
  }
  const hole=edges.filter(([a,b])=>![0,h.c.width].some(x=>a[0]===x&&b[0]===x)
    &&![0,-h.c.depth].some(z=>a[2]===z&&b[2]===z));
  assert.ok(hole.length>=4);
  for(const p of hole.flat())assert.ok(vv.some(q=>key(q)===key(p)),key(p));
  const k=Math.hypot(1,m),d=h.c.depth;
  const full=m?d*(r*k+(h.c.width-r)*Math.hypot(1,h.planes[1][0])):h.c.width*d;
  const cut={124:.78*1.18,125:1.6*((1.2+.07+.4)/m-.3)*k,
   126:1.6*(1.2+.07-.3*m)/(m-1/3)*k,132:1.6*1.2}[id]*scale**2;
  near(full-f.triangles.reduce((a,t)=>a+Math.hypot(...normal(t))/2,0),cut);
 }
});
test('131 · опоры касаются плоского покрытия',()=>{
 const h=make({roof:'flat'}),f=roofFeature(h,131);
 assert.equal(f.triangles,null);
 near(Math.min(...vertices(f).map(p=>gap(h,p))),0);
});

// Separating axes for convex volumes. Face contact is allowed.
function axesOf({triangles}){
 const points=triangles.flat();
 return {points,normals:triangles.map(normal),edges:triangles.flatMap(t=>t.map((p,i)=>sub(p,t[(i+1)%3])))};
}
function separate(a,b){
 function clear(axis){
  const length=Math.hypot(...axis);
  if(length<1e-10)return false;
  const project=p=>p.reduce((s,v,i)=>s+v*axis[i],0)/length;
  const u=a.points.map(project),v=b.points.map(project);
  return Math.min(...u)>=Math.max(...v)-1e-9||Math.min(...v)>=Math.max(...u)-1e-9;
 }
 return a.normals.some(clear)||b.normals.some(clear)||a.edges.some(u=>b.edges.some(v=>clear(cross(u,v))));
}
test('детали допускают касание, но объёмы не пересекаются',()=>{
 for(const id of ids){
  const h=make({roof:id===132?'flat':'gable'}),{solids}=roofFeature(h,id);
  const items=solids.map(axesOf);
  assert.ok(!separate(items[0],items[0]));
  for(let i=1;i<items.length;i++)for(let j=0;j<i;j++)
   assert.ok(separate(items[i],items[j]),[id,i,j,solids[i].role,solids[j].role].join(' '));
 }
});
test('на проекции видны все ячейки панели, у фонаря видны стеклянные торцы',()=>{
 const h=make(),f=roofFeature(h,131,{material:'copper'});
 assert.ok(f.solids.some(s=>s.color==='#ab603e'));
 const top=f.projection.filter(p=>p.wall===3);
 const cells=f.solids.filter(s=>s.role==='cell');
 assert.equal(cells.length,24);
 for(const {triangles,color} of cells){
  const [u,y]=[2,1].map(i=>triangles.flat().reduce((s,p)=>s+p[i],0)/triangles.flat().length);
  const visible=top.findLast(({points})=>[h.c.depth+u,y].every((v,i)=>
   v>Math.min(...points.map(p=>p[i]))&&v<Math.max(...points.map(p=>p[i]))));
  assert.equal(visible.color,color);
 }
 const lantern=roofFeature(make({roof:'flat'}),132);
 assert.ok(lantern.projection.some(p=>p.wall===3&&p.points.length===3&&p.color===h.r.glass));
});
test('fixed и keep сохраняют проёмы, неправильная плоскость и тесный скат отвергаются',()=>{
 for(const roof of ['gable','flat']){
  const h=make({roof}),fixed=h.walls.map(w=>w.openings);
  for(const lock of [{fixed},{keep:[{wall:3,openings:fixed[3]}]}]){
   const locked=make({roof,...lock}),before=structuredClone(locked);
   for(const id of roof==='flat'?[131,132]:[124,125,126,131])
    assert.deepEqual(roofFeature(locked,id),roofFeature(h,id));
   assert.deepEqual(locked,before);
  }
  h.planes[0][0]=NaN;
  assert.equal(roofFeature(h,131),null);
 }
 assert.equal(roofFeature(make({ridgeAt:.2,rise:1}),131,{scale:1.5}),null);
 assert.equal(roofFeature(make({ridgeAt:.2,rise:4}),126),null);
 assert.equal(roofFeature(make({ridgeAt:.3,rise:2.1}),125),null);
});
test('каждый тип имеет собственную геометрию, а не только роль или цвет',()=>{
 const h=make(),m=h.planes[0][0];
 const points=(id,role)=>roofFeature(h,id).solids.filter(s=>s.role===role).flatMap(s=>s.triangles.flat());
 const frame=points(124,'frame');
 near(Math.max(...frame.map(p=>gap(h,p))),.11);
 near((Math.max(...frame.map(p=>p[0]))-Math.min(...frame.map(p=>p[0])))*Math.hypot(1,m),1.18);
 for(const id of [125,126]){
  for(const [x,y,z] of points(id,'roof')){
   const offset=y-h.eaves-1.2-(id===125?.8-Math.abs(z+4):(x-.3)/3);
   near(Math.min(Math.abs(offset),Math.abs(offset-.07)),0);
  }
  near(Math.min(...points(id,'frame').map(p=>p[0])),.3);
 }
 for(const p of points(131,'cell'))assert.ok(gap(h,p)>.14);
 for(const p of points(131,'rail'))near(Math.min(Math.abs(gap(h,p)),Math.abs(gap(h,p)-.11)),0);
});
