import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {peakOf} from '../fresh/synth/pediment.mjs';
import {findRoom} from '../gf5/geometry.mjs';
import {loadHouse} from '../gf5/measure.mjs';
import {save} from '../gf82/run.mjs';
import {dataset} from '../gf88/scan.mjs';
import {reserve} from '../gf89/scan.mjs';
import {series} from '../gf813/render.mjs';
import {items,topology,selectFresh} from '../gf815/scan.mjs';
import {build,fresh} from '../gf816/scan.mjs';
import {homes,root} from './control.mjs';
import {proposals} from './scan.mjs';
import {inspectTrim} from './trim.mjs';

export const dir=root+'confirm/';
export function sample(batch,seen){
 assert.equal(batch.length,48);
 const chosen=batch.filter((_,i)=>i===42||i!==40&&[0,3].includes(i%4));
 assert.equal(selectFresh(chosen,new Set(seen)).length,24);
 return chosen;
}

function readBatch(prefix,folder){
 return Array.from({length:48},(_,i)=>{
  const id='h'+String(i+1).padStart(2,'0');
  const house=loadHouse({id,dir:folder+'series/source/houses/'+id});
  const pts=house.plan.pts.map(pt=>pt.map(x=>+x.toFixed(6)));
  const widths=pts.map(([x,y],j)=>{
   const [u,v]=pts[(j+1)%pts.length];
   return Math.hypot(u-x,v-y);
  });
  return {id:prefix+'-'+id,split:'test',house,project:house.project,key:JSON.stringify(pts),widths};
 });
}

export function confirmHomes(){
 const seen=new Set([dataset(true),reserve(),series(501),series(511),readBatch(521,'outputs/gf814/'),
  items('test'),fresh(),homes('test')].flat().map(x=>x.key));
 return sample(readBatch(561,dir),seen);
}

export function structure(project,h){
 const {level,rooms,roles}=project.input,nodes=[];
 for(const w of h.walls)for(const [index,o] of w.openings.entries()){
  if(o.kind!=='window')continue;
  const wall=w.index,r=findRoom(rooms,level,wall,o);
  const axes=[w.length/2,w.openings.find(p=>p.kind==='entry')?.u,peakOf(w)].filter(Number.isFinite);
  nodes.push({...o,index,wall,axes,length:w.length,role:roles[wall],floor:r.floor,
   height:o.t-o.b,room:r.id,use:r.use,from:r.from,to:r.to,area:r.floorArea});
 }
 return {nodes,edges:topology(nodes,h.r.axisTolerance)};
}

function run(item){
 const {before,options,base,check}=build(item);
 const extra=proposals(item,before,options);
 const reasons={};
 const actions=options.concat(extra.options).map(({project,...action})=>{
  const reason=inspectTrim(before,project);
  if(reason)reasons[action.code]=reason;
  const result=reason?{ok:false,reason}:check({project});
  return {...action,result};
 });
 assert(!reasons[5]);
 return {id:item.id,key:item.key,base,...structure(item.project,before),priorCount:options.length,
  actions,reasons,blocks:extra.blocked};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [part=0,total=1]=process.argv.slice(2);
 mkdirSync(dir+'rows',{recursive:true});
 for(const [i,item] of confirmHomes().entries()){
  if(i%+total!==+part)continue;
  save(dir+'rows/'+item.id+'.json',run(item));
  console.log(item.id);
 }
}
