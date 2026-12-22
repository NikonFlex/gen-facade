import assert from 'node:assert/strict';
import test from 'node:test';
import {install} from '../tools/hybrid/gf821/install.mjs';

install();
install(); // Multiple clients may share the same process.
const {generate}=await import('../tools/hybrid/fresh/synth/core.mjs');
const {build}=await import('../tools/hybrid/fresh/synth/trim21.mjs');
const original=await import('../tools/hybrid/fresh/synth/trim21.mjs?control');
const {lib}=await import('../tools/hybrid/gf88/scan.mjs');
const {batch,attach}=await import('../tools/hybrid/gf820/scan.mjs');
const {project}=batch('train').find(item=>item.id==='551-h03');
const house=generate(lib,structuredClone(project.input));
const modified=(h,gf821)=>({...h,c:{...h.c,gf821}});
const parts=(h,id,scale=1)=>build(h,h.walls[0],id,{scale});

test('accepts only the four numeric codes and preserves native drawing by default',()=>{
 for(const bad of [undefined,null,true,'54',39.5,47,38,NaN]){
  assert.throws(()=>generate(lib,{...project.input,gf821:bad}),/gf821/);
 }
 for(const id of [39,40,45,47,54]){
  const reference=original.build(house,house.walls[0],id);
  assert(reference.length>0);
  assert.deepEqual(parts(house,id),reference);
  assert.deepEqual(parts(modified(house,id===39?54:39),id),reference);
 }
});

test('only height changes for planters and caps, independently of scale',()=>{
 for(const scale of [1,.75])for(const id of [54,39,40]){
  const dy=id===54?-.12:.16;
  const old=parts(house,id,scale).filter(p=>p.opening===0);
  const next=parts(modified(house,id),id,scale).filter(p=>p.opening===0);
  assert(old.length>0);
  assert.deepEqual(next,old.map(p=>({...p,points:p.points.map(([x,y])=>[x,y+dy])})));
 }
});

test('the raised cap can fail the floor clearance check',()=>{
 const first=parts(house,39).filter(p=>p.opening===0);
 const level=Math.max(...first.flatMap(p=>p.points.map(q=>q[1])))+.08;
 const h={...house,c:{...house.c,level}};
 assert(parts(h,39).some(p=>p.opening===0));
 assert(!parts(modified(h,39),39).some(p=>p.opening===0));
});

function leaf(parts,u,side){
 const group=parts.filter(p=>p.opening===0&&(p.points[0][0]-u)*side>0);
 assert(group.length>0);
 const distance=group.flatMap(p=>p.points.map(([x])=>(x-u)*side));
 return {inner:Math.min(...distance),width:Math.max(...distance)-Math.min(...distance),
  depth:Math.max(...group.map(p=>p.depth+p.z))};
}

test('both folded leaves keep their jamb and halve width at double projection',()=>{
 const {u}=house.walls[0].openings[0];
 for(const scale of [1,.75])for(const side of [-1,1]){
  const old=leaf(parts(house,45,scale),u,side);
  const next=leaf(parts(modified(house,45),45,scale),u,side);
  assert(Math.abs(old.inner-next.inner)<1e-8);
  assert(Math.abs(old.width/2-next.width)<1e-8);
  assert.equal(next.depth,2*old.depth);
 }
});

test('551-h03 keeps the original sill when adding planters below it',()=>{
 const {input}=attach(project,{code:54,scale:1},0);
 const initial=generate(lib,structuredClone(input));
 assert.match(initial.decor.log.find(r=>r.id===54&&r.wall===0).reason,/gf21-43/);
 const revised=generate(lib,{...structuredClone(input),gf821:54});
 assert(revised.decor.parts.some(p=>p.id===54));
 assert.deepEqual(revised.decor.parts.filter(p=>p.id!==54),house.decor.parts);
 assert.deepEqual(revised.walls,house.walls);
 assert.deepEqual(revised.metrics.finishes,house.metrics.finishes);
});
