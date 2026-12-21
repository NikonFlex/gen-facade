import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {frame} from '../tools/hybrid/fresh/synth/details.mjs';
import {build,ids} from '../tools/hybrid/fresh/synth/door21.mjs';

const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const all=Array.from({length:15},(_,i)=>59+i);
const base=geometryOnly(lib),glass='#90dfee',paint='#d45612',eps=1e-8;
const entry={kind:'entry',u:6,b:0,t:2.55,width:1.8,panes:1};
function house(variant,changes={},others=[]){
 const openings=[{...entry,variant,...changes},...others];
 const h=geometryOnly(lib,{deck:'none',keep:[{wall:0,openings}]});
 h.colors={glass,trim:'#eeeeee',door:'#463018'};
 return h;
}
const draw=(h,id,opts)=>build(h,h.walls[0],id,opts);
const project=(points,[a,b])=>{
 const values=points.map(([x,y])=>a*x+b*y);
 return [Math.min(...values),Math.max(...values)];
};
const overlaps=([a,b],[c,d])=>a<d-eps&&c<b-eps;
function collision(a,b){
 if(!overlaps([a.z,a.z+a.depth],[b.z,b.z+b.depth]))return false;
 return [a.points,b.points].every(poly=>poly.every(([x,y],i)=>{
  const [u,v]=poly[(i+1)%poly.length],axis=[v-y,x-u];
  return overlaps(project(a.points,axis),project(b.points,axis));
 }));
}
function checkShape(p,w,id){
 assert.equal(p.opening,w.openings.findIndex(o=>o.kind==='entry'));
 assert.match(p.color,/^#[a-f0-9]{6}$/i);
 assert.ok(p.z>=0&&p.depth>0&&Number.isFinite(p.z+p.depth));
 const o=w.openings[p.opening],points=p.points;
 assert.ok(points.length>=3);
 for(const [i,[x,y]] of points.entries()){
  assert.ok(x>=0&&x<=w.length&&y>=o.b&&y<=lib.defaults.level);
  if(id<=68){
   assert.ok(Math.abs(x-o.u)<=o.width/2-frame.edge+eps);
   assert.ok(y>=o.b+frame.edge-eps&&y<=o.t-frame.edge+eps);
  }
  const [u,v]=points[(i+1)%points.length];
  for(const [j,[a,b]] of points.entries())if(j!==i&&j!==(i+1)%points.length)
   assert.ok((u-x)*(b-y)-(v-y)*(a-x)>eps,'simple convex CCW');
 }
}
function checkSet(parts,w,id){
 assert.ok(parts.length>0,'missing '+id);
 for(const [i,p] of parts.entries()){
  checkShape(p,w,id);
  for(const q of parts.slice(i+1))assert.ok(!collision(p,q),JSON.stringify({id,p,q}));
 }
}

test('gf830 · contract, fixed replay and keep on all 15 positions',()=>{
 assert.deepEqual(ids,all);
 const h=house('glazed'),before=structuredClone(h);
 const fixed=geometryOnly(lib,{deck:'none',fixed:h.walls.map(w=>w.openings)});
 fixed.colors=h.colors;
 const distinct=new Set();
 for(const id of all){
  const shapes=draw(h,id);
  checkSet(shapes,h.walls[0],id);
  assert.deepEqual(shapes,draw(fixed,id));
  distinct.add(JSON.stringify(shapes.map(p=>p.points)));
  assert.deepEqual(build(h,h.walls[1],id),[]);
 }
 assert.equal(distinct.size,all.length);
 assert.deepEqual(h,before);
});

for(const id of all)test('gf830 · '+id+' · scale, override, no exit, no threshold change',()=>{
 const h=house('glazed'),w=h.walls[0],before=structuredClone(h);
 const results=[.75,1.25].map(scale=>draw(h,id,{scale,color:paint,material:null}));
 for(const parts of results){
  checkSet(parts,w,id);
  assert.ok(parts.some(p=>p.color===paint));
 }
 assert.notDeepEqual(...results);
 assert.deepEqual(h,before);
 assert.deepEqual(build(h,{...w,openings:[{...entry,kind:'exit'}]},id),[]);
 assert.deepEqual(build(h,{...w,openings:[{...entry,b:.1}]},id),[]);
 assert.deepEqual(draw({...h,decks:[]},id),[]);
});

test('gf830 · only the supplied variant permits glass, with exactly one transom',()=>{
 for(const id of all.filter(i=>i<=67)){
  for(const [v,count] of [[undefined,0],['transom',1],['glazed',id===62?2:id===63||id===67?3:id===61?2:1]]){
   const h=house(v),parts=draw(h,id);
   checkSet(parts,h.walls[0],id);
   const inserts=parts.filter(p=>p.color===glass);
   assert.equal(inserts.length,count,id+' '+v);
   for(const p of inserts){
    assert.equal(p.z,0);
    if(v==='transom')assert.ok(p.points.every(([,y])=>y>=2));
    assert.ok(!parts.some(q=>q!==p&&collision({...p,depth:1},q)));
   }
  }
 }
});

test('gf830 · opening sizes, infill and absent palette',()=>{
 for(const id of all){
  const parts=draw(base,id);
  if(id===61||id===62)assert.deepEqual(parts,[]);
  else checkSet(parts,base.walls[0],id);
 }
 const short=house('transom',{t:2.1});
 for(const id of all.filter(i=>i<=67))assert.deepEqual(draw(short,id),[]);
 assert.deepEqual(draw(house('unknown'),60),[]);
 assert.deepEqual(draw(base,74),[]);
 assert.deepEqual(build(null,null,59),[]);
});

test('gf830 · prefer other pier, decline if neither side fits',()=>{
 const window=u=>({kind:'window',u,b:.35,t:2.5,width:1,panes:1});
 const left=house(null,{},[window(7.79)]),tight=house(null,{},[window(7.79),window(4.21)]);
 const box=draw(left,72);
 assert.ok(box.length&&box.every(p=>p.points.every(([x])=>x<5.1)));
 assert.deepEqual(draw(tight,72),[]);
 assert.ok(draw(tight,60).length);
});

test('gf830 · wing join, platform and floor constrain a portal independently of leaf',()=>{
 const h=house(null),w=h.walls[0];
 w.join={from:7,to:9,top:[[7,3],[9,3]]};
 assert.deepEqual(draw(h,70),[]);
 assert.ok(draw(h,59).length);
 delete w.join;
 h.platforms.push({center:[6,2.7,.06],size:[2,.2,.12]});
 assert.deepEqual(draw(h,70),[]);
 assert.ok(draw(h,59).length);
 h.platforms.pop();
 h.c.level=2.9;
 assert.deepEqual(draw(h,70),[]);
});

test('gf830 · all five library footprints and upper exits, repeated seed',()=>{
 for(const plan of ['bar','cut','wing','bay','court']){
  const h=geometryOnly(lib,{plan}),again=geometryOnly(lib,{plan});
  const w=h.walls[0],saved=structuredClone(w.openings);
  assert.ok(w.openings.some(o=>o.kind==='exit'));
  for(const id of all){
   const parts=draw(h,id);
   assert.deepEqual(parts,draw(again,id));
   assert.equal(parts.length>0,![61,62].includes(id));
   for(const p of parts)assert.equal(w.openings[p.opening].kind,'entry');
  }
  assert.deepEqual(w.openings,saved);
 }
});

test('gf830 · real canopy and deck partitions',()=>{
 const covered=geometryOnly(lib,{deck:'none',canopy:true});
 assert.deepEqual(draw(covered,70),[]);
 assert.ok(draw(covered,69).length);
 const screens=['left','right'].map(side=>({deck:0,side,near:0,far:1.5,height:2,inset:1.42,thickness:.1}));
 const screened=geometryOnly(lib,{screens});
 for(const id of [71,72])assert.deepEqual(draw(screened,id),[]);
 assert.ok(draw(screened,73).length);
});

test('gf830 · material swatch, explicit colour and bad options',()=>{
 const h=house();
 h.coatings={wood:{color:'#bb6025'}};
 assert.equal(draw(h,59,{material:'wood'})[0].color,'#bb6025');
 assert.equal(draw(h,59,{material:'wood',color:paint})[0].color,paint);
 for(const opts of [{scale:NaN},{scale:.74},{scale:1.26},{color:'red'}])assert.deepEqual(draw(h,59,opts),[]);
});

test('gf830 · lower width bounds, board continuity and full slab coverage',()=>{
 for(const [id,width] of [[61,1.30],[62,1.56]]){
  assert.deepEqual(draw(house(undefined,{width:width-.001}),id),[]);
  assert.ok(draw(house(undefined,{width}),id).length);
 }
 const small=house('glazed',{width:.8,t:2});
 for(const id of [59,60,63,64,65,66,68]){
  const parts=draw(small,id,{scale:1.25});
  checkSet(parts,small.walls[0],id);
  if(id===68)continue;
  const front=parts.filter(p=>p.z===0);
  const surface=front.reduce((a,{points:[[x,y],,[r,t]]})=>a+(r-x)*(t-y),0);
  assert.ok(Math.abs(surface-(.8-2*frame.edge)*(2-2*frame.edge))<eps);
  if(id===66)assert.ok(parts.some(p=>p.z>0&&p.points.some(([,y])=>y<.15)&&p.points.some(([,y])=>y>1.5)));
 }
});

test('gf830 · documented overrides reproduce counts and unchanged geometry',()=>{
 const doc=readFileSync(new URL('../docs/hybrid/gf21/door21.md',import.meta.url),'utf8');
 const cases=JSON.parse(doc.match(/\x60{3}json\n([\s\S]*?)\n\x60{3}/)[1]);
 const seen=[];
 for(const {overrides,counts} of cases){
  const h=geometryOnly(lib,{...lib.defaults,...overrides}),saved=structuredClone(h);
  for(const [key,n] of Object.entries(counts)){
   const id=Number(key),parts=draw(h,id);
   assert.equal(parts.length,n,key);
   assert.deepEqual(JSON.parse(JSON.stringify(parts)),parts);
   checkSet(parts,h.walls[0],id);
   seen.push(id);
  }
  assert.deepEqual(h,saved);
 }
 assert.deepEqual(seen.sort((a,b)=>a-b),all);
});

test('gf830 · window casing occupies the pier above the sill',()=>{
 const windows=[4.08,7.92].map(u=>({kind:'window',u,b:.35,t:2.55,width:1,panes:1}));
 const c={deck:'none',keep:[{wall:0,openings:[entry,...windows]}]};
 const plain=geometryOnly(lib,c),cased=geometryOnly(lib,{...c,casing:'crown'});
 assert.ok(draw(plain,71).length);
 assert.deepEqual(draw(cased,71),[]);
 assert.ok(draw(cased,73).length);
});
