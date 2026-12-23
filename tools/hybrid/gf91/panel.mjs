import assert from 'node:assert/strict';
import {readdirSync,readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

const read=file=>JSON.parse(readFileSync('outputs/'+file));

export function select(items,seen,count){
 const chosen=[];
 for(const item of items){
  if(seen.has(item.key))continue;
  seen.add(item.key);
  chosen.push(item);
  if(chosen.length===count)break;
 }
 return chosen;
}

function series(folder,outline){
 return Array.from({length:48},(_,i)=>{
  const source='h'+String(i+1).padStart(2,'0');
  const path=folder+'/source/houses/'+source;
  const key=outline(read(path+'/plan.json').pts);
  const id=folder.split('/').at(-1).slice(0,3)+'-'+source;
  return {id,source,dir:'outputs/'+path,key};
 });
}

function history(outline){
 const seen=new Set();
 for(const seriesId of ['gf830','gf833']){
  for(const key of read(seriesId+'/fit.json').train_keys)seen.add(key);
 }
 for(const folder of ['gf830/test','gf831/old','gf832/old','gf833/test']){
  for(const name of readdirSync('outputs/'+folder).filter(s=>s.endsWith('.json')))
   seen.add(read(folder+'/'+name).key);
 }
 for(const folder of ['gf825/series','gf826/series','gf829/series','gf833',
  'gf9/701000','gf9/711000','gf9/721000']){
  for(const item of series(folder,outline))seen.add(item.key);
 }
 for(const name of ['train','test','reserve']){
  for(const {key} of read('gf9/'+name+'.json'))assert(seen.has(key));
 }
 return seen;
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 // This dependency installs historical loader hooks, so it only runs here.
 const {outline}=await import('../gf825/run.mjs');
 const seen=history(outline);
 const candidates=[731,741,751].flatMap(id=>series('gf91/'+id+'000',outline));
 const prior=seen.size;
 const chosen=select(candidates,seen,120);
 assert(new Set(chosen.map(d=>d.id)).size===chosen.length);
 assert(chosen.length>=96);
 writeFileSync('outputs/gf91/test.json',JSON.stringify(chosen),{flag:'wx'});
 console.log({prior,candidates:candidates.length,selected:chosen.length,last:chosen.at(-1).id});
}
