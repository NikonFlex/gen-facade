import {localConfig} from './local.mjs';
import assert from 'node:assert/strict';
import {existsSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

const {menu,enrich,measure,prior,panel,each,read,save,root,projectFor}=await import('./base.mjs');
const {propose}=await import('../gf831/search.mjs');
const {risks}=await import('../gf831/risks.mjs');
const {category}=await import('../gf831/base.mjs');
const {collectDetails}=await import('../gf827/details.mjs');
const {generate}=await import('../fresh/synth/core.mjs');
const {lib}=await import('../gf88/scan.mjs');
export {menu,enrich,measure,prior,panel,read,root,projectFor};

function conflicts(detail){
 return ['lost','added'].flatMap(kind=>(detail[kind]??[]).map(p=>({
  id:p.code,wall:p.wall-1,opening:p.opening===null?null:p.opening-1,added:kind==='added'
 })));
}

export function propose32(item,old){
 const doc=propose(item,old);
 const baseline=doc.rows.length;
 const clean=enrich(item,menu(item));
 const seen=prior(clean.rows,old.rows);
 const attempts=seen.map(i=>({...clean.rows[i],reason:old.rows[i].reason}));
 if(seen.some(i=>old.rows[i].ok)||!attempts.some(r=>category(r.reason)==='decor'))return {...doc,baseline};
 const details=collectDetails([item],()=>({...clean,rows:attempts}))[item.id];
 const h=generate(lib,structuredClone(item.project.input));
 const causes=new Set(attempts.map(r=>category(r.reason)));
 const rows=doc.rows.slice();
 const keys=new Set();
 function offer(row,issues,rule){
  const local32=localConfig(h,row,issues);
  if(!local32)return;
  const repair={walls:[],...row.repair,local32};
  const key=JSON.stringify([row.changes,row.shifts,row.sills,repair]);
  if(keys.has(key))return;
  keys.add(key);
  rows.push({...row,repair,rule});
 }
 for(const [k,i] of seen.entries()){
  const row=clean.rows[i];
  const fixed=projectFor(item.project,row).input.fixed;
  const features={...row.features,...risks(h,fixed),missed:0};
  for(const c of ['decor','light','privacy','geometry','other'])features['cause_'+c]=+causes.has(c);
  offer({...row,features},conflicts(details[k]),1e8-k);
 }
 const issues=details.flatMap(conflicts);
 for(const row of doc.rows)offer(row,issues,row.rule+1);
 return {...doc,baseline,rows};
}

export function orders({rows,baseline},scores){
 assert(scores.length===rows.length&&scores.every(s=>Number.isFinite(s.ok)&&s.ok>=0&&s.ok<=1));
 assert(Number.isInteger(baseline)&&baseline>=0&&baseline<=rows.length);
 const rule=rows.map((_,i)=>i).sort((a,b)=>rows[b].rule-rows[a].rule||a-b);
 const net=rule.slice().sort((a,b)=>scores[b].ok-scores[a].ok);
 return {old:rule.filter(i=>i<baseline),rule,net};
}

async function main(){
 const step=process.argv[2];
 assert(['menu','order','test'].includes(step));
 const path=root+'order.json';
 if(step!=='test')assert(!existsSync(path)&&!existsSync(root+'test'));
 if(step==='menu'){
  await each(step,item=>propose32(item,read(root+'old/'+item.id+'.json')));
  return;
 }
 const scores=read(root+'scores.json'),control=read(root+'control/scores.json');
 const get=id=>read(root+'menu/'+id+'.json');
 if(step==='order'){
  const order={},other={};
  for(const {id} of panel()){
   const doc=get(id);
   order[id]=orders(doc,scores[id]);
   other[id]=orders(doc,control[id]).net;
  }
  save(root+'control/order.json',other);
  save(path,order);
  return;
 }
 const fixed=read(path),other=read(root+'control/order.json');
 await each('test',item=>{
  const id=item.id,doc=get(id);
  assert.deepEqual(orders(doc,scores[id]),fixed[id]);
  assert.deepEqual(orders(doc,control[id]).net,other[id]);
  return measure(item,doc);
 });
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)await main();
