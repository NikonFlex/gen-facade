import {lib,T} from './audit-input.mjs';
import assert from 'node:assert/strict';
import {geometryOnly,roofTriangles,Constraint} from './core.mjs';
import {wallBase} from './wings.mjs';
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-6,a+' vs '+b);
function trianglesArea(points){
 const pts=points.map(p=>new T.Vector2(...p));
 return T.ShapeUtils.triangulateShape(pts,[]).reduce((s,ids)=>s+Math.abs(T.ShapeUtils.area(ids.map(i=>pts[i]))),0);
}
function surface(h){
 const projected=roofTriangles(h,T).map(tri=>tri.map(([x,,z])=>new T.Vector2(x,z)));
 close(projected.reduce((n,tri)=>n+Math.abs(T.ShapeUtils.area(tri)),0),h.storeys[0].area);
 for(const w of h.walls){
  const area=trianglesArea([...wallBase(w,true),...w.top.slice().reverse()]);
  const plinth=-w.length*(w.ground[0]+w.ground[1])/2;
  const cut=w.join?(w.join.to-w.join.from)*wallBase(w,true).slice(1,-1).filter(p=>p[1]<0).reduce((s,p)=>s-p[1]/2,0):0;
  close(area,h.metrics.walls[w.index].envelopeArea+plinth-cut);
 }
}
function axes(h,base){
 let count=0,same=0;
 for(const w of base.walls){
  if(h.walls[w.index].join)continue;
  const next=h.walls[w.index].openings;
  for(const o of w.openings.filter(o=>o.kind==='window')){
   count++;
   same+=Number(next.some(p=>p.kind==='window'&&Math.floor(p.b/h.c.level)===Math.floor(o.b/h.c.level)&&Math.abs(o.u-p.u)<=h.r.axisTolerance));
  }
 }
 return [count,same];
}
function attempt(input,stats){
 const before=geometryOnly(lib,{...input,wings:[]});
 let h;
 try{h=geometryOnly(lib,input)}catch(e){
  if(!(e instanceof Constraint))throw e;
  stats.rejected[e.message]=(stats.rejected[e.message]??0)+1;
  return;
 }
 surface(h);
 const fixed=h.walls.map(w=>w.openings);
 const copy=geometryOnly(lib,{...input,roles:h.brief.roles,fixed});
 assert.deepEqual(copy.walls,h.walls);
 assert.deepEqual(copy.metrics,h.metrics);
 const keep=before.walls.filter(w=>!h.walls[w.index].join).map(w=>({wall:w.index,openings:w.openings}));
 const preserved=geometryOnly(lib,{...input,keep});
 for(const item of keep)assert.deepEqual(preserved.walls[item.wall].openings,item.openings);
 stats.kept+=axes(preserved,before)[1];
 const [total,matched]=axes(h,before);
 stats.axes+=total;stats.matched+=matched;stats.passed++;
}
const sites={bar:[1,1,7],cut:[2,.6,3.3],wing:[1,.5,3.7],bay:[1,1,5],court:[1,1,7]};
console.log('plan\troof\tn\tpassed\told_axes\tmatched_axes\tkept_axes\trejections');
for(const [plan,[wall,from,to]] of Object.entries(sites))for(const roof of Object.keys(lib.roofs)){
 const stat={axes:0,matched:0,kept:0,passed:0,rejected:{}};
 for(const profile of Object.keys(lib.profiles))for(const floors of [2,3])for(const grade of [0,12])for(const seed of [0,31]){
  const wing={wall,from,to,roof,floors:floors-1,depth:4,rise:roof==='flat'?0:1.25};
  attempt({plan,profile,floors,grade,seed,wings:[wing]},stat);
 }
 assert.equal(stat.kept,stat.axes);
 console.log([plan,roof,32,stat.passed,stat.axes,stat.matched,stat.kept,JSON.stringify(stat.rejected)].join('\t'));
}
