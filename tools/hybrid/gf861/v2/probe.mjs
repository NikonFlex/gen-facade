import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {lib} from '../../gf88/scan.mjs';
import {budget} from '../search.mjs';
import {compile} from '../engine/index.mjs';
import {describe,expand} from './dsl.mjs';

export function probePrompt(house,g,brief){
 return [
  'Design 3 different facades. No tools. Output only {"programs":[...]} with THREE complete JSON objects. No explanation.',
  brief.text,describe(house),
  'Plan: '+JSON.stringify(g),
  'Window ordinals start at 0. Arrays may be empty. Living >=150 lux, kitchen and bedroom >=100, bedroom <=47/201. Tops auto-levelled. Vary window strategy as well as architecture. Return compact JSON.',
 ].join('\n');
}
export function scoreProbe(house,brief,text){
 let list;
 try{list=JSON.parse(text).programs}catch{list=null}
 const bank=budget(house,brief.id);
 for(let i=0;i<3;i++){
  const p=Array.isArray(list)&&list.length===3?list[i]:null;
  let program;
  try{program=expand(house,p)}
  catch(e){
   bank.attempt(null,()=>({ok:false,reason:e.message,calls:0}));
   continue;
  }
  bank.attempt(program,()=>compile(lib,house,program));
 }
 return bank.finish('probe');
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const root='outputs/gf861-v2/',dir=root+'probe/';
 const read=f=>JSON.parse(readFileSync(root+f+'.json'));
 const {houses:[h],briefs}=read('panel'),g=read('graphs')[h.id];
 mkdirSync(dir,{recursive:true});
 for(const b of briefs.slice(0,2)){
  const prompt=probePrompt(h,g,b);
  if(process.argv[2]==='prepare')writeFileSync(dir+b.id+'.txt',prompt);
  else for(const method of ['local','teacher']){
   const name=method+'-'+b.id,answer=read('probe/'+name);
   const task=scoreProbe(h,b,answer.text);
   writeFileSync(dir+name+'-result.json',JSON.stringify({prompt,answer,task}));
   console.log(name,task.trials.map(t=>[Boolean(t.program),t.result.ok,t.eligible,t.full]),task.portfolio);
  }
 }
}
