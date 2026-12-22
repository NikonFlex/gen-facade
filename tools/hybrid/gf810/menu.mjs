import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {generate} from '../fresh/synth/core.mjs';
import {checkGrid} from '../fresh/arch37/catalogue.mjs';
import {save} from '../gf82/run.mjs';
import {lib,preview,proposals,read} from '../gf88/scan.mjs';
import {coordinates,reporter} from '../gf89/detail.mjs';
import {compareHouse} from './composition.mjs';
import {candidates} from './search.mjs';
import {sample,root} from './run.mjs';

export function screen(h,p){
 const issues=compareHouse(h,p.input.fixed);
 try{checkGrid(p.input.fixed);}
 catch(err){
  if(err.constructor!==Error)throw err;
  issues.push({rule:err.message});
 }
 return issues;
}

export function extended(item,doc){
 const list=doc.more.length?candidates(item.project,lib.rules.axisTolerance):[];
 assert.equal(list.length,doc.more.length);
 const menu=proposals(item.project,item.widths);
 const seen=new Set([...menu.values()].map(p=>JSON.stringify(p.input.fixed)));
 for(const [i,opt] of list.entries()){
  const {project,...meta}=opt;
  const {kind,dw,up,indices}=doc.more[i];
  assert.deepEqual(meta,{kind,dw,up,indices});
  const key=JSON.stringify(project.input.fixed);
  if(!seen.has(key))menu.set(i+100,project);
 }
 return menu;
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 mkdirSync(root+'menu',{recursive:true});
 for(const item of sample()){
  const {id,project,widths}=item;
  const doc=read(root+'rows/'+id+'.json'),row=read('outputs/gf89/rows/'+id+'.json');
  const h=generate(lib,structuredClone(project.input));
  const actions=[];
  const describe=doc.more.length?reporter(project):null;
  for(const [code,p] of extended(item,doc)){
   const issues=screen(h,p);
   if(code<100){
    const a=row.actions.find(v=>v.code===code);
    assert.deepEqual(a.x.coords,coordinates(p));
    actions.push({...a,issues});
   }else{
    const opt=doc.more[code-100];
    const x={...preview(project,p,widths,code),dw:100*opt.dw,up:100*opt.up,coords:coordinates(p)};
    actions.push({code,x,issues,result:issues.length?null:describe(p,opt.result)});
   }
  }
  assert.ok(actions.some(a=>a.code===5&&!a.issues.length));
  save(root+'menu/'+id+'.json',{id,base:row.base,actions,hard:doc.more.length>0});
 }
}
