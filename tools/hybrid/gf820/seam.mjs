// Diagnostic for the right-edge joints in trim21.boarded. Original rows are immutable.
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {generate} from '../fresh/synth/core.mjs';
import {check31} from '../fresh/synth/check31.mjs';
import {evaluate} from '../gf8/engine.mjs';
import {save} from '../gf82/run.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {roomLight} from './light.mjs';
import {root,batch,attach,setup,composition,lossOf,projection} from './scan.mjs';
const near=(x,y)=>Math.abs(x-y)<=1e-6;

export function fitBoards(o,parts,scale){
 const seam=.004*scale,width=o.width/2;
 const xs=parts.map(p=>p.points.map(([x])=>x))
  .map(us=>[Math.min(...us),Math.max(...us)]).sort((a,b)=>a[0]-b[0]);
 const n=xs.length/2;
 if(!Number.isInteger(n)||n<3)return false;
 const pitch=width/n;
 for(const start of [0,n]){
  const edge=xs[start][0];
  for(let i=0;i<n;i++){
   const [l,r]=xs[start+i];
   if(!near(l,edge+i*pitch)||!near(r+seam,edge+(i+1)*pitch))return false;
  }
 }
 return near((xs[0][0]+xs.at(-1)[1]+seam)/2,o.u)&&xs[n][0]>=o.u+width-1e-6;
}

function diagnose(state,action){
 const {ctx,wall,before,nodes}=state;
 const p=attach(ctx.project,action,wall);
 const h=generate(lib,structuredClone(p.input));
 const parts=h.decor.parts.filter(t=>t.id===47);
 assert(parts.length&&parts.every(t=>t.wall===wall));
 assert.deepEqual(h.decor.parts.filter(t=>t.id!==47),before.decor.parts);
 assert.deepEqual(h.walls,before.walls);
 assert.deepEqual(h.planes,before.planes);
 assert.deepEqual(h.metrics.finishes,before.metrics.finishes);
 assert.deepEqual(h.decor.rooftop,before.decor.rooftop);
 const selected=[...new Set(parts.map(p=>p.opening))];
 for(const index of selected){
  const node=nodes.find(o=>o.index===index);
  assert(node&&fitBoards(node,parts.filter(p=>p.opening===index),action.scale));
 }
 const reason=composition(state,selected);
 if(reason)return {reason};
 if(projection(parts)/state.base.f.area>.250001)return {reason:'Площадь'};
 const {loss}=lossOf(state.light,roomLight(h,ctx.house.plan));
 if(loss>5.000001)return {reason:'Свет'};
 check31(h,before);
 const ev=evaluate(ctx,p,['decor']);
 if(!ev.ok)return {reason:ev.reason};
 assert(ev.changed&&ev.signals.svgHash!==ctx.base.signals.svgHash);
 for(const k of ['checks','living','privateRays','outlets','gardenHash'])assert.deepEqual(ev.signals[k],ctx.base.signals[k]);
 return {reason:'',covered:selected.length,total:nodes.length,loss};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const rows=[];
 for(const item of batch('test')){
  const task=read(root+'test/'+item.id+'.json').jobs.find(t=>t.job==='shutters');
  const hits=task.actions.filter(a=>a.code===47&&a.result.reason==='Смещение детали с оси окна');
  if(!hits.length)continue;
  const state=setup(item);
  const already=task.actions.some(a=>a.result.ok&&a.result.s===100);
  for(const a of hits)rows.push({id:item.id,scale:a.scale,already,...diagnose(state,a)});
 }
 save(root+'seam.json',rows);
 console.log(rows);
}
