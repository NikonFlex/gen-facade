import {root,panel,measure,menu,enrich,read,save} from './data.mjs';
import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

export function verifyMenu(doc){
 assert(!Object.hasOwn(doc,'base'));
 for(const r of doc.rows){
  assert.deepEqual(Object.keys(r).sort(),['changes','cm','extra','features','repair','rule','shifts']);
  assert(r.cm===10&&r.shifts.every(x=>x===0)&&r.changes.length===r.shifts.length);
  assert(Object.values(r.features).every(Number.isFinite));
 }
}

export function orders(rows,scores){
 assert.equal(scores.length,rows.length);
 for(const [i,row] of rows.entries()){
  assert(Number.isInteger(row.extra)&&row.extra>=0&&Number.isFinite(row.rule));
  for(const p of [scores[i].ok,scores[i].decor])assert(Number.isFinite(p)&&p>=0&&p<=1);
 }
 const rank=values=>rows.map((r,i)=>i).sort((a,b)=>rows[a].extra-rows[b].extra||values[b]-values[a]||a-b);
 return {rule:rank(rows.map(r=>r.rule)),net:rank(scores.map(s=>s.ok))};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [step,part='0',total='1']=process.argv.slice(2);
 assert(step==='order'||step==='test');
 const items=panel(),scores=read(root+'scores.json');
 assert.deepEqual(Object.keys(scores).sort(),items.map(i=>i.id).sort());
 const orderFile=root+'order.json',testDir=root+'test/';
 if(step==='order')assert(!existsSync(orderFile)&&!existsSync(testDir));
 else mkdirSync(testDir,{recursive:true});
 const order=step==='order'?{}:read(orderFile);
 for(const [i,item] of items.entries()){
  if(step==='test'&&i%+total!==+part)continue;
  const doc=read(root+'menu/'+item.id+'.json');
  verifyMenu(doc);
  assert.deepEqual(doc,enrich(item,menu(item)));
  const sorted=orders(doc.rows,scores[item.id]);
  if(step==='order')order[item.id]=sorted;
  else{
   assert.deepEqual(order[item.id],sorted);
   const target=testDir+item.id+'.json';
   assert(!existsSync(target));
   save(target,measure(item,doc));
   console.log(item.id,doc.rows.length);
  }
 }
 if(step==='order')save(orderFile,order);
}
