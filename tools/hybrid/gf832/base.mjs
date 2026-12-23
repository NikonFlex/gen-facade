import {menu,enrich,measure,panel as last,read,save,prior,projectFor} from '../gf831/base.mjs';
import assert from 'node:assert/strict';
import {existsSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

const {training,disjoint,panel:series641}=await import('../gf829/data.mjs');
const {panel:series651}=await import('../gf830/run.mjs');
const {outline}=await import('../gf825/run.mjs');
const {loadHouse}=await import('../gf5/measure.mjs');
export const root='outputs/gf832/';
export {menu,enrich,measure,read,save,prior,projectFor};

export function validate(previous,items){
 disjoint(previous,items);
 return items;
}

export function panel(){
 const prev=[...training(),...series641(),...series651(),...last()];
 assert.equal(prev.length,479);
 return validate(prev,Array.from({length:48},(_,i)=>{
  const id='h'+String(i+1).padStart(2,'0');
  const [dir,source]=i===31?['681050','h01']:['681000',id];
  const house=loadHouse({id:source,dir:root+'excluded-'+dir+'/source/houses/'+source});
  return {id:'681-'+id,house,project:house.project,key:outline(house.plan.pts)};
 }));
}

export async function each(step,fn){
 const [,part='0',total='1']=process.argv.slice(2);
 assert(Number.isInteger(+total)&&Number.isInteger(+part)&&+part>=0&&+part<+total);
 for(const [i,item] of panel().entries()){
  if(i%+total!==+part)continue;
  const file=root+step+'/'+item.id+'.json';
  assert(!existsSync(file),file);
  const doc=await fn(item);
  save(file,doc);
  console.log(item.id,doc.rows?.length??'ok');
 }
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const step=process.argv[2];
 if(step==='check')console.log(panel().length);
 else{
  assert.equal(step,'old');
  await each(step,item=>measure(item,enrich(item,menu(item))));
 }
}
