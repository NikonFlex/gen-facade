import {installSlope} from '../gf84/slope.mjs';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
installSlope();
const {lib}=await import('../gf84/run.mjs');
const {generate,elevation21}=await import('../fresh/synth/core.mjs');
const {applyPatch}=await import('../gf8/gallery/patch.mjs');

// One representative segment per orientation. The entrance takes precedence.
export function facades(h) {
 const chosen=new Map();
 for(const w of h.walls) {
  const d=w.end.map((end,i)=>Math.round((end-w.start[i])/w.length)).join(',');
  const score=w.openings.some(o=>o.kind==='entry')?Infinity:w.length;
  if(!chosen.has(d)||chosen.get(d).score<score) chosen.set(d,{w,score});
 }
 assert.equal(chosen.size,4);
 return [...chosen.values()].map(({w})=>({wall:w.index,svg:elevation21(h,w)}));
}
for(const id of process.argv.slice(2)) {
 assert.match(id,/^h\d{2}$/);
 const doc=JSON.parse(readFileSync('outputs/gf85/rows/'+id+'.json'));
 const images={},projects={};
 for(const t of doc.groups.flat()) {
  if(!t.ok||projects[t.hash])continue;
  const p=applyPatch(doc.project,t.patch);
  projects[t.hash]=facades(generate(lib,p.input)).map(({wall,svg})=>{
   const key=createHash('sha256').update(svg).digest('hex');
   images[key]=svg;
   return {wall,key};
  });
 }
 console.log(JSON.stringify({id,images,projects}));
}
