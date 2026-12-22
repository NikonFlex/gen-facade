import {readFileSync,existsSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
import {pick,order} from './policy.mjs';

export const upgrade=(current,extra)=>pick([current,...extra],extra.map((_,i)=>i+1));

async function main() {
 const {context}=await import('./engine.mjs');
 const {lib}=await import('../gf84/run.mjs');
 const {measure}=await import('../gf82/inspect.mjs');
 const {score}=await import('../gf82/choice.mjs');
 const {diagnostics}=await import('./quality.mjs');
 const {generate}=await import('../fresh/synth/core.mjs');
 const {ACTIONS,applyAction}=await import('../gf8/actions.mjs');
 const {computePatch}=await import('../gf8/gallery/patch.mjs');
 const {save}=await import('../gf82/run.mjs');
 const action=id=>ACTIONS.find(a=>a.id===id);
 const proposed=[[5,0],[0,15],[5,15],[10,15]];
 const result=[];
 for(let n=1;n<=30;n++) {
  const id='h'+String(n).padStart(2,'0');
  const group=JSON.parse(readFileSync('outputs/gf85/rows/'+id+'.json')).groups[2];
  const best=group[pick(group,order[2])];
  if(best.s===100)continue;
  const ctx=context(id);
  const extra=proposed.map(([width,lower])=>{
   const proposal={width,lower};
   let p=applyAction(ctx.project,action('garden_3'));
   try {
    if(width)p=applyAction(p,{...action('window_living_w+10'),dWidth:width});
    if(lower)p=applyAction(p,action('window_living_sill-15'));
   } catch(e) {
    if(e.constructor!==Error||!['Нарушена граница комнаты','Недопустимая отметка подоконника'].includes(e.message))throw e;
    return {...proposal,ok:false,reason:e.message};
   }
   const raw=measure(ctx,p,'garden');
   if(!raw.ok)return {...proposal,ok:false,reason:raw.reason};
   assert.ok(raw.facts.japanese);
   const goals=score('garden',raw,ctx.base.signals);
   const {rules,a}=diagnostics(goals.rules,generate(lib,structuredClone(p.input)));
   return {...proposal,ok:true,fields:1+Number(!!width||!!lower),s:goals.s,a,hash:raw.hash,
    warnings:rules.filter(r=>r.pass===false).map(r=>r.label),patch:computePatch(ctx.project,p)};
  });
  const selected=upgrade(best,extra);
  const {s,a}=selected?extra[selected-1]:best;
  result.push({id,oldS:best.s,oldA:best.a,selected,s,a,extra});
  console.log(id,best.s,s);
 }
 const path='outputs/gf85/daylight.json';
 if(existsSync(path))assert.deepEqual(result,JSON.parse(readFileSync(path)));
 else save(path,result);
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url) await main();
