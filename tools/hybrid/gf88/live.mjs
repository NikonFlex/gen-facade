import {createInterface} from 'node:readline';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
import {createContext} from '../gf8/engine.mjs';
import {dataset,lib,evaluate,preview,proposals} from './scan.mjs';

export function serve(menu,check){
 const pending=new Map(menu);
 return code=>{
  assert.ok(pending.has(code),'Repeated or unavailable action');
  const p=pending.get(code);
  pending.delete(code);
  return check(p);
 };
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const houses=new Map(dataset(true).map(item=>[item.id,item]));
 const lines=createInterface({input:process.stdin});
 let active,menu,ctx,execute,cache;
 for await(const line of lines){
  const cmd=JSON.parse(line);
  if(cmd.house){
   if(active!==cmd.house){
    active=cmd.house;
    const {house,project,widths}=houses.get(active);
    ctx=createContext(lib,house);
    menu=proposals(project,widths);
    const base=evaluate(ctx,project);
    const features=Array.from(menu,([k,p])=>[k,preview(project,p,widths,k)]);
    cache={answers:new Map(),start:{base,features}};
   }
   execute=serve(menu,p=>{
    if(!cache.answers.has(p))cache.answers.set(p,evaluate(ctx,p));
    return cache.answers.get(p);
   });
   console.log(JSON.stringify(cache.start));
  }else{
   console.log(JSON.stringify(execute(cmd.code)));
  }
 }
}
