import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {loadHouse} from '../gf5/measure.mjs';
import {createContext} from '../gf8/engine.mjs';
import {save} from '../gf82/run.mjs';
import {dataset,lib,read,preview,evaluate,proposals} from '../gf88/scan.mjs';

export const root='outputs/gf89/';
export function reserve(excluded=new Set(dataset(true).map(x=>x.key))){
 const seen=new Set(excluded),rows=[];
 for(let i=1;i<=30;i++){
  const name='h'+String(i).padStart(2,'0');
  const house=loadHouse({id:name,dir:'outputs/gf85/houses/'+name});
  const pts=house.plan.pts.map(pt=>pt.map(x=>+x.toFixed(6)));
  const key=JSON.stringify(pts);
  if(seen.has(key))continue;
  seen.add(key);
  const widths=pts.map(([x,y],j)=>{
   const [u,v]=pts[(j+1)%pts.length];
   return Math.hypot(u-x,v-y);
  });
  rows.push({id:'491-'+name,key,house,widths,project:house.project,split:'reserve'});
 }
 return rows;
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [part=0,total=1]=process.argv.slice(2).map(Number);
 mkdirSync(root+'holdout',{recursive:true});
 for(const [i,{id,key,house,project,widths,split}] of reserve().entries()){
  if(i%total!==part)continue;
  const path=root+'holdout/'+id+'.json';
  if(existsSync(path)){assert.equal(read(path).key,key);continue;}
  const ctx=createContext(lib,house),base=evaluate(ctx,project);
  assert.ok(base.ok && base.hash===ctx.base.hash && base.lux>0);
  const actions=Array.from(proposals(project,widths),([code,p])=>({
   code,x:preview(project,p,widths,code),result:evaluate(ctx,p)
  }));
  save(path,{id,key,split,base,actions});
  console.log(id,actions.length);
 }
}
