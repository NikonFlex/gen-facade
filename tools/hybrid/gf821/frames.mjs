import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {generate} from '../fresh/synth/core.mjs';
import {save} from '../gf82/run.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {raster} from '../gf815/eyes.mjs';
import {attach,batch,root as previous} from '../gf820/scan.mjs';

export const root='outputs/gf821/';
export const codes={flowers:[54],shutters:[45,47],caps:[39,40]};
const matches=(p,w,i,job)=>p.wall===w&&p.opening===i&&codes[job].includes(p.id);
export const mark=(h,w,i,job)=>h.decor.parts.some(p=>matches(p,w,i,job));
export function hide(h,w,i,job){
 const parts=h.decor.parts.filter(p=>!matches(p,w,i,job));
 return {...h,decor:{...h.decor,parts}};
}
export function choose(task){
 let best=-1,s=task.base.s;
 for(const [i,{result:r,scale}] of task.actions.entries()){
  if(!r.ok||r.s<s||r.s===s&&(best<0||scale<=task.actions[best].scale))continue;
  best=i;
  s=r.s;
 }
 return best;
}
export function frame(item){
 return {id:item.id,key:item.key,images:{},samples:[]};
}
export function capture(data,h,wall,stage){
 const {kind,job}=stage,w=h.walls[wall];
 const id=data.id+'-'+wall+'-'+kind+(kind==='base'?'':'-'+job);
 const box=[40+Math.ceil(w.length*40),
  40+Math.ceil(40*Math.max(...w.top.map(t=>t[1]),h.c.level*h.c.floors+h.c.rise))];
 data.images[id]??=raster(h,wall,box);
 const indices=[];
 for(const [opening,o] of w.openings.entries()){
  if(o.kind!=='window')continue;
  const {u,b,t,width}=o,yes=mark(h,wall,opening,job);
  const pair=yes&&kind!=='base'?id+'-'+opening:'';
  const sample={image:id,job,opening,u,b,t,width,yes,kind,pair};
  indices.push(data.samples.length);
  data.samples.push(sample);
  if(!yes||(!pair&&!stage.audit))continue;
  const removed=id+'-'+job+'-without-'+opening;
  data.images[removed]=raster(hide(h,wall,opening,job),wall,box);
  sample.removed=removed;
  if(pair)data.samples.push({...sample,kind:'negative',image:removed,removed:null,yes:false});
 }
 return {image:id,indices};
}
function build(item,split){
 const dir=split==='train'?'train':'test';
 const old=read(previous+dir+'/'+item.id+'.json');
 assert.equal(old.id,item.id);
 assert.equal(old.key,item.key);
 const data=frame(item),before=generate(lib,structuredClone(item.project.input));
 for(const w of before.walls){
  if(split!=='train'&&w.index!==old.wall)continue;
  if(!w.openings.some(o=>o.kind==='window'))continue;
  for(const job of Object.keys(codes))capture(data,before,w.index,{job,kind:'base'});
 }
 for(const task of old.jobs){
  const a=task.actions[choose(task)];
  if(!a)continue;
  const p=attach(item.project,a,old.wall),h=generate(lib,p.input);
  const stage=capture(data,h,old.wall,{job:task.job,kind:'standard'});
  assert.equal(stage.indices.filter(i=>data.samples[i].yes).length,a.result.covered);
 }
 return data;
}
export function persist(split,data){
 const dir=root+split+'/';
 mkdirSync(dir,{recursive:true});
 const path=dir+data.id+'.json';
 assert(!existsSync(path),'Существующие измерения защищены '+path);
 save(path,data);
 console.log(data.id,data.samples.length);
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [split,part='0',total='1']=process.argv.slice(2);
 assert(['train','dev'].includes(split));
 for(const [i,item] of batch(split==='dev'?'test':split).entries())
  if(i%+total===+part)persist(split,build(item,split));
}
