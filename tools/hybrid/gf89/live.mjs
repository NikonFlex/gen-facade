import {createInterface} from 'node:readline';
import {createContext} from '../gf8/engine.mjs';
import {dataset,lib,evaluate,preview,proposals} from '../gf88/scan.mjs';
import {serve} from '../gf88/live.mjs';
import {coordinates,reporter} from './detail.mjs';
import {reserve} from './scan.mjs';

const houses=new Map([...dataset(true),...reserve()].map(item=>[item.id,item]));
let active,start,execute,menu,check;
for await(const line of createInterface({input:process.stdin})){
 const cmd=JSON.parse(line);
 if(!cmd.house){
  console.log(JSON.stringify(execute(cmd.code)));
  continue;
 }
 if(active!==cmd.house){
  active=cmd.house;
  const {house,project,widths}=houses.get(active);
  const ctx=createContext(lib,house), describe=reporter(project),cache=new Map();
  menu=proposals(project,widths);
  const features=Array.from(menu,([k,p])=>[k,{...preview(project,p,widths,k),coords:coordinates(p)}]);
  start={base:evaluate(ctx,project),features};
  check=p=>{
   if(!cache.has(p))cache.set(p,describe(p,evaluate(ctx,p)));
   return cache.get(p);
  };
 }
 execute=serve(menu,check);
 console.log(JSON.stringify(start));
}
