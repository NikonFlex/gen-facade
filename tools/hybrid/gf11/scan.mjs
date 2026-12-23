import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {lib,read} from '../gf88/scan.mjs';
import {blank} from '../gf10/layout.mjs';
import {save} from '../gf10/scan.mjs';
import {menus,panels,sceneFor} from './menu.mjs';
import {measure} from './measure.mjs';

export const root='outputs/gf11/';
export function book({control,design},fixed){
 const options=[],indices=new Map();
 function index(candidate){
  const key=JSON.stringify(candidate.fixed);
  if(!indices.has(key)){
   indices.set(key,options.length);
   options.push(candidate);
  }
  return indices.get(key);
 }
 const primary=design.map(index);
 const groups={control:control.map(index),design:primary,base:[index({tag:'base',fixed})]};
 for(const list of Object.values(groups))assert.equal(list.length,new Set(list).size);
 return {groups,options};
}

export function inspect(item){
 const {input}=read(item.dir+'/project.json');
 const plan=read(item.dir+'/plan.json');
 const proposed=menus(lib,blank(input));
 const scene=sceneFor(input,plan);
 const {groups,options}=book(proposed,input.fixed);
 for(const o of options)o.result=measure(lib,scene,o.fixed);
 return {...item,scene,groups,options};
}

export function verify(items){
 for(const prop of ['id','key','hash']){
  assert.ok(items.every(i=>i[prop]));
  assert.equal(new Set(items.map(i=>i[prop])).size,items.length);
 }
}

function select(){
 const groups=panels();
 const data=[];
 for(const [split,dir] of Object.entries({train:'outputs/gf91/',main:'outputs/gf91/',
  repeat:'outputs/gf91/confirm/outputs/gf91/'})){
  const section=split==='train'?'train':'test';
  const all=read(dir+section+'.json');
  for(const item of all){
   const doc=read(dir+section+'/'+item.id+'.json');
   assert.equal(doc.key,item.key);
   data.push({...item,hash:doc.base.hash});
  }
 }
 verify(data);
 save(root+'panel.json',groups);
 console.log('verified',data.length,'selected',Object.values(groups).flat().length);
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [split,part='0',total='1']=process.argv.slice(2);
 if(split==='select')select();
 else{
  const items=read(root+'panel.json')[split];
  mkdirSync(root+split,{recursive:true});
  for(const [i,item] of items.entries()){
   const file=root+split+'/'+item.id+'.json';
   if(i%+total!==+part||existsSync(file))continue;
   const start=Date.now(),doc=inspect(item);
   save(file,doc);
   console.log(item.id,Date.now()-start,doc.options.length,doc.options.filter(o=>o.result.ok).length);
  }
 }
}
