import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {build,ids} from '../tools/hybrid/fresh/synth/wall21.mjs';

const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const house=(options={})=>geometryOnly(lib,{plan:'bar',deck:'none',...options});
const eps=1e-8;
const range=xs=>[Math.min(...xs),Math.max(...xs)];
const xBounds=p=>range(p.points.map(([x])=>x));
const yBounds=p=>range(p.points.map(([,y])=>y));
const edges=pts=>pts.map((a,i)=>[a,pts[(i+1)%pts.length]]);
const cross=([x,y],[u,v],[a,b])=>(u-x)*(b-y)-(v-y)*(a-x);

// Independent separating-axis check. The module emits convex parts.
function intersects(a,b){
 return [...edges(a),...edges(b)].every(([p,q])=>{
  const [l,r]=range(a.map(v=>cross(p,q,v)));
  const [s,t]=range(b.map(v=>cross(p,q,v)));
  return Math.min(r,t)-Math.max(l,s)>eps;
 });
}
function roof(w,x){
 for(const [[a,y],[b,t]] of edges(w.top)){
  if(b>a&&x>=a-eps&&x<=b+eps)return y+(t-y)*(x-a)/(b-a);
 }
}
function verify(h,w,parts){
 const holes=h.metrics.details[w.index].items.map(({outer:{u,width,b,t}})=>{
  const l=u-width/2,r=u+width/2;
  return [[l,b],[r,b],[r,t],[l,t]];
 });
 for(const [i,p] of parts.entries()){
  assert.match(p.color,/^#[0-9a-f]{6}$/i);
  assert.ok(p.depth>0&&p.z>=0&&Number.isFinite(p.depth+p.z));
  const pts=p.points;
  assert.ok(pts.length>=3);
  assert.ok(edges(pts).every(([a,b])=>pts.every(v=>cross(a,b,v)>=-eps)));
  assert.ok(pts.every((v,j)=>cross(v,pts[(j+1)%pts.length],pts[(j+2)%pts.length])>eps));
  assert.ok(pts.every(([x,y])=>x>=-eps&&x<=w.length+eps&&y>=-eps&&y<=roof(w,x)+eps));
  assert.ok(!holes.some(hole=>intersects(pts,hole)));
  for(const q of parts.slice(0,i)){
   if(xBounds(q)[1]<=xBounds(p)[0]+eps||xBounds(p)[1]<=xBounds(q)[0]+eps)continue;
   if(p.z+p.depth<=q.z+eps||q.z+q.depth<=p.z+eps)continue;
   assert.ok(!intersects(pts,q.points),'overlapping solids');
  }
 }
}

test('wall21 · positions and refusals',()=>{
 const h=house();
 assert.deepEqual(ids,Array.from({length:20},(_,i)=>i+1));
 for(const id of [0,21,99,null])assert.deepEqual(build(h,h.walls[0],id),[]);
 const low=house({floors:1});
 assert.deepEqual(build(low,low.walls[1],10),[]);
 for(const id of ids)assert.deepEqual(build(h,{...h.walls[1],length:.08},id),[]);
});

for(const id of Array.from({length:20},(_,i)=>i+1)){
 test('wall21 · '+id+' real relief, repeat, fixed, keep, scale and colour',()=>{
  const h=house(),w=h.walls[1],before=structuredClone(h);
  const parts=build(h,w,id,{scale:1,color:null,material:null});
  assert.ok(parts.length>0);
  verify(h,w,parts);
  assert.deepEqual(parts,build(h,w,id));
  const small=build(h,w,id,{scale:.75,color:'#adc012'});
  assert.ok(small.length&&small.every(p=>p.color==='#adc012'));
  assert.notDeepEqual(small.map(p=>p.points),parts.map(p=>p.points));
  verify(h,w,small);
  assert.deepEqual(h,before);
  const fixed=h.walls.map(w=>w.openings);
  for(const input of [{fixed},{keep:[{wall:0,openings:fixed[0]}]}]){
   const g=house(input),saved=structuredClone(g);
   const detail=build(g,g.walls[0],id,{scale:1.25});
   assert.ok(detail.length);
   verify(g,g.walls[0],detail);
   assert.deepEqual(g,saved);
  }
 });
}

test('wall21 · courses turn outside corners, no quoins inside',()=>{
 const h=house({plan:'wing'}),[a,b,c,d]=h.walls;
 const end=(w,id,x)=>build(h,w,id).filter(p=>xBounds(p).includes(x));
 for(const id of [8,9,10,12,14]){
  const left=end(a,id,a.length),right=end(b,id,0);
  assert.ok(left.length);
  assert.deepEqual(left.map(yBounds),right.map(yBounds));
 }
 const widths=end(b,8,0).map(p=>xBounds(p)[1]);
 assert.ok(widths[0]!==widths[1]&&widths[0]===widths[2]);
 for(const id of ids){
  const first=build(h,c,id),second=build(h,d,id);
  assert.ok(first.length&&second.length);
  assert.ok(first.every(p=>xBounds(p)[1]<=c.length-p.depth+eps));
  assert.ok(second.every(p=>xBounds(p)[0]>=p.depth-eps));
 }
});

test('wall21 · X has a continuous brace and two fitted ends',()=>{
 const h=house(),w=h.walls[1],single=build(h,w,3),double=build(h,w,4);
 assert.ok(single.length>=2);
 assert.equal(double.length,single.length*3);
 assert.ok(double.some(p=>edges(p.points).some(([[x,y],[u,v]])=>Math.abs((u-x)*(v-y))>.1)));
});

test('wall21 · trim, reentrant corners and deck clearance',()=>{
 const h=house({plan:'court',deck:'both',casing:'crown'});
 for(const w of h.walls)for(const id of ids){
  const parts=build(h,w,id,{scale:1.25});
  verify(h,w,parts);
  if(w.index===0)for(const d of h.decks){
   assert.ok(parts.every(p=>xBounds(p)[1]<=3.5||xBounds(p)[0]>=8.5||
    yBounds(p)[0]>=d.base+h.r.rail+.035||yBounds(p)[1]<=d.base-h.r.slab));
  }
  if(w.index===4&&[8,9].includes(id))assert.deepEqual(parts,[]);
 }
});

test('wall21 · cornice follows every slope, with matching returns',()=>{
 for(const profile of [{roof:'shed'},{roof:'gable',fold:.4},{roof:'hip'}]){
  const h=house(profile);
  for(const w of h.walls){
   const parts=build(h,w,11);
   verify(h,w,parts);
   for(const [x,y] of w.top){
    assert.ok(parts.some(p=>p.points.some(([u,v])=>Math.abs(u-x)<eps&&Math.abs(v-y)<eps)));
   }
  }
 }
});

test('wall21 · timber joints and pilaster assemblies',()=>{
 for(const h of [house(),house({plan:'wing',casing:'crown'})]){
  for(const w of h.walls)for(const group of [[1,2,3],[1,2,4],[5,6,7]]){
   verify(h,w,group.flatMap(id=>build(h,w,id)));
  }
 }
});

test('wall21 · narrow pier and edge, cover both adjoining faces or neither',()=>{
 const openings=[1,2.4].map(u=>({u,width:1,kind:'window',panes:2,b:.6,t:2.55}));
 const h=house({floors:1,casing:'crown',keep:[{wall:1,openings}]}),[a,b]=h.walls;
 for(const id of [1,3,4,5,6,7,13,15,19,20]){
  const parts=build(h,b,id);
  assert.ok(parts.length);
  assert.ok(parts.every(p=>xBounds(p)[1]<=1.5||xBounds(p)[0]>=1.9));
 }
 assert.ok(build(h,b,8).every(p=>xBounds(p)[0]>0));
 assert.ok(build(h,a,8).every(p=>xBounds(p)[1]<a.length));
});

test('wall21 · wings reserve the host bay, palettes and immutability',()=>{
 const h=house({wings:[{wall:2,from:1,to:9,depth:3,floors:1,roof:'hip',rise:1}]});
 h.colors={trim:'#9acdef'};
 const w=h.walls[2],before=structuredClone(h);
 for(const id of ids){
  const parts=build(h,w,id);
  assert.ok(parts.every(p=>p.color===h.colors.trim));
  assert.ok(parts.every(p=>xBounds(p)[1]<=1||xBounds(p)[0]>=9));
  assert.deepEqual(build(h,w,id,{color:'#ffeedd'}),parts.map(p=>({...p,color:'#ffeedd'})));
 }
 assert.deepEqual(h,before);
});

// A conservative envelope in the plan, independent of the builder's clipping.
// Ignore height here: disjoint footprints imply disjoint prisms at any level.
function footprint(w,parts){
 if(!parts.length)return null;
 const [x,y]=w.start,dx=(w.end[0]-x)/w.length,dy=(w.end[1]-y)/w.length;
 const [a,b]=range(parts.flatMap(p=>xBounds(p)));
 const depth=Math.max(...parts.map(p=>p.z+p.depth));
 const at=(u,d)=>[x+dx*u+dy*d,y+dy*u-dx*d];
 return [at(a,0),at(b,0),at(b,depth),at(a,depth)];
}
test('wall21 · world-space clearance on all five baseline plans',()=>{
 for(const plan of ['bar','cut','wing','bay','court']){
  const h=house({plan}),before=structuredClone(h);
  for(const id of ids){
   const footprints=h.walls.map(w=>footprint(w,build(h,w,id,{scale:1.25}))).filter(Boolean);
   assert.ok(footprints.length);
   for(const [i,p] of footprints.entries()){
    assert.ok(!footprints.slice(0,i).some(q=>intersects(p,q)),plan+' / '+id);
   }
  }
  assert.deepEqual(h,before);
 }
});

test('wall21 · distinct relief on the documented entrance, same seed',()=>{
 const h=house({seed:23}),copy=house({seed:23}),seen=new Set();
 for(const id of ids){
  const parts=build(h,h.walls[0],id);
  assert.ok(parts.length>0);
  assert.deepEqual(parts,build(copy,copy.walls[0],id));
  seen.add(JSON.stringify(parts.map(p=>p.points)));
 }
 assert.equal(seen.size,ids.length);
});

test('wall21 · pilaster anchors and relief layers',()=>{
 const h=house(),w=h.walls[1],parts=id=>build(h,w,id);
 const centres=id=>[...new Set(parts(id).map(p=>xBounds(p).reduce((a,b)=>(a+b)/2).toFixed(6)))];
 assert.deepEqual(centres(5),centres(6));
 assert.deepEqual(centres(5),centres(7));
 assert.equal(parts(6).length,2*parts(5).length);
 assert.equal(parts(7).length,3*parts(5).length);
 assert.ok(parts(18).some(p=>p.z>0));
 assert.ok(parts(20).some(p=>edges(p.points).every(([[x,y],[u,v]])=>x!==u&&y!==v)));
});
