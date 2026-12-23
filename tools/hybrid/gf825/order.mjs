import {root,panel,orders} from './run.mjs';
import assert from 'node:assert/strict';
import {existsSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
const {read}=await import('../gf88/scan.mjs');
const {save}=await import('../gf82/run.mjs');

export function lock(items,scores,get){
 assert.deepEqual(Object.keys(scores).sort(),items.map(i=>i.id).sort());
 return Object.fromEntries(items.map(({id,key})=>{
  const doc=get(id);
  assert.equal(doc.id,id);
  assert.equal(doc.key,key);
  assert(!('base' in doc));
  for(const row of doc.rows){
   assert(!['ok','reason','a','hash','rays','loss','shadow','flags'].some(k=>k in row));
   assert(Number.isFinite(row.rule));
  }
  return [id,orders(doc,scores[id])];
 }));
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const items=panel(false);
 assert.equal(items.length,48);
 assert(!existsSync(root+'order.json')&&!existsSync(root+'test'));
 const order=lock(items,read(root+'scores.json'),id=>read(root+'menu/'+id+'.json'));
 save(root+'order.json',order);
}
