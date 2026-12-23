import './install.mjs';
import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
const {read,save,projectFor,menu,measure,enrich,training,disjoint,panel:earlier}=await import('../gf829/data.mjs');
const {panel:last,category}=await import('../gf830/run.mjs');
const {foldRetry}=await import('../gf830/fold.mjs');
const {outline}=await import('../gf825/run.mjs');
const {loadHouse}=await import('../gf5/measure.mjs');
export const root='outputs/gf831/';
export {read,save,projectFor,measure,menu,enrich,category};

export function panel(){
 const items=Array.from({length:48},(_,i)=>{
  const id='h'+String(i+1).padStart(2,'0');
  const house=loadHouse({id,dir:root+'671/source/houses/'+id});
  return {id:'671-'+id,key:outline(house.plan.pts),house,project:house.project};
 });
 disjoint([...training(),...earlier(),...last()],items);
 return items;
}

export function oldDoc(id){
 const dir=id.startsWith('641')?'gf829/test/':id.startsWith('671')?'gf831/old/':'gf830/test/';
 return read('outputs/'+dir+id+'.json');
}

export function development(){
 const items=[...earlier(),...last()].filter(i=>!oldDoc(i.id).rows.some(r=>r.ok));
 assert.equal(items.length,60);
 return items;
}

export const ranking=rows=>rows.map((_,i)=>i).sort((a,b)=>
 rows[a].extra-rows[b].extra||rows[b].rule-rows[a].rule||a-b);

function mode(r){
 const x=r.repair;
 return [x?.fold,x?.boards,x?.spacing,x?.link?.shade,x?.link?.pilaster].map(Boolean).join();
}

export function initial(rows,first){
 assert(rows.every(r=>!('ok' in r)&&!('reason' in r)));
 const [i,...rest]=ranking(rows);
 if(i===undefined)return [];
 if(first.ok||!rest.length)return [i];
 const cause=category(first.reason);
 const key=cause==='decor'?mode:r=>JSON.stringify(r.changes);
 const change=cause==='other'?undefined:rest.find(j=>key(rows[i])!==key(rows[j]));
 return [i,foldRetry(rows,i,cause,change??rest[0])];
}

export function prior(rows,labeled,budget=2){
 const ranked=ranking(rows),start=initial(rows,labeled[ranked[0]]);
 const out=[];
 for(const i of new Set([...start,...ranked])){
  out.push(i);
  if(labeled[i].ok||out.length===budget)break;
 }
 return out;
}

export async function each(step,items,fn){
 const [,part='0',total='1']=process.argv.slice(2);
 assert(Number.isInteger(+total)&&Number.isInteger(+part)&&+part>=0&&+part<+total);
 mkdirSync(root+step,{recursive:true});
 for(const [i,item] of items.entries()){
  if(i%+total!==+part)continue;
  const file=root+step+'/'+item.id+'.json';
  assert(!existsSync(file),file);
  const doc=await fn(item);
  save(file,doc);
  console.log(item.id,doc.rows.length);
 }
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 assert.equal(process.argv[2],'old');
 await each('old',panel(),item=>measure(item,enrich(item,menu(item))));
}
