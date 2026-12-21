import test from 'node:test';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {build,ids} from '../tools/hybrid/fresh/synth/roof21.mjs';

const examples=[
 [[109,111,116,117,118,119,121,129],1,{plan:'bar'}],
 [[110,112,113,114,115,130],2,{plan:'bar'}],
 [[127,128],1,{plan:'bar',roof:'flat'}]
];
const extent=(p,i)=>[Math.min(...p.points.map(q=>q[i])),Math.max(...p.points.map(q=>q[i]))];
const overlap=([a,b],[c,d])=>Math.min(b,d)-Math.max(a,c)>1e-8;
function check(w,p){
 assert.ok(p.points.length>=3&&p.depth>0&&p.z>=0&&Number.isFinite(p.z+p.depth));
 assert.equal(new Set(p.points.map(q=>q.join(','))).size,p.points.length);
 assert.match(p.color,/^#[a-f\d]{6}$/i);
 let area=0;
 for(const [i,[u,y]] of p.points.entries()){
  assert.ok(Number.isFinite(u+y)&&u>=-1e-8&&u<=w.length+1e-8);
  const [v,t]=p.points[(i+1)%p.points.length];
  area+=u*t-v*y;
  const side=([a,b],[c,d],[e,f])=>(c-a)*(f-b)-(d-b)*(e-a);
  const a=[u,y],b=[v,t];
  for(let j=i+2;j<p.points.length;j++){
   if(!i&&j===p.points.length-1)continue;
   const c=p.points[j],d=p.points[(j+1)%p.points.length];
   assert.ok(side(a,b,c)*side(a,b,d)>0||side(c,d,a)*side(c,d,b)>0||
    Math.max(u,v)<Math.min(c[0],d[0])||Math.min(u,v)>Math.max(c[0],d[0])||
    Math.max(y,t)<Math.min(c[1],d[1])||Math.min(y,t)>Math.max(c[1],d[1]));
  }
 }
 assert.ok(area>1e-8);
 for(const o of w.openings)assert.ok(!overlap(extent(p,0),[o.u-o.width/2,o.u+o.width/2])||
  !overlap(extent(p,1),[o.b,o.t]));
}

test('only supported variants, no substitutes',()=>{
 assert.deepEqual(ids,examples.flatMap(([group])=>group).sort((a,b)=>a-b));
 const h=geometryOnly(lib);
 for(const id of [108,120,122,123,124,125,126,131,132,133])
  for(const w of h.walls)assert.deepEqual(build(h,w,id),[]);
 assert.deepEqual(build(null,null,109),[]);
});
for(const [group,index,c] of examples)for(const id of group)test('roof '+id,()=>{
 const h=geometryOnly(lib,c),w=h.walls[index],before=structuredClone(h);
 const base=build(h,w,id);
 assert.ok(base.length);
 assert.deepEqual(base,build(h,w,id,{scale:1,color:null,material:null}));
 for(const scale of [.75,1,1.25]){
  const opts={scale,color:'#f00baa',material:null};
  const parts=build(h,w,id,opts);
  assert.ok(parts.length);
  for(const p of parts){
   check(w,p);
   assert.equal(p.color,opts.color);
  }
  assert.deepEqual(parts,JSON.parse(JSON.stringify(parts)));
 }
 assert.notDeepEqual(build(h,w,id,{scale:.75}),build(h,w,id,{scale:1.25}));
 assert.deepEqual(h,before);
 const other=geometryOnly(lib,{plan:'bar',roof:c.roof?'gable':'flat'});
 assert.deepEqual(build(other,other.walls[index],id),[]);
});

// Separating axes for convex sections. On a concave section this is
// conservative (checks its hull). Face contact is allowed.
function collide(p,q){
 if(!overlap([p.z,p.z+p.depth],[q.z,q.z+q.depth]))return false;
 for(const {points} of [p,q])for(const [i,[x,y]] of points.entries()){
  const [u,v]=points[(i+1)%points.length];
  const project=part=>{
   const values=part.points.map(([a,b])=>a*(y-v)+b*(u-x));
   return [Math.min(...values),Math.max(...values)];
  };
  if(!overlap(project(p),project(q)))return false;
 }
 return true;
}
const wing={plan:'bar',wings:[{wall:1,from:1,to:7,depth:3,floors:1,roof:'gable',rise:1}]};
test('compatible parts have no volume in common, including folds and mixed scales',()=>{
 for(const c of [{plan:'bar',roof:'flat'},wing,{plan:'court'},{plan:'bar',roof:'hip'},
  {plan:'bar',roof:'shed'},{plan:'bar',fold:.6,ridgeAt:.2,breakRun:.8,width:7,deck:'none'}]){
  const h=geometryOnly(lib,c);
  for(const w of h.walls)for(const scale of [.75,1.25]){
   const seen=[];
   for(const id of ids)for(const p of build(h,w,id,{scale:id%2?scale:2-scale})){
    check(w,p);
    for(const q of seen)assert.ok(!collide(p,q),JSON.stringify({c,i:w.index,id,previous:q.id,p,q}));
    seen.push({...p,id});
   }
  }
 }
});

test('low edges only, recess setbacks, lower wing and host joint',()=>{
 const h=geometryOnly(lib,wing);
 assert.deepEqual(build(h,h.walls[1],109),[]);
 const low=build(h,h.walls[4],109)[0];
 assert.ok(extent(low,0)[0]>=.8-1e-8);
 assert.ok(extent(low,1)[1]<h.eaves);
 const court=geometryOnly(lib,{plan:'court'});
 const g=build(court,court.walls[4],110);
 assert.ok(g.length&&g.every(p=>extent(p,0)[0]>=.8-1e-8&&extent(p,0)[1]<=court.walls[4].length-.8+1e-8));
 const shed=geometryOnly(lib,{plan:'bar',roof:'shed'});
 assert.ok(build(shed,shed.walls[0],116).length);
 for(const w of shed.walls.slice(1))assert.deepEqual(build(shed,w,116),[]);
});

test('fixed and keep preserve openings and shift the downpipe as one assembly',()=>{
 const c={plan:'bar'},base=geometryOnly(lib,c),rows=base.walls.map(w=>w.openings);
 const start=build(base,base.walls[1],117)[0];
 rows[1]=[{...rows[2][0],u:1.15}];
 for(const input of [{fixed:rows},{keep:[{wall:1,openings:rows[1]}]}]){
  const h=geometryOnly(lib,{...c,...input}),w=h.walls[1],before=structuredClone(h);
  for(const id of [117,118,119]){
   const parts=build(h,w,id);
   assert.ok(parts.length&&extent(parts[0],0)[0]>extent(start,0)[1]);
   for(const p of parts)check(w,p);
  }
  assert.deepEqual(h,before);
  w.openings=[{u:w.length/2,width:w.length,b:0,t:2}];
  for(const id of [117,118,119])assert.deepEqual(build(h,w,id),[]);
 }
});

test('palette, unsupported settings and a blocked strip',()=>{
 const h=geometryOnly(lib,{plan:'bar'}),w=h.walls[1];
 h.colors={trim:'#abbaac',roof:'#321abc'};
 assert.equal(build(h,w,109)[0].color,h.colors.roof);
 assert.equal(build(h,w,111)[0].color,h.colors.trim);
 for(const scale of [.74,1.26,Infinity,NaN])assert.deepEqual(build(h,w,109,{scale}),[]);
 w.openings=[{u:w.length/2,width:w.length,b:0,t:h.eaves}];
 for(const id of examples[0][0].filter(id=>id!==129))assert.deepEqual(build(h,w,id),[]);
});

test('documented overrides reproduce each nonempty result on the same seed',()=>{
 const doc=readFileSync(new URL('../docs/hybrid/gf21/roof21.md',import.meta.url),'utf8');
 const cases=JSON.parse(doc.split('```json\n')[1].split('```')[0]);
 assert.deepEqual(cases,examples);
 for(const [group,index,c] of cases){
  const first=geometryOnly(lib,{...lib.defaults,...c}),second=geometryOnly(lib,{...lib.defaults,...c});
  for(const id of group){
   const parts=build(first,first.walls[index],id);
   assert.ok(parts.length);
   assert.deepEqual(parts,build(second,second.walls[index],id));
  }
 }
});

// A conservative plan envelope includes the entire height of each prism.
function envelope(w,p){
 const [x,y]=w.start,dx=(w.end[0]-x)/w.length,dy=(w.end[1]-y)/w.length;
 const at=(u,d)=>[x+dx*u+dy*d,y+dy*u-dx*d];
 const [a,b]=extent(p,0),[lo,hi]=extent(p,1),t=p.z+p.depth;
 return {points:[at(a,p.z),at(b,p.z),at(b,t),at(a,t)],z:lo,depth:hi-lo};
}

test('outside corners and returns stay clear in plan',()=>{
 for(const c of [wing,{plan:'cut',roof:'hip'},{plan:'court',roof:'flat'},{plan:'court'},
  {plan:'wing',roof:'shed'},{plan:'bay',roof:'gable'}]){
  const h=geometryOnly(lib,c),seen=[];
  for(const w of h.walls){
   const parts=[];
   for(const id of ids)for(const p of build(h,w,id,{scale:1.25})){
    const box=envelope(w,p);
    for(const q of seen)assert.ok(!collide(box,q),[c.plan,w.index,id,q.wall,q.id].join('/'));
    parts.push({...box,wall:w.index,id});
   }
   seen.push(...parts);
  }
 }
});
