import assert from 'node:assert/strict';
import {createInterface} from 'node:readline';
import {pathToFileURL} from 'node:url';
import {loadHouse} from '../gf5/measure.mjs';
import {createContext} from '../gf8/engine.mjs';
import {dataset,lib,read,evaluate} from '../gf88/scan.mjs';
import {reporter} from '../gf89/detail.mjs';
import {reserve} from '../gf89/scan.mjs';
import {sample} from '../gf810/run.mjs';
import {menu} from './menu.mjs';

export const root='outputs/gf811/';
export function fresh(){
 const seen=new Set([...dataset(true),...reserve()].map(x=>x.key));
 assert.equal(seen.size,269);
 const out=[];
 for(let i=1;i<=24;i++){
  const name='h'+String(i).padStart(2,'0');
  const house=loadHouse({id:name,dir:root+'series/source/houses/'+name});
  const pts=house.plan.pts.map(pt=>pt.map(x=>+x.toFixed(6)));
  const key=JSON.stringify(pts);
  if(seen.has(key))continue;
  seen.add(key);
  const widths=pts.map(([x,y],j)=>{
   const [u,v]=pts[(j+1)%pts.length];
   return Math.hypot(u-x,v-y);
  });
  out.push({house,project:house.project,id:'501-'+name,key,widths});
 }
 return out;
}

function start(item){
 const {id,house,project}=item;
 const saved=id.startsWith('501-')?null:read('outputs/gf89/rows/'+id+'.json');
 if(saved)assert.equal(saved.key,item.key);
 const {options,rejected}=menu(item);
 let ctx,notes;
 const context=()=>ctx??=createContext(lib,house);
 const base=saved?.base??evaluate(context(),project);
 assert.ok(base.ok&&base.lux>0);
 const cache=new Map();
 function answer(code){
  const opt=options.get(code);
  assert.ok(opt);
  if(!cache.has(code)){
   const old=saved?.actions.find(a=>a.code===code);
   if(old){
    assert.deepEqual(old.x.coords,opt.x.coords);
    cache.set(code,old.result);
   }else{
    assert.equal(context().base.hash,base.hash);
    const raw=evaluate(ctx,opt.project);
    notes??=reporter(project);
    cache.set(code,notes(opt.project,raw));
   }
  }
  return cache.get(code);
 }
 const actions=Array.from(options.values(),({project,...rest})=>rest);
 return {start:{id,base,actions,rejected},answer};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const all=[...fresh(),...sample()];
 console.log(JSON.stringify(all.map(x=>x.id)));
 let current;
 for await(const line of createInterface({input:process.stdin})){
  const request=JSON.parse(line);
  if(request.id){
   current=start(all.find(x=>x.id===request.id));
   console.log(JSON.stringify(current.start));
  }else console.log(JSON.stringify(current.answer(request.code)));
 }
}
