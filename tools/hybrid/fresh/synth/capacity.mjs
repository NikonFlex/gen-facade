import assert from 'node:assert/strict';
import {geometryOnly,Constraint} from './core.mjs';
import {holdout,reference} from './control-plans.mjs';
import lib from './library.json' with {type:'json'};

export function cases(){
 const plans=Object.entries(lib.plans).map(([plan])=>[plan,{plan}]);
 for(const [name,points] of Object.entries({...reference,...holdout}))if(points)plans.push([name,{points,plan:'bar'}]);
 plans.push(['wings',{plan:'bar',wings:lib.wingExample.wings}],['customBay',{plan:'bay',bay:lib.bayExample.bay}]);
 const keep=[{wall:0,openings:[{kind:'entry',u:8,width:1.22,b:0,t:2.42,panes:1},
  {kind:'window',u:4,width:1.4,b:.6,t:2.45,panes:2}]}];
 const scenarios={
  base:{},quiet:{composition:'quiet'},open:{composition:'open'},
  terrace:{floors:1,deck:'terrace'},balcony:{floors:3,deck:'balcony'},
  down:{grade:12},up:{grade:-12,base:1.6},
  room:{rooms:[{id:'room',wall:0,floor:1,from:0,to:6,use:'living',floorArea:20,glassTarget:.18}]},
  'no-balcony':{floors:1,deck:'balcony'},'no-gap':{entryGap:6,keep}
 };
 return plans.flatMap(([family,shape])=>Object.entries(scenarios).map(([name,settings])=>({
  family,name,input:{...shape,width:16,depth:10,grade:0,deck:'none',floors:2,...settings}
 })));
}
export function signature(rows){
 return JSON.stringify(rows.map(row=>row.map(o=>[o.kind,...[o.u,o.b,o.t,o.width].map(v=>Math.round(v*1000))]).sort()));
}
export function experiment({family,name,input},seeds=25){
 const errors={},seen=new Set(),values={windows:[],windowRatio:[],glassRatio:[],frequency:[],longest:[]};
 let accepted=0,fixed=0,miss=0;
 for(let i=0;i<seeds;i++)for(const profile of Object.keys(lib.profiles)){
  const c={...input,profile,seed:4001+79*i};
  let h;
  try{h=geometryOnly(lib,c)}catch(e){
   if(!(e instanceof Constraint))throw e;
   errors[e.message]=(errors[e.message]??0)+1;
   continue;
  }
  accepted++;
  const rows=h.walls.map(w=>w.openings);
  seen.add(signature(rows));
  const copy=geometryOnly(lib,{...c,fixed:rows,roles:h.brief.roles,seed:77});
  assert.deepEqual(copy.walls,h.walls);
  assert.equal(copy.metrics.glassArea,h.metrics.glassArea);
  fixed++;
  const m=h.metrics;
  assert.ok(m.glassRatio>=0&&m.glassRatio<=m.windowRatio&&m.windowRatio<=m.openRatio);
  if(name==='room'){
   assert.equal(m.rooms.length,1);
   if(m.rooms[0].error>lib.layout.roomTolerance+1e-10)miss++;
  }
  for(const key of Object.keys(values)){
   const v=key==='longest'?Math.max(...m.walls.flatMap(w=>w.levels.map(l=>l.longestBlank))):m[key];
   assert.ok(Number.isFinite(v));
   values[key].push(v);
  }
 }
 const ranges=Object.fromEntries(Object.entries(values).map(([k,a])=>[k,a.length?
  [Math.min(...a),Math.max(...a)].map(n=>+n.toFixed(5)).join('…'):'-']));
 return {family,name,accepted,unique:seen.size,fixed,miss,...ranges,errors};
}
