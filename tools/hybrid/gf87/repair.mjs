import {pathToFileURL} from 'node:url';
import {existsSync} from 'node:fs';
import assert from 'node:assert/strict';
import {applyPatch} from '../gf8/gallery/patch.mjs';
import {recommendations} from '../gf85/quality.mjs';
import {read,root} from './report.mjs';
import {menuBest} from './select.mjs';

export function heights(rise,angle) {
 const min=recommendations[4][2][0];
 assert.ok(angle>0&&angle<min&&rise>0);
 const tan=a=>Math.tan(a*Math.PI/180);
 const ticks=Math.ceil(20*rise*tan(min)/tan(angle)-1e-8);
 return [ticks,ticks+1,ticks+2].map(n=>n/20);
}

async function repair(){
 const {inspect}=await import('./run.mjs');
 const {context}=await import('../gf85/engine.mjs');
 const {save}=await import('../gf82/run.mjs');
 const {trial}=await import('../gf84/run.mjs');
 const out=[];
 for(const house of Object.values(read('../gf86/web/data').houses)){
  const {id,groups}=house;
  const job=read('rows/'+id).jobs.find(x=>x.job==='roof');
  if(job.best.s===100)continue;
  const full=groups[0].filter(t=>t.ok&&t.s===100&&t.rules[10].pass===false);
  if(!full.length)continue;
  const ctx=context(id),trials=[];
  const keep=applyPatch(ctx.project,job.best.patch);
  for(const row of full){
   const proposal=applyPatch(ctx.project,row.patch);
   assert.equal(proposal.input.roof,'shed');
   assert.equal(inspect(ctx,proposal,0,row.label).hash,row.hash);
   const angle=row.rules[10].readings[0];
   for(const rise of heights(proposal.input.rise,angle)){
    const p=structuredClone(proposal);
    p.input.rise=rise;
    if(keep.input.gf84Tint)p.input.gf84Tint=keep.input.gf84Tint;
    assert.deepEqual(p.input.fixed,ctx.project.input.fixed);
    const t=inspect(ctx,p,0,'Подъём '+rise+' м');
    if(t.ok&&p.input.gf84Tint){
     const parent=structuredClone(p);
     delete parent.input.gf84Tint;
     const checked=trial(ctx,p,'tint',parent);
     assert.ok(checked.ok&&checked.evidence.tint.ok&&checked.hash===t.hash);
    }
    trials.push({rise,angle,...t});
   }
  }
  const winner=menuBest(job.best,trials);
  out.push({id,job:job.id,pick:trials.indexOf(winner),trials});
  console.log(id,trials.indexOf(winner),trials.map(t=>[t.rise,t.reason??t.a,t.rules?.[10].readings]));
 }
 const dst=root+'rescue.json';
 if(existsSync(dst))assert.deepEqual(out,read('rescue'));
 else save(dst,out);
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)await repair();
