import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {generate,roofTriangles} from './core.mjs';
import {projectRoof} from './roofview.mjs';
const lib=JSON.parse(readFileSync(process.argv[2]));
const T=await import(new URL('file://'+process.cwd()+'/tmp/hybrid/fresh/handout/volumes/three.module.js'));
const variants={flat:{},shed:{},hip:{},gable:{},shift:{ridgeAt:.35},fold:{fold:.55},both:{ridgeAt:.35,fold:.55}};
const fmt=x=>x.toFixed(7);
function meshArea(h){
 const triangles=roofTriangles(h,T);
 return triangles.reduce((n,[[x,,z],[u,,v],[a,,b]])=>n+Math.abs((u-x)*(b-z)-(a-x)*(v-z))/2,0);
}
function report(id,type,h){
 const top=projectRoof(h,{azimuth:0,elevation:90});
 assert.ok(Math.abs(meshArea(h)-h.storeys[0].area)<1e-6);
 assert.ok(Math.abs(top.roof-h.storeys[0].area)<1e-6&&top.body===0);
 for(const azimuth of [0,45,90,180,270])for(const elevation of [0,20]){
  const r=projectRoof(h,{azimuth,elevation}),fine=projectRoof(h,{azimuth,elevation,step:.005});
  assert.ok(r.share>=0&&r.share<=1);
  console.log([id,type,h.c.floors,azimuth,elevation,fmt(r.body),fmt(r.roof),fmt(r.share),
   fmt(fine.share),fmt(Math.abs(r.share-fine.share)),fmt(r.roof-r.blocks[0].roof)].join('\t'));
 }
}
console.log('plan type floors azimuth elevation body roof share fine error wingRoof'.split(' ').join('\t'));
for(const plan of Object.keys(lib.plans))for(const floors of [1,2]){
 const c={plan,floors,deck:'none',grade:0,width:12,depth:8};
 const fixed=generate(lib,c).walls.map(w=>w.openings);
 for(const [type,opts] of Object.entries(variants)){
  const roof=Object.hasOwn(lib.roofs,type)?type:'gable';
  if(type==='hip'&&!['bar','cut'].includes(plan)){
   assert.throws(()=>generate(lib,{...c,roof}),/выпуклого/);
   continue;
  }
  const h=generate(lib,{...c,roof,...opts,fixed});
  assert.deepEqual(h.walls.map(w=>w.openings),fixed);
  report(plan,type,h);
 }
}
report('wings','hip',generate(lib,lib.wingExample));
report('wings','both',generate(lib,{...lib.wingExample,roof:'gable',ridgeAt:.42,fold:.55}));
