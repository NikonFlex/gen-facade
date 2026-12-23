// Exploratory only. This rule was proposed after inspecting the two neural wins.
import {root,panel,read,trace,category} from './run.mjs';
import {result,summarize} from './report.mjs';
import {save} from '../gf829/data.mjs';
import assert from 'node:assert/strict';
import {existsSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

export function foldRetry(rows,first,cause,fallback){
 assert(rows.every(r=>!('ok' in r)&&!('reason' in r)));
 if(cause!=='decor'||rows[first].repair?.fold||!rows[first].features.decor_shutter_parts)return fallback;
 const choices=rows.map((r,i)=>i).filter(i=>rows[i].repair?.fold);
 return choices.sort((a,b)=>rows[a].extra-rows[b].extra||rows[b].rule-rows[a].rule||a-b)[0]??fallback;
}

function main(){
 const file=root+'exploratory.json',orders=read(root+'order.json');
 assert(!existsSync(file));
 const changed=[];
 const docs=panel().map(({id})=>{
  const rows=read(root+'menu/'+id+'.json').rows,order=orders[id];
  const doc=read(root+'test/'+id+'.json'),first=doc.rows[order.first];
  if(first?.ok===false){
   const cause=category(first.reason),branch=trace(order,first);
   const index=foldRetry(rows,order.first,cause,branch.rule);
   if(index!==branch.rule)changed.push({id,from:branch.rule,to:index});
   branch.rule=index;
  }
  return result(doc,order);
 });
 const stats=summarize(docs);
 const minExtra=docs.filter(d=>d.possible).reduce((sum,d)=>
  sum+Math.min(...d.rows.filter(r=>r.ok).map(r=>r.extra)),0);
 save(file,{postHoc:true,changed,fold:stats.methods.rule,minExtra});
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)main();
