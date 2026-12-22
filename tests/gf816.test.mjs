import assert from 'node:assert/strict';
import test from 'node:test';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {lib,read} from '../tools/hybrid/gf88/scan.mjs';
import {screen} from '../tools/hybrid/gf810/menu.mjs';
import {expand,margin} from '../tools/hybrid/gf816/menu.mjs';

test('area cap and headroom are resolved together across a pair of windows',()=>{
 const xs=[{kind:'window',width:1.5,b:.3,t:2.55},{kind:'window',width:1.5,b:.3,t:2.55}];
 assert.equal(margin(xs,[0,1],6.75,.2,.1),.4);
 assert.equal(margin(xs,[0,1],20,.2,.1),0);
});

test('proposals preserve the whole composition and leave the input and doors untouched',()=>{
 for(const id of ['h29','h40']){
  const project=read('outputs/gf815/series/source/houses/'+id+'/project.json');
  const h=generate(lib,structuredClone(project.input));
  const item={project,widths:h.walls.map(w=>w.length)};
  const original=structuredClone(project);
  const a=expand(item,h,new Set());
  assert.deepEqual(project,original);
  assert(a.options.length>0&&a.options.length<=12);
  assert.equal(new Set(a.options.map(x=>JSON.stringify(x.x.coords))).size,a.options.length);
  for(const opt of a.options){
   assert.deepEqual(screen(h,opt.project),[]);
   const p=structuredClone(project);
   p.input.fixed=opt.project.input.fixed;
   p.yard.garden='3';
   assert.deepEqual(opt.project,p);
   assert.equal(opt.hint.length,6);
   assert(opt.hint.every(Number.isFinite));
  }
  if(id==='h29')assert(a.options.some(o=>o.x.down<0&&o.x.dw>0));
  const seen=new Set(a.options.map(o=>JSON.stringify(o.project.input.fixed)));
  assert(expand(item,h,seen).options.every(o=>!seen.has(JSON.stringify(o.project.input.fixed))));
 }
});

test('fresh sample excludes repeated outlines before collecting labels',async()=>{
 const {fresh}=await import('../tools/hybrid/gf816/scan.mjs');
 const list=fresh();
 assert.equal(list.length,48);
 assert.equal(new Set(list.map(d=>d.key)).size,list.length);
 assert(list.every(d=>d.id.startsWith('541-')));
});
