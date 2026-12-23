import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {lib,read} from '../gf88/scan.mjs';
import {blank,draw} from '../gf10/layout.mjs';
import {save} from '../gf10/scan.mjs';
import {levelled} from './level.mjs';
import {measure} from './measure.mjs';
import {sceneFor} from './menu.mjs';
import {root} from './scan.mjs';

export function matched(doc,proposals,run){
 const prior=new Map(doc.options.map(o=>[JSON.stringify(o.fixed),o.result]));
 const options=[],indices=new Map();
 let reused=0;
 function add({fixed:raw}){
  const fixed=levelled(raw,doc.scene.input.level);
  const key=JSON.stringify(fixed);
  if(!indices.has(key)){
   indices.set(key,options.length);
   if(prior.has(key))reused++;
   const result=prior.get(key)??run(fixed);
   options.push({fixed,tag:'size',result});
  }
  return indices.get(key);
 }
 const control=[...new Set(proposals.map(add))];
 const base=[add(doc.options[doc.groups.base[0]])];
 return {id:doc.id,groups:{control,base},options,reused,offered:proposals.length};
}

function runCase(item,split){
 const {input}=read(item.dir+'/project.json');
 const suggestions=draw(lib,blank(input));
 const doc=read(root+split+'/'+item.id+'.json');
 assert.deepEqual(doc.scene,sceneFor(input,read(item.dir+'/plan.json')));
 return matched(doc,suggestions,fixed=>measure(lib,doc.scene,fixed));
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [,part='0',total='1']=process.argv.slice(2);
 const items=Object.entries(read(root+'reserve.json')).flatMap(([split,rows])=>
  rows.map(item=>({split,item})));
 mkdirSync(root+'control',{recursive:true});
 for(const [i,{split,item}] of items.entries()){
  const file=root+'control/'+item.id+'.json';
  if(i%+total!==+part||existsSync(file))continue;
  const start=Date.now(),doc=runCase(item,split);
  save(file,doc);
  console.log(item.id,Date.now()-start,doc.options.length,doc.reused);
 }
}
