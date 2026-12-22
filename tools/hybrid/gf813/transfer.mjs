import {isDeepStrictEqual} from 'node:util';
import {mkdirSync,writeFileSync,renameSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {proposals} from '../gf88/scan.mjs';
import {series,draw,root} from './render.mjs';

export function changed(before,after,{w,ids}){
 return ids.some(i=>!isDeepStrictEqual(before.fixed[w][i],after.fixed[w][i]));
}

export function items(){
 return series(501).map(item=>({...item,split:'transfer',pts:JSON.parse(item.key)}));
}

export function menu({project,pts},line){
 const widths=pts.map(([x,y],j)=>{
  const [u,v]=pts[(j+1)%pts.length];
  return Math.hypot(u-x,v-y);
 });
 return [...proposals(project,widths)].flatMap(([code,{input}])=>
  changed(project.input,input,line)?[{name:'menu'+code,input}]:[]);
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [part=0,total=1]=process.argv.slice(2);
 mkdirSync(root+'transfer',{recursive:true});
 for(const [i,item] of items().entries()){
  if(i%Number(total)!==Number(part))continue;
  const file=root+'transfer/'+item.id+'.json';
  const data=draw(item,menu);
  writeFileSync(file+'.tmp',JSON.stringify(data));
  renameSync(file+'.tmp',file);
  console.log(data.id,data.samples.length);
 }
}
