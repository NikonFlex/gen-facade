import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {generate,Constraint} from './core.mjs';
const lib=JSON.parse(readFileSync(process.argv[2]));
const cases={open:[],low:[[5,5.5,7,6.5,.3]],high:[[5,5.5,7,6.5,3]],blocked:[[0,5.5,12,6.5,1]]};
function separate(poly,[a,b,c,d]){
 const box=[[a,b],[a,d],[c,d],[c,b]];
 const axes=poly.map(([x,z],i)=>{
  const [u,v]=poly[(i+1)%poly.length];
  return [z-v,u-x];
 });
 return [[1,0],[0,1],...axes].some(([s,t])=>{
  const dot=([x,z])=>s*x+t*z;
  const p=poly.map(dot),q=box.map(dot);
  return Math.max(...p)<=Math.min(...q)+1e-8||Math.max(...q)<=Math.min(...p)+1e-8;
 });
}
function verify(r){
 assert.ok(r.ratio>=1-1e-8);
 assert.ok(r.candidates[0].length<=r.candidates[1].length+1e-8);
 for(const poly of r.paving){
  for(const p of [...r.site.obstacles,...r.site.extra])assert.ok(separate(poly,p));
  for(const [x,z] of poly)assert.ok(x>=0&&x<=12&&z>=r.stairs.foot-1e-8&&z<=r.site.depth+1e-8);
 }
}
function run(c,site,name){
 const base=[c.wings?'wings':c.plan,c.base,site.gate,site.mode,name];
 let h;
 try{h=generate(lib,{...c,site})}catch(e){
  if(!(e instanceof Constraint&&name==='blocked'&&e.message.includes('Нет прохода')))throw e;
  console.log([...base,0,...Array(7).fill('-')].join('\t'));return;
 }
 assert.notEqual(name,'blocked');
 const r=h.metrics.approach;
 verify(r);
 assert.deepEqual(h.walls.map(w=>w.openings),c.fixed);
 const fields=[r.crossing,r.direct,r.length,r.ratio,r.visible].map(v=>v.toFixed(5));
 console.log([...base,1,...fields,r.turns.length,r.stairs.risers].join('\t'));
 return r;
}
console.log('plan base gate mode screen accepted crossing direct length ratio seen turns risers'.split(' ').join('\t'));
for(const input of [...Object.keys(lib.plans).map(plan=>({plan})),lib.wingExample]){
 for(const base of [.45,1.2]){
  const c={width:12,depth:8,deck:'terrace',...input,base};
  c.fixed=generate(lib,c).walls.map(w=>w.openings);
  for(const gate of [6,2])for(const mode of ['short','square']){
   const site={gate,mode,depth:9,gateWidth:1.6,width:1};
   const [,low,high]=Object.entries(cases).map(([name,obstacles])=>run(c,{...site,obstacles},name));
   assert.deepEqual(low.path,high.path);
   assert.ok(low.visible>=high.visible);
  }
 }
}
