import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {loadHouse} from '../gf5/measure.mjs';
import {save} from '../gf82/run.mjs';
import {dataset} from '../gf88/scan.mjs';
import {reserve} from '../gf89/scan.mjs';
import {series} from '../gf813/render.mjs';
import {items} from '../gf815/scan.mjs';
import {build,fresh} from '../gf816/scan.mjs';
import {homes} from '../gf817/control.mjs';
import {structure,dir} from '../gf817/confirm.mjs';
import {proposals} from '../gf817/scan.mjs';
import {inspectTrim} from '../gf817/trim.mjs';

export const root='outputs/gf818/';
export function sample(batch,seen){
 assert.equal(batch.length,48);
 const known=new Set(seen);
 const reserve=batch.filter((_,i)=>[1,2].includes(i%4));
 return batch.flatMap((x,i)=>{
  if([1,2].includes(i%4))return [];
  const dist=v=>Math.abs(batch.indexOf(v)-i);
  const options=reserve.filter(y=>y.floors===x.floors&&!known.has(y.key));
  const choice=known.has(x.key)?options.sort((a,b)=>dist(a)-dist(b))[0]:x;
  assert(choice,'no distinct holdout contour');
  known.add(choice.key);
  return [choice];
 });
}

function collect(prefix,folder){
 return Array.from({length:48},(_,i)=>{
  const id='h'+String(i+1).padStart(2,'0');
  const house=loadHouse({id,dir:folder+'series/source/houses/'+id});
  const pts=house.plan.pts.map(pt=>pt.map(x=>+x.toFixed(6)));
  const widths=pts.map(([x,y],j)=>{
   const [u,v]=pts[(j+1)%pts.length];
   return Math.hypot(u-x,v-y);
  });
  return {id:prefix+'-'+id,split:'test',house,project:house.project,
   key:JSON.stringify(pts),widths,floors:house.plan.floors.length};
 });
}

export function holdout(){
 const prior=[dataset(true),reserve(),series(501),series(511),collect(521,'outputs/gf814/'),
  items('test'),fresh(),homes('test'),collect(561,dir)].flat();
 return sample(collect(571,root),new Set(prior.map(x=>x.key))).sort((a,b)=>a.id.localeCompare(b.id));
}

function measure(item){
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
 mkdirSync(root+'rows',{recursive:true});
 for(const [i,item] of holdout().entries()){
  if(i%+total!==+part)continue;
  save(root+'rows/'+item.id+'.json',measure(item));
  console.log(item.id);
 }
}
