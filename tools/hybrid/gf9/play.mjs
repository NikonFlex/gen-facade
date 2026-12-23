import assert from 'node:assert/strict';
import {mkdirSync,existsSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {openHouse,read,root,row,save} from './data.mjs';
import {trial,projectFor} from './engine.mjs';

export function play(base,job,order,run){
 assert(order.length<=4);
 const trace=[];
 for(const a of order){
  const result=run(a);
  trace.push(result);
  if(!result.ok){
   assert(result.reason);
   continue;
  }
  assert(!job.locked||!result.outside.length);
  const gain=1e4*(result.lux-base.lux)/(base.lux*job.goal);
  if(gain>=100-1e-9&&result.finish[job.material]===100)break;
 }
 return trace;
}

export function simulate(item,plans,split='test'){
 const state=openHouse(item);
 const doc=read(split+'/'+item.id+'.json');
 assert.deepEqual(row(state.base),doc.base);
 const cache=new Map();
 function measure(action){
  const input=projectFor(state,action).input;
  const key=JSON.stringify(input);
  if(!cache.has(key))cache.set(key,row(trial(state,action)));
  return cache.get(key);
 }
 const traces=plans.map(({job,methods})=>Object.fromEntries(
  Object.entries(methods).map(([m,order])=>[m,play(doc.base,job,order,measure)])));
 return {id:item.id,traces,unique:cache.size};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [part='0',total='1',split='test']=process.argv.slice(2);
 assert(['test','reserve'].includes(split));
 const dir=split==='test'?'trials':'reserve-trials';
 const order=read(split==='test'?'order.json':'reserve-order.json');
 mkdirSync(root+dir,{recursive:true});
 for(const [i,item] of read(split+'.json').entries()){
  const file=dir+'/'+item.id+'.json';
  if(i%+total!==+part||existsSync(root+file))continue;
  const start=Date.now(),data=simulate(item,order[item.id],split);
  save(file,data);
  console.log(item.id,Date.now()-start,data.unique);
 }
}
