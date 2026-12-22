import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {generate} from '../fresh/synth/core.mjs';
import {save} from '../gf82/run.mjs';
import {read,lib} from '../gf88/scan.mjs';
import {screen} from '../gf810/menu.mjs';
import {verifyChoice} from '../gf815/audit.mjs';
import {raster} from '../gf815/eyes.mjs';
import {prepare} from '../gf815/scan.mjs';
import {changed,reconstruct} from '../gf816/frames.mjs';
import {detail,optimum} from '../gf816/limits.mjs';
import {homes,root} from './control.mjs';

export function verifyRun(doc,target,method,run){
 const control=['old','old_retry','exhaustive'].includes(method);
 const n=control?doc.priorCount:doc.actions.length;
 if(['exhaustive','ceiling'].includes(method)){
  const best=optimum(doc,target,n);
  for(const key of ['pick','s','a'])assert.equal(run[key],best[key]);
 }else verifyChoice({...doc,actions:doc.actions.slice(0,n)},target,run);
}

// A part can be drawn with several polygons. Compare groups by the existing
// opening attachment, not the order of geometric primitives in the renderer.
export function traceParts(before,after){
 const groups=h=>Map.groupBy(h.decor.parts.filter(d=>d.opening!=null),
  d=>JSON.stringify([d.wall,d.opening,d.id]));
 const a=groups(before),b=groups(after);
 assert.deepEqual(new Set(a.keys()),new Set(b.keys()),'attachment lost or added');
 const shape=parts=>parts.map(p=>JSON.stringify(p.points)).sort().join('/');
 return [...a.keys()].filter(k=>shape(a.get(k))!==shape(b.get(k))).map(k=>JSON.parse(k));
}

export function gallery(item,doc,codes){
 const {before,base,check}=prepare(item);
 assert.deepEqual(base,doc.base);
 const walls={},shots={},parts={};
 function original(i){
  if(!walls[i]){
   const box=[40+Math.ceil(before.walls[i].length*40),40+Math.ceil(before.c.level*before.c.floors*40)];
   walls[i]={box,left:raster(before,i,box)};
  }
  return walls[i];
 }
 for(const code of codes){
  const a=doc.actions.find(a=>a.code===code);
  assert(a.result.ok);
  const project=reconstruct(item.project,a);
  assert.deepEqual(screen(before,project),[]);
  assert.deepEqual(check({project}),a.result);
  const next=generate(lib,structuredClone(project.input));
  parts[code]=traceParts(before,next);
  shots[code]={};
  for(const i of changed(doc.nodes,a)){
   const src=original(i);
   shots[code][i]=raster(next,i,src.box);
   assert.notEqual(src.left,shots[code][i]);
  }
 }
 original(doc.nodes.find(o=>o.use==='living').wall);
 return {walls,shots,parts};
}

export function limits(doc){
 const fixedAxes=doc.actions.filter((a,i)=>i<doc.priorCount||a.x.shift<1e-7);
 return [5,10,15].map(target=>{
  const old=optimum(doc,target,doc.priorCount);
  const best=optimum(doc,target,doc.actions.length);
  const fixed=optimum({...doc,actions:fixedAxes},target,fixedAxes.length);
  assert(old.s<=fixed.s&&fixed.s<=best.s);
  const deficit=Math.max(0,doc.base.lux*(1+target/100)-best.lux);
  return {id:doc.id,target,old,best,fixed,deficit};
 });
}

function audit(mode,item,jobs){
 const doc=read(root+mode+'/'+item.id+'.json');
 assert.equal(doc.id,item.id);
 assert.equal(doc.key,item.key);
 const rows=limits(doc),codes=new Set();
 if(mode==='test'){
  assert.deepEqual(jobs.map(x=>x.target),[5,10,15]);
  for(const j of jobs){
   assert.equal(Object.keys(j.methods).length,9);
   for(const [method,r] of Object.entries(j.methods)){
    verifyRun(doc,j.target,method,r);
    if(r.pick)codes.add(r.pick);
   }
  }
 }else{
  const prior=read('outputs/gf816/test/'+item.id+'.json');
  assert.deepEqual(prior.actions,doc.actions.slice(0,doc.priorCount));
  for(const row of rows)if(row.best.pick>=2000)codes.add(row.best.pick);
 }
 const trials=doc.actions.map(a=>({code:a.code,reason:detail(a.result),lux:a.result.lux}));
 const frames=mode==='test'||codes.size?gallery(item,doc,codes):null;
 if(frames)save(root+'images/'+item.id+'.json',frames);
 return {id:item.id,codes:[...codes],rows,trials,blocks:doc.rowBlocks,remaining:doc.unselected};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [mode,part=0,total=1]=process.argv.slice(2);
 const jobs=mode==='test'?read(root+'jobs.json'):[];
 mkdirSync(root+'images',{recursive:true});
 mkdirSync(root+'audit',{recursive:true});
 for(const [i,item] of homes(mode).entries()){
  if(i%+total!==+part)continue;
  const data=audit(mode,item,jobs.filter(j=>j.id===item.id));
  save(root+'audit/'+item.id+'.json',data);
  console.log(item.id,data.codes.length);
 }
}
