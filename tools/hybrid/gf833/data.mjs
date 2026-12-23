import {menu,enrich,measure,read,prior,propose32,projectFor} from '../gf832/run.mjs';
import assert from 'node:assert/strict';
import {existsSync,mkdirSync,readdirSync} from 'node:fs';
import {dirname} from 'node:path';
import {pathToFileURL} from 'node:url';
const {save:write}=await import('../gf82/run.mjs');
const {ranking,initial}=await import('../gf831/base.mjs');
const {outline}=await import('../gf825/run.mjs');
const {loadHouse}=await import('../gf5/measure.mjs');
export const root='outputs/gf833/';
export {menu,enrich,measure,read,prior,propose32,projectFor};
export function save(path,data){
 assert(!existsSync(path),path);
 mkdirSync(dirname(path),{recursive:true});
 write(path,data);
}
export function select(previous,slots,reserve){
 const keys=new Set(previous);
 const pick=slots.map(slot=>{
  if(keys.has(slot.key))return null;
  keys.add(slot.key);
  return slot;
 });
 if(!pick.includes(null))return pick;
 if(typeof reserve==='function')reserve=reserve();
 return pick.map((slot,i)=>{
  if(slot)return slot;
  const free=reserve.filter(r=>!keys.has(r.key));
  const next=free.find(r=>r.shape===slots[i].shape)??free[0];
  assert(next,'Reserve exhausted');
  keys.add(next.key);
  return next;
 });
}
function pool(dir){
 return Array.from({length:48},(_,i)=>{
  const source='h'+String(i+1).padStart(2,'0'),path=dir+'/source/houses/'+source;
  return {source,dir,key:outline(read(path+'/plan.json').pts),shape:read(path+'/card.json').outline};
 });
}
export function sample(){
 const keys=read('outputs/gf830/fit.json').train_keys;
 for(const dir of ['gf830/test','gf831/old','gf832/old']){
  const path='outputs/'+dir+'/';
  for(const name of readdirSync(path).filter(x=>x.endsWith('.json')))keys.push(read(path+name).key);
 }
 assert.equal(keys.length,527);
 assert.equal(new Set(keys).size,527);
 const slots=pool(root.slice(0,-1));
 return select(keys,slots,()=>pool('outputs/gf832/681')).map((d,i)=>({
  ...d,id:'691-'+slots[i].source,reserve:d!==slots[i]
 }));
}
function load({id,key,dir,source,reserve}){
 const house=loadHouse({id:source,dir:dir+'/source/houses/'+source});
 assert.equal(key,outline(house.plan.pts));
 return {id,key,house,project:house.project,reserve:!!reserve};
}
export function panel(){return read(root+'sample.json').map(load);}
export function learning(){
 const records=[];
 for(const dir of ['gf832/train','gf832/test']){
  const path='outputs/'+dir+'/';
  for(const name of readdirSync(path).filter(x=>x.endsWith('.json')).sort()){
   const file=path+name,{id,key}=read(file);
   const [s,h]=id.split('-');
   const reserve=id==='681-h32';
   const source=reserve?'h01':h;
   const folder={641:'gf829/series',651:'gf830/651',661:'gf830/661',671:'gf831/671',
    681:'gf832/excluded-'+(reserve?'681050':'681000')}[s];
   const old={641:'gf829/test',651:'gf830/test',661:'gf830/test',671:'gf831/old',681:'gf832/old'}[s];
   records.push({id,key,dir:'outputs/'+folder,source,file,old:'outputs/'+old+'/'+name});
  }
 }
 assert.equal(records.length,156);
 return records;
}
export function firstPair(item,clean,run=measure){
 const rows=Array(clean.rows.length).fill(null),indices=[];
 let base;
 function check(i){
  const doc=run(item,{...clean,rows:i===undefined?[]:[clean.rows[i]]});
  if(base)assert.deepEqual(doc.base,base);
  base=doc.base;
  if(i===undefined)return;
  rows[i]=doc.rows[0];
  indices.push(i);
 }
 const [first]=ranking(clean.rows);
 check(first);
 if(first!==undefined){
  const [,second]=initial(clean.rows,rows[first]);
  if(second!==undefined)check(second);
 }
 assert.deepEqual(indices,prior(clean.rows,rows));
 return {id:item.id,key:item.key,base,indices,rows};
}
export const labels=['ok','reason','a','flags','rays','hash','loss','shadow','third'];
export function masked(row,method){
 assert(labels.every(k=>!Object.hasOwn(row,k)));
 const features={...row.features};
 for(const k of Object.keys(features))if(k.startsWith('loc_')){
  if(method==='old')delete features[k];
  if(method==='control')features[k]=0;
 }
 return {...row,features};
}
export async function each(items,fn){
 const [part=0,total=1]=process.argv.slice(3).map(Number);
 assert(Number.isInteger(total)&&Number.isInteger(part)&&part>=0&&part<total);
 for(const [i,item] of items.entries())if(i%total===part){
  const result=await fn(item);
  console.log(JSON.stringify({id:item.id,...result}));
 }
}
export {load};
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 if(process.argv[2]==='sample')save(root+'sample.json',sample());
 else{
  assert.equal(process.argv[2],'first');
  await each(panel(),item=>{
   const doc=firstPair(item,enrich(item,menu(item)));
   save(root+'first/'+item.id+'.json',doc);
   return {attempts:doc.indices.length};
  });
 }
}
