import {root,panel} from './run.mjs';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const {read}=await import('../gf88/scan.mjs');
const {save}=await import('../gf82/run.mjs');
const {summarize}=await import('../gf825/report.mjs');

function original(d){
 const rows=d.rows.filter(r=>!r.repair?.link);
 assert.deepEqual(rows,d.rows.slice(0,rows.length));
 return {...d,rows};
}
function linked(d){
 return d.rows.filter(r=>r.repair?.link);
}
const possible=d=>d.rows.some(r=>r.ok);

export function report(docs,orders){
 const old=docs.map(original);
 const filtered={},rawOrders={},gains=[],changedMenus=[];
 for(const d of old){
  const n=d.rows.length,o=orders[d.id];
  filtered[d.id]=Object.fromEntries(Object.entries(o).map(([m,ids])=>[m,ids.filter(i=>i<n)]));
  rawOrders[d.id]={...o,net:o.raw};
 }
 for(const d of docs){
  const extra=linked(d);
  if(extra.length)changedMenus.push(d.id);
  if(possible(d)&&!possible(original(d)))gains.push(d.id);
 }
 const prior=summarize(old,filtered),full=summarize(docs,orders);
 const raw=summarize(docs,rawOrders);
 assert.equal(full.possible-prior.possible,gains.length);
 const newRows=docs.flatMap(linked);
 return {prior,full,raw:{one:raw.one.net,two:raw.two.net},gains,changedMenus,
  added:newRows.length,acceptedAdded:newRows.filter(r=>r.ok).length};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const orders=read(root+'order.json');
 const test=panel(false).map(({id,key})=>{
  const d=read(root+'test/'+id+'.json');
  assert.equal(d.id,id);
  assert.equal(d.key,key);
  return d;
 });
 assert.equal(test.length,48);
 const known=panel(true).filter(t=>t.id.startsWith('611-')).map(({id})=>{
  const d=read(root+'train/'+id+'.json'),old=original(d);
  const legacy=read('outputs/gf825/test/'+id+'.json');
  assert.equal(d.key,legacy.key);
  return {id,previous:possible(legacy),prior:possible(old),full:possible(d),
   added:linked(d).length,accepted:linked(d).filter(r=>r.ok).length,
   reasons:[...new Set(linked(d).filter(r=>!r.ok).map(r=>r.reason))]};
 });
 save(root+'results.json',{...report(test,orders),known});
}
