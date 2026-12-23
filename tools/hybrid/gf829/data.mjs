import {anchors,panel as lastPanel,measure,projectFor} from '../gf828/run.mjs';
import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {conflictFeatures} from './features.mjs';

const prior=await import('../gf826/run.mjs');
const {outline}=await import('../gf825/run.mjs');
const {loadHouse}=await import('../gf5/measure.mjs');
const {generate}=await import('../fresh/synth/core.mjs');
const {lib,read}=await import('../gf88/scan.mjs');
const {save}=await import('../gf82/run.mjs');
export const root='outputs/gf829/';
export {measure,projectFor,read,save};

export function disjoint(train,test){
 const all=train.concat(test);
 for(const field of ['key','id'])assert.equal(new Set(all.map(i=>i[field])).size,all.length,field);
}

export function training(){
 const items=prior.panel(true).concat(lastPanel());
 assert.equal(items.length,287);
 return items;
}

export function panel(){
 const items=Array.from({length:48},(_,i)=>{
  const id='h'+String(i+1).padStart(2,'0');
  const house=loadHouse({id,dir:root+'series/source/houses/'+id});
  return {id:'641-'+id,key:outline(house.plan.pts),house,project:house.project};
 });
 disjoint(training(),items);
 return items;
}

export function expandSites(h,rows){
 const sites=anchors(h.decor.parts);
 const assigned=new Set(sites.map(String));
 const ids=new Set([...(h.c.decor?.items??[]),...sites.map(a=>a[0])]);
 const missing=w=>[...ids].some(id=>{
  if([13,17].includes(id))return !assigned.has(String([id,w,null]));
  return [45,47,48].includes(id)&&h.walls[w].openings.some((o,i)=>
   o.kind==='window'&&!assigned.has(String([id,w,i])));
 });
 const full=rows.map(r=>({...r,cm:10,shifts:r.changes.map(()=>0)}));
 return full.concat(full.filter(r=>r.changes.some(([w])=>missing(w))).map(r=>({
  ...r,repair:{walls:[],...r.repair,sites},rule:r.rule+1
 })));
}

export function menu(item){
 const h=generate(lib,structuredClone(item.project.input));
 const doc=prior.menu(item);
 return {...doc,rows:expandSites(h,doc.rows)};
}

export function combine(item,doc,cache,replay=measure){
 assert.equal(cache.key,item.key);
 assert.equal(cache.id,item.id);
 const frozen=cache.rows.filter(r=>r.cm===undefined||r.cm===10);
 const fixed=doc.rows.filter(r=>!r.repair?.sites);
 assert.equal(fixed.length,frozen.length);
 const old=fixed.map((r,i)=>{
  const prev=frozen[i];
  for(const k of Object.keys(r)){
   if(prev.cm===undefined&&['cm','shifts'].includes(k))continue;
   assert.deepEqual(prev[k],r[k],item.id+' '+i+' '+k);
  }
  return {...r,ok:prev.ok,reason:prev.reason};
 });
 const extra=doc.rows.slice(old.length);
 if(!extra.length)return {...doc,rows:old};
 const fresh=replay(item,{...doc,rows:extra});
 assert.deepEqual(fresh.base,cache.base);
 return {...doc,rows:old.concat(fresh.rows.map(({ok,reason},i)=>({...extra[i],ok,reason})))};
}

function train(item,doc){
 const path=/^6[23]1-/.test(item.id)?'gf827/test':'gf826/train';
 return combine(item,doc,read('outputs/'+path+'/'+item.id+'.json'));
}

export function enrich(item,doc){
 const h=generate(lib,structuredClone(item.project.input));
 return {...doc,rows:doc.rows.map(r=>({...r,features:{...r.features,...conflictFeatures(h,r)}}))};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [step,shard='0',total='1']=process.argv.slice(2);
 if(step==='split'){
  console.log('unique',panel().length+training().length);
 }else{
  assert(['train','menu'].includes(step));
  const items=step==='train'?training():panel();
  mkdirSync(root+step,{recursive:true});
  for(const [i,item] of items.entries()){
   if(i%+total!==+shard)continue;
   const dest=root+step+'/'+item.id+'.json';
   assert(!existsSync(dest),dest);
   const doc=menu(item);
   const out=enrich(item,step==='train'?train(item,doc):doc);
   save(dest,out);
   console.log(item.id,out.rows.length);
  }
 }
}
