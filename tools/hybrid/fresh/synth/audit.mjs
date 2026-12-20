import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
import {Constraint,geometryOnly,roofTriangles} from './core.mjs';
const lib=JSON.parse(readFileSync(new URL('./library.json',import.meta.url)));
const T=await import(pathToFileURL(resolve(process.argv[2]??'tmp/hybrid/fresh/handout/volumes/three.module.js')));
const area=pts=>Math.abs(pts.reduce((v,[x,y],i)=>{
 const [a,b]=pts[(i+1)%pts.length];
 return v+x*b-y*a;
},0))/2;
function surface(h){
 const triangles=roofTriangles(h,T);
 const footprint=triangles.reduce((v,tri)=>v+area(tri.map(([x,,z])=>[x,z])),0);
 assert.ok(Math.abs(footprint-area(h.pts))<1e-6);
 const heights=triangles.flat().map(p=>p[1]);
 assert.ok(Math.min(...heights)>=h.eaves-1e-6);
 const rise=h.c.roof==='flat'?0:h.c.rise;
 assert.ok(Math.abs(Math.max(...heights)-h.eaves-rise)<1e-6);
}
function* cases(plan,roof){
 for(const floors of [1,2,3])for(const deck of Object.keys(lib.decks)){
  for(const grade of [-12,0,12])for(const profile of Object.keys(lib.profiles)){
   for(const seed of [23,814])yield {plan,roof,floors,deck,grade,profile,seed};
  }
 }
}
function audit(plan,roof){
 const reasons={},layouts=new Set();
 let total=0,passed=0;
 for(const settings of cases(plan,roof)){
  total++;
  try{
   const h=geometryOnly(lib,settings);
   surface(h);
   const fixed=h.walls.map(w=>w.openings);
   assert.deepEqual(geometryOnly(lib,{...settings,fixed,seed:1}).walls,h.walls);
   layouts.add(JSON.stringify(fixed));passed++;
  }catch(e){
   if(!(e instanceof Constraint))throw e;
   reasons[e.message]=(reasons[e.message]??0)+1;
  }
 }
 return [plan,Number(plan===lib.holdout),roof,total,passed,layouts.size,JSON.stringify(reasons)];
}
console.log('plan\tholdout\troof\ttotal\tpassed\tunique_openings\tfirst_rejection');
for(const plan of Object.keys(lib.plans))for(const roof of Object.keys(lib.roofs))console.log(audit(plan,roof).join('\t'));
