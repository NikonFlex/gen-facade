import './install.mjs';
import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
const prior=await import('../gf826/run.mjs');
const {halfMenu,axes}=await import('./half.mjs');
const {projectFor,measure}=prior;
export {axes,projectFor,measure};
const {lib,read}=await import('../gf88/scan.mjs');
const {save}=await import('../gf82/run.mjs');
const {loadHouse}=await import('../gf5/measure.mjs');
const {generate}=await import('../fresh/synth/core.mjs');
const {outline}=await import('../gf825/run.mjs');
export const root='outputs/gf827/';
export const control=()=>prior.panel(false);

export function panel(){
 const fit=read(prior.root+'fit.json');
 const seen=new Set(fit.train_keys),items=control();
 for(let i=1;i<=48;i++){
  const id='h'+String(i).padStart(2,'0');
  const house=loadHouse({id,dir:root+'series/source/houses/'+id});
  items.push({id:'631-'+id,key:outline(house.plan.pts),house,project:house.project});
 }
 for(const item of items){
  assert(!seen.has(item.key),'Повтор контура '+item.id);
  seen.add(item.key);
 }
 assert.equal(items.length,96);
 return items;
}

export function menu(item){
 const {id,key,rows:full,...ten}=prior.menu(item);
 const h=generate(lib,structuredClone(item.project.input));
 const {rows:half,...five}=halfMenu(item,h);
 const rows=full.map(r=>({...r,cm:10,shifts:r.changes.map(()=>0)})).concat(half);
 return {id,key,stages:{10:ten,5:five},rows};
}

export function orders({rows},scores){
 const rank=values=>{
  assert(values.length===rows.length&&values.every(Number.isFinite));
  return rows.map((_,i)=>i).sort((a,b)=>rows[b].cm-rows[a].cm||rows[a].extra-rows[b].extra||
   values[b]-values[a]||a-b);
 };
 return {rule:rank(rows.map(r=>r.rule)),net:rank(scores)};
}

// Replay the existing 10 cm control exactly and evaluate only new proposals here.
function labeled(item,doc){
 if(item.id.startsWith('631-'))return measure(item,doc);
 const frozen=read(prior.root+'test/'+item.id+'.json');
 assert.equal(frozen.key,item.key);
 const first=doc.rows.filter(r=>r.cm===10);
 assert.equal(first.length,frozen.rows.length);
 const full=first.map((r,i)=>{
  const old=frozen.rows[i];
  for(const k of ['changes','extra','repair','features','rule'])assert.deepEqual(r[k],old[k]);
  return {...old,...r};
 });
 const next=measure(item,{...doc,rows:doc.rows.filter(r=>r.cm===5)});
 assert.deepEqual(next.base,frozen.base);
 return {...next,rows:full.concat(next.rows)};
}

function main(){
 const [step,part='0',count='1']=process.argv.slice(2);
 assert(['menu','test','order'].includes(step));
 assert(Number.isInteger(+count)&&Number.isInteger(+part)&&+part>=0&&+part<+count);
 const items=panel();
 if(step==='order'){
  assert(!existsSync(root+'order.json')&&!existsSync(root+'test'));
  const scores=read(root+'scores.json');
  assert.deepEqual(Object.keys(scores).sort(),items.map(i=>i.id).sort());
  const order={};
  for(const item of items){
   const doc=read(root+'menu/'+item.id+'.json');
   assert.equal(doc.key,item.key);
   assert.equal(doc.id,item.id);
   assert(!doc.base&&doc.rows.every(r=>!('ok' in r)&&!('reason' in r)));
   order[item.id]=orders(doc,scores[item.id]);
  }
  save(root+'order.json',order);
  return;
 }
 mkdirSync(root+step,{recursive:true});
 for(const [i,item] of items.entries()){
  if(i%+count!==+part)continue;
  const path=root+step+'/'+item.id+'.json';
  assert(!existsSync(path));
  const doc=menu(item);
  if(step==='test'){
   assert.deepEqual(doc,read(root+'menu/'+item.id+'.json'));
   assert.deepEqual(orders(doc,read(root+'scores.json')[item.id]),read(root+'order.json')[item.id]);
  }
  save(path,step==='menu'?doc:labeled(item,doc));
  console.log(item.id,doc.rows.length);
 }
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)main();
