import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual} from 'node:util';
import {openHouse,row} from '../gf9/data.mjs';
import {play} from '../gf9/play.mjs';
import {catalogue,read,root,write} from './data.mjs';
import {projectFor,trial} from './groups.mjs';

export function validateList(groups,job,actions){
 const options=catalogue(job.material);
 assert.equal(actions.length,4);
 const distinct=actions.map(a=>{
  const i=options.findIndex(option=>isDeepStrictEqual(option,a));
  assert(i>=0&&!(job.locked&&a.scope===1));
  assert.equal(groups[i].alias,i);
  return groups[i].alias;
 });
 assert.equal(new Set(distinct).size,4);
}

export function evaluateOrders(doc,cases,measure,key){
 const cache=new Map();
 function probe(action){
  const k=key(action);
  if(!cache.has(k))cache.set(k,measure(action));
  return cache.get(k);
 }
 function run({job,methods}){
  return Object.fromEntries(Object.entries(methods).map(([m,list])=>{
   validateList(doc.groups,job,list);
   assert.equal(new Set(list.map(a=>key(a))).size,4);
   return [m,play(doc.base,job,list,probe)];
  }));
 }
 return {traces:cases.map(run),unique:cache.size};
}

export function complete(doc,plans,measure,key){
 const cache=new Map();
 function once(a){
  const k=key(a);
  if(!cache.has(k))cache.set(k,measure(a));
  return cache.get(k);
 }
 const experiment=evaluateOrders(doc,plans,once,key);
 assert.equal(cache.size,experiment.unique);
 const outcomes={};
 for(const m of ['plaster','brick','wood'])outcomes[m]=catalogue(m).map(once);
 return {experiment,diagnostic:{outcomes,unique:cache.size}};
}

function simulate(item,plans){
 const state=openHouse(item);
 const doc=read('test/'+item.id+'.json');
 assert.deepEqual(row(state.base),doc.base);
 assert.equal(doc.key,item.key);
 assert.equal(plans.length,10);
 const measure=a=>row(trial(state,a));
 const key=a=>JSON.stringify(projectFor(state,a).input);
 return complete(doc,plans,measure,key);
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [part='0',total='1']=process.argv.slice(2);
 const order=read('order.json');
 mkdirSync(root+'trials',{recursive:true});
 mkdirSync(root+'sweep',{recursive:true});
 for(const [i,item] of read('test.json').entries()){
  const file='trials/'+item.id+'.json';
  const sweep='sweep/'+item.id+'.json';
  if(i%+total!==+part||existsSync(root+file)&&existsSync(root+sweep))continue;
  const start=Date.now(),{experiment,diagnostic}=simulate(item,order[item.id]);
  for(const [name,data] of [[file,experiment],[sweep,diagnostic]]){
   const record={id:item.id,...data};
   if(existsSync(root+name))assert.deepEqual(read(name),record);
   else write(name,record);
  }
  console.log(item.id,Date.now()-start,experiment.unique,diagnostic.unique);
 }
}
