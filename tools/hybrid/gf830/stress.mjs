import {root,methods,panel,read,plan,trace,category} from './run.mjs';
import {save} from '../gf829/data.mjs';
import assert from 'node:assert/strict';
import {existsSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

export function branches(rows,logits){
 assert.equal(rows.length,logits.length);
 return logits.map((s,i)=>{
  assert.equal(s.first,i);
  // Only force the starting index. Once it is removed, all remaining scores and tie breaks are intact.
  const forced=rows.slice();
  forced[i]={...rows[i],extra:0,rule:Number.MAX_VALUE};
  return plan(forced,s);
 });
}

const mapMethods=f=>Object.fromEntries(methods.map(m=>[m,f(m)]));
export function aggregate(trials){
 const groups=Object.values(Object.groupBy(trials,t=>t.id));
 const metrics=mapMethods(m=>{
  const count=group=>group.filter(t=>t.success[m]).length;
  const ok=count(trials);
  const mean=groups.reduce((sum,g)=>sum+count(g)/g.length,0);
  return {ok,rate:trials.length?ok/trials.length:null,perHouse:groups.length?mean/groups.length:null};
 });
 return {houses:groups.length,n:trials.length,methods:metrics};
}

function attempts(doc,orders){
 const {id,rows}=doc;
 if(rows.length<2)return [];
 const possible=rows.some(r=>r.ok);
 const mixed=possible&&rows.filter(r=>!r.ok).length>1;
 return orders.flatMap(o=>{
  const first=rows[o.first];
  if(first.ok)return [];
  const second=trace(o,first);
  const success=mapMethods(m=>{
   assert(second[m]!==o.first&&rows[second[m]]);
   return rows[second[m]].ok;
  });
  return [{id,first:o.first,cause:category(first.reason),mixed,possible,second,success}];
 });
}

function main(){
 const file=root+'diagnostic.json';
 assert(!existsSync(file));
 const alternate=read(root+'alternate.json'),original=read(root+'order.json');
 const schedule=panel().map(({id})=>{
  const orders=branches(read(root+'menu/'+id+'.json').rows,alternate[id]);
  if(orders.length)assert.deepEqual(orders[original[id].first],original[id]);
  return {id,orders};
 });
 const trials=schedule.flatMap(({id,orders})=>attempts(read(root+'test/'+id+'.json'),orders));
 save(file,{all:aggregate(trials),possible:aggregate(trials.filter(t=>t.possible)),
  mixed:aggregate(trials.filter(t=>t.mixed)),trials});
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)main();
