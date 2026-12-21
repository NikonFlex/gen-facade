import {readFileSync} from 'node:fs';
import {strict as assert} from 'node:assert';
import {generate,roofAt} from '../synth/core.mjs';
import {scheme} from '../forms22.mjs';

// Compare like-sized houses. No use of the profile-specific widths of the gallery.
const lib=JSON.parse(readFileSync(process.argv[2]));
const sizes=[[12,8,2],[10,10,1],[16,11,2],[15,7,1],[11,9,2]];
function signature(h){
 const bin=x=>Math.round(x*10);
 const grid=Array.from({length:41},(_,i)=>i/40);
 const z=(u,v)=>roofAt(h,u*h.c.width,v*h.c.depth)-h.eaves;
 const outline=fn=>grid.map(a=>bin(Math.max(...grid.map(b=>fn(a,b)))));
 const top=[outline(z),outline((v,u)=>z(u,v))];
 const openings=h.walls.map(w=>w.openings.map(o=>[o.kind,bin(o.u),bin(o.width),bin(o.b),bin(o.t)]));
 return [top,openings,top.map(side=>side.map(y=>Math.round(y/5)))];
}
function groups(examples,type){
 const by=new Map();
 for(const [i,[roof,openings,coarse]] of examples.entries()){
  const key=JSON.stringify([type===1?null:type===3?coarse:roof,type===0?null:openings]);
  if(!by.has(key))by.set(key,[]);
  by.get(key).push(i+1);
 }
 const n=by.size,duplicates=[...by.values()].filter(g=>g.length>1);
 return {n,duplicates};
}
const rows=sizes.map(([width,depth,floors],k)=>{
 const input={plan:'bar',seed:824,width,depth,floors,roof:'gable',rise:2,deck:'none',grade:0,theme:0};
 const profiles=Array.from({length:24},(_,i)=>scheme({input,style:i+1},k));
 const examples=profiles.map(c=>{
  const h=generate(lib,{...c,decor:null});
  assert.equal(h.walls.length,4);
  return signature(h);
 });
 const [tops,windows,both,coarse]=[0,1,2,3].map(type=>groups(examples,type));
 assert.equal(groups(examples.map(()=>examples[0]),2).n,1);
 return {width,depth,floors,tops,windows,both,coarse};
});
console.log(JSON.stringify(rows,null,2));
