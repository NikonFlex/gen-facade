import assert from 'node:assert/strict';
import {existsSync,writeFileSync,mkdirSync,copyFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {sheet,elevation21} from '../fresh/synth/core.mjs';
import {inspect} from '../fresh/corpus33/candidate.mjs';
import {computeMaterialized} from '../gf8/engine.mjs';
import {findRoom} from '../gf5/geometry.mjs';
import {read,save,openHouse,row,root} from './data.mjs';
import {trial,projectFor} from './engine.mjs';

const web=root+'gallery/';
function rebuild(state,pick){
 const {ctx}=state,card=ctx.house.card;
 const project=pick.raw===null?ctx.project:projectFor(state,pick.raw);
 const {observed}=inspect(ctx.lib,project,card.style,card.id);
 assert.equal(computeMaterialized(observed).hash,pick.hash);
 return observed.geometry;
}

export function sheetFor(state,pick){
 const h=rebuild(state,pick);
 return sheet(h);
}

function walls(c){
 const living=c.fixed.map((xs,w)=>xs.filter(o=>o.kind==='window'&&
  findRoom(c.rooms,c.level,w,o).use==='living').length);
 const entry=c.fixed.findIndex(xs=>xs.some(o=>o.kind==='entry'));
 assert(entry>=0&&Math.max(...living)>0);
 return {entry,living:living.indexOf(Math.max(...living))};
}

function publish(state,pick,prefix){
 const h=rebuild(state,pick);
 const {entry,living}=walls(state.ctx.project.input);
 const drawings={sheet:sheet(h),entry:elevation21(h,h.walls[entry]),living:elevation21(h,h.walls[living])};
 const views={};
 for(const [name,svg] of Object.entries(drawings)){
  views[name]='houses/'+prefix+'-'+name+'.svg';
  writeFileSync(web+views[name],svg);
 }
 return views;
}

function checkPick(state,pick){
 const r=pick.raw===null?state.base:trial(state,pick.raw);
 assert(r.ok);
 for(const k of ['hash','a','lux','flags','windows'])assert.deepEqual(r[k],pick[k]);
 assert.equal(r.outside.length,pick.outside);
 return row(r);
}

function renderHouse(item,jobs,replay){
 const state=openHouse(item);
 const cache=new Map(),output=[];
 for(const job of jobs){
  const methods={};
  for(const [name,pick] of Object.entries(job.methods)){
   if(!cache.has(pick.hash)){
    if(replay)checkPick(state,pick);
    cache.set(pick.hash,publish(state,pick,item.id+'-'+cache.size));
   }
   const views=cache.get(pick.hash);
   methods[name]={...pick,views,svg:views.sheet};
  }
  output.push({...job,methods});
 }
 return {id:item.id,count:cache.size,replay,jobs:output};
}

export function includeFixed(jobs,fixed){
 assert.equal(Object.keys(fixed).length,jobs.length);
 return jobs.map(job=>{
  assert(Object.hasOwn(fixed,job.id));
  return {...job,methods:{...job.methods,fixed:fixed[job.id]}};
 });
}

function finish(){
 const docs=read('test.json').map(({id})=>read('panels/'+id+'.json'));
 const jobs=docs.flatMap(d=>d.jobs);
 assert.equal(new Set(jobs.map(j=>j.id)).size,1000);
 for(const j of jobs)for(const p of Object.values(j.methods)){
  for(const file of Object.values(p.views))assert(existsSync(web+file));
 }
 for(const name of ['index.html','view.js','style.css']){
  copyFileSync(new URL(name,import.meta.url),web+name);
 }
 const {summary}=read('results.json');
 summary.push(read('fixed-results.json').summary);
 writeFileSync(web+'gallery.json',JSON.stringify({summary,jobs}));
 const total=docs=>docs.reduce((s,d)=>s+d.count,0);
 console.log({houses:docs.length,jobs:jobs.length,drawn:total(docs),replayed:total(docs.filter(d=>d.replay))});
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [part='0',total='1']=process.argv.slice(2);
 if(part==='finish')finish();
 else{
  mkdirSync(web+'houses',{recursive:true});
  mkdirSync(root+'panels',{recursive:true});
  const jobs=includeFixed(read('selected.json'),read('fixed-selected.json'));
  const groups=Object.groupBy(jobs,j=>j.id.split('/')[0]);
  for(const [i,item] of read('test.json').entries()){
   const file='panels/'+item.id+'.json';
   if(i%+total!==+part||existsSync(root+file))continue;
   const d=renderHouse(item,groups[item.id],i%10===0);
   save(file,d);
   console.log(item.id,d.count,d.replay);
  }
 }
}
