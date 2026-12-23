// Exploratory analysis only. Read frozen predictions after the primary evaluation.
import {root,panel,projectFor} from './run.mjs';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
const {diffDecorParts,TARGET_REASON}=await import('../gf823/details.mjs');
const {generate}=await import('../fresh/synth/core.mjs');
const {lib,read}=await import('../gf88/scan.mjs');
const {save}=await import('../gf82/run.mjs');

export function minimal(rows,order){
 const min=Math.min(...rows.map(r=>r.extra));
 return order.find(i=>rows[i].extra===min);
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const orders=read(root+'order.json');
 const gen=p=>generate(lib,structuredClone(p.input)).decor;
 const diagnosis={success:0,extra:0,overMinimum:[],changedOutcome:[],decorOnly:{}};
 for(const {id,project} of panel(false)){
  const {rows}=read(root+'test/'+id+'.json');
  if(!rows.length)continue;
  const {net}=orders[id],first=rows[net[0]],pick=rows[minimal(rows,net)];
  if(pick.ok){
   diagnosis.success++;
   diagnosis.extra+=pick.extra;
  }
  if(first.extra>pick.extra)diagnosis.overMinimum.push(id);
  if(first.ok!==pick.ok)diagnosis.changedOutcome.push({id,from:first.ok,to:pick.ok});
  if(!rows.every(r=>r.reason===TARGET_REASON))continue;
  const before=gen(project);
  diagnosis.decorOnly[id]=rows.map(r=>{
   const {lost,added}=diffDecorParts(before,gen(projectFor(project,r)));
   assert(lost.length||added.length);
   return {lost,added};
  });
 }
 save(root+'diagnosis.json',diagnosis);
}
