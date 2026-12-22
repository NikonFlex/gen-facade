import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {peakOf} from '../fresh/synth/pediment.mjs';
import {loadHouse} from '../gf5/measure.mjs';
import {findRoom} from '../gf5/geometry.mjs';
import {save} from '../gf82/run.mjs';
import {read,dataset} from '../gf88/scan.mjs';
import {reserve} from '../gf89/scan.mjs';
import {series} from '../gf813/render.mjs';
import {items,selectFresh,prepare,topology} from '../gf815/scan.mjs';
import {expand,envelopes,hints} from './menu.mjs';

export const root='outputs/gf816/';
function sample(prefix,dir){
 return Array.from({length:48},(_,i)=>{
  const id='h'+String(i+1).padStart(2,'0');
  const house=loadHouse({id,dir:dir+'series/source/houses/'+id});
  const pts=house.plan.pts.map(pair=>pair.map(v=>+v.toFixed(6)));
  const widths=pts.map(([x,y],j)=>{
   const [u,v]=pts[(j+1)%pts.length];
   return Math.hypot(u-x,v-y);
  });
  return {id:prefix+'-'+id,split:'test',key:JSON.stringify(pts),widths,house,project:house.project};
 });
}
export function fresh(){
 const seen=new Set([dataset(true),reserve(),series(501),series(511),sample(521,'outputs/gf814/'),
  sample(531,'outputs/gf815/')].flat().map(x=>x.key));
 return selectFresh(sample(541,root),seen);
}

function graphOf(item,h){
 const {level,rooms,roles}=item.project.input;
 const nodes=[];
 for(const w of h.walls)for(const [index,o] of w.openings.entries()){
  if(o.kind!=='window')continue;
  const wall=w.index,r=findRoom(rooms,level,wall,o);
  const axes=[w.length/2,w.openings.find(p=>p.kind==='entry')?.u,peakOf(w)].filter(Number.isFinite);
  nodes.push({...o,index,wall,axes,length:w.length,role:roles[wall],floor:r.floor,
   height:o.t-o.b,room:r.id,use:r.use,from:r.from,to:r.to,area:r.floorArea});
 }
 return {nodes,edges:topology(nodes,h.r.axisTolerance)};
}

export function build(item){
 const kit=prepare(item);
 const old=new Set(kit.actions.map(a=>JSON.stringify(a.project.input.fixed)));
 const extra=expand(item,kit.before,old);
 const env=envelopes(kit.before);
 const options=kit.actions.map(a=>({...a,hint:hints(kit.before,env,a.project)})).concat(extra.options);
 assert.equal(options.length,new Set(options.map(a=>a.code)).size);
 return {...kit,options,extra};
}

export function scan(item){
 const {id,key,split}=item;
 const {actions:old,base,options,extra,before,check,rejected}=build(item);
 const graph=graphOf(item,before);
 let prior;
 if(split!=='test'){
  const source=split==='diagnosis'?'test':split;
  prior=read('outputs/gf815/'+source+'/'+id+'.json');
  for(const [k,v] of Object.entries({id,key,base,...graph}))assert.deepEqual(v,prior[k],id+' '+k);
  assert.equal(prior.actions.length,old.length);
 }
 const actions=options.map((opt,i)=>{
  const {project,hint,...preview}=opt;
  let result;
  if(prior&&i<old.length){
   const {result:cached,...previous}=prior.actions[i];
   assert.deepEqual(previous,preview);
   result=cached;
  }else result=check(opt);
  return {...preview,hint,result};
 });
 return {id,key,split,base,...graph,rejected,oldCount:old.length,
  blocked:extra.rejected,remaining:extra.remaining,actions};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [mode,part='0',total='1',limit='999']=process.argv.slice(2);
 assert(['test','learn','diagnosis'].includes(mode));
 const batch=mode==='test'?fresh():mode==='learn'?items(mode):items('test').map(o=>({...o,split:'diagnosis'}));
 assert.equal(batch.length,mode==='learn'?120:48);
 for(const [i,item] of batch.slice(0,+limit).entries()){
  if(i%+total!==+part)continue;
  const folder=root+item.split,file=folder+'/'+item.id+'.json';
  mkdirSync(folder,{recursive:true});
  if(existsSync(file)){assert.equal(read(file).key,item.key);continue}
  const doc=scan(item);
  save(file,doc);
  console.log(item.id,doc.oldCount,doc.actions.length-doc.oldCount,doc.actions.slice(doc.oldCount).filter(a=>a.result.ok).length);
 }
}
