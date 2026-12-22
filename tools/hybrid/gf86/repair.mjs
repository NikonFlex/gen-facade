import {readFileSync,existsSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
import {context} from '../gf85/engine.mjs';
import {applyPatch} from '../gf8/gallery/patch.mjs';
import {diagnostics} from '../gf85/quality.mjs';
const {trial}=await import('../gf84/run.mjs');
const {generate}=await import('../fresh/synth/core.mjs');
const {score}=await import('../gf82/choice.mjs');
const {save}=await import('../gf82/run.mjs');
const {clearance}=await import('../gf84/clearance.mjs');

export function improves(base,t) {
 return t.ok&&t.facts.belt&&t.a>base.a+1e-6&&
  base.points.every((x,i)=>t.points[i]>=x-1e-6)&&
  t.rules.every((q,i)=>q.pass!==false||base.rules[i].pass===false);
}

function tint(ctx,base,code) {
 const parent=applyPatch(ctx.project,base.patch);
 const p=structuredClone(parent);
 p.input.gf84Tint=code;
 const row=trial(ctx,p,'tint',parent);
 if(!row.ok)return {ok:false,code,reason:row.reason};
 const h=generate(ctx.lib,structuredClone(p.input));
 assert.ok(!p.input.gf84Vent||clearance(h).ok);
 assert.deepEqual(applyPatch(ctx.project,row.patch),p);
 assert.ok(row.evidence.tint.ok);
 assert.deepEqual(row.signals.living,base.signals.living);
 assert.deepEqual(row.signals.privateRays,base.signals.privateRays);
 const {rules,parts,s}=score('roof',row,ctx.base.signals);
 const {hash,patch,signals,facts}=row;
 const label=base.label+' · '+(code===8?'сосна':'лиственница');
 return {label,code,ok:true,hash,patch,signals,facts,s,points:parts.map(x=>x.points),...diagnostics(rules,h)};
}

function run() {
 const {records,houses}=JSON.parse(readFileSync('outputs/gf86/web/data.json'));
 const results=[];
 for(const r of records.filter(r=>r.target===0)) {
  const x=r.runs.expanded;
  assert.equal(x.g,0);
  const base=houses[r.house].groups[0][x.pick];
  if(!base.facts.wood||![5,11].some(i=>base.rules[i].pass===false))continue;
  const ctx=context(r.house);
  assert.deepEqual(ctx.project,houses[r.house].project);
  const trials=[8,9].map(n=>tint(ctx,base,n));
  const winner=trials.filter(t=>improves(base,t)).sort((a,b)=>b.a-a.a)[0];
  results.push({id:r.id,house:r.house,original:x.pick,a:base.a,trials,pick:trials.indexOf(winner)});
  console.log(r.house,base.a,winner?.a);
 }
 const dst='outputs/gf86/repairs.json';
 if(existsSync(dst))assert.deepEqual(results,JSON.parse(readFileSync(dst)));
 else save(dst,results);
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)run();
