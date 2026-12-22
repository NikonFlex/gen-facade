import assert from 'node:assert/strict';
import {existsSync,readFileSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {applyPatch,computePatch} from '../gf8/gallery/patch.mjs';
import {menuBest,better} from './select.mjs';
import {diagnostics} from '../gf85/quality.mjs';
const {context}=await import('../gf85/engine.mjs');
const {adjustRhythm,inset,lift,resize}=await import('./windows.mjs');
const {trial}=await import('../gf84/run.mjs');
const {clearance}=await import('../gf84/clearance.mjs');
const {checkPlane}=await import('../gf84/slope.mjs');
const {measure}=await import('../gf82/inspect.mjs');
const {score}=await import('../gf82/choice.mjs');
const {save}=await import('../gf82/run.mjs');
const {generate}=await import('../fresh/synth/core.mjs');
const {checkGrid}=await import('../fresh/arch37/catalogue.mjs');
const {isRefusalError}=await import('../gf6/engine.mjs');
const jobs=['roof','color','garden'];
const read=name=>JSON.parse(readFileSync('outputs/gf86/'+name+'.json'));
const {houses,records}=read('web/data');
const tints=read('repairs').filter(t=>t.pick>=0);

export function inspect(ctx,p,g,label) {
 const job=jobs[g];
 const phase=p.input.gf84Vent?'vent':p.input.roof===ctx.project.input.roof?'base':'rise';
 const raw=g===0?trial(ctx,p,phase):measure(ctx,p,job);
 if(!raw.ok)return {ok:false,reason:raw.reason};
 const h=generate(ctx.lib,structuredClone(p.input));
 if(p.input.gf84Vent)assert.ok(clearance(h).ok);
 if(p.input.gf84Slope)assert.ok(checkPlane(h,h.c.level*h.c.floors));
 const {s,parts,rules}=score(job,raw,ctx.base.signals);
 const {facts,signals,hash}=raw;
 const patch=computePatch(ctx.project,p);
 assert.deepEqual(applyPatch(ctx.project,patch),p);
 assert.ok(signals.privateRays<=ctx.base.signals.privateRays);
 assert.ok(signals.living>=ctx.base.signals.living*.95-1e-6);
 return {label,ok:true,patch,facts,signals,hash,s,points:parts.map(x=>x.points),...diagnostics(rules,h)};
}

function replay(ctx,row,g) {
 const p=applyPatch(ctx.project,row.patch);
 const fresh=inspect(ctx,p,g,row.label);
 assert.ok(fresh.ok,fresh.reason);
 for(const key of ['s','a','rules','signals','facts','hash','points'])assert.deepEqual(fresh[key],row[key],key);
 return fresh;
}

function proposals(p,widths,base) {
 const fail=i=>base.rules[i].pass===false;
 const out=[];
 if(fail(7))out.push(['Линия верха',lift(p)]);
 if(fail(0))out.push(['Отступы',inset(p,widths)]);
 if(fail(6))for(const n of [0,2,8,24,80])out.push(['Ритм · '+(n+1),adjustRhythm(p,widths,n)]);
 if(fail(8))for(const delta of [-.1,.1,.2])out.push(['Ширина · '+Math.round(delta*100)+' см',resize(p,widths,delta)]);
 return out;
}

function compare(ctx,g,best,proposal) {
 const [label,p]=proposal;
 const parent=applyPatch(ctx.project,best.patch);
 assert.deepEqual({...p,input:{...p.input,fixed:parent.input.fixed}},parent);
 try {checkGrid(p.input.fixed);}
 catch(err){if(!isRefusalError(err))throw err;return {ok:false,reason:err.message};}
 return inspect(ctx,p,g,label);
}

function optimize(ctx,g,start) {
 const h=generate(ctx.lib,structuredClone(ctx.project.input));
 const widths=h.walls.map(w=>w.length);
 let best=start;
 const seen=new Set(),log=[];
 for(let round=1;round<=3;round++) {
  const parent=applyPatch(ctx.project,best.patch);
  seen.add(JSON.stringify(parent.input.fixed));
  const options=proposals(parent,widths,best);
  const variants=[];
  for(const [label,p] of options) {
   const key=JSON.stringify(p.input.fixed);
   if(seen.has(key))continue;
   seen.add(key);
   const t=compare(ctx,g,best,[label,p]);
   log.push({round,label,ok:t.ok,reason:why(best,t),...(t.ok?{s:t.s,a:t.a,hash:t.hash}:{})});
   if(t.ok)variants.push(t);
  }
  const next=menuBest(best,variants);
  if(next===best)break;
  best=next;
 }
 return {best,log};
}

function why(base,t) {
 if(!t.ok)return t.reason;
 if(better(base,t))return 'Допустимое улучшение';
 if(t.points.some((v,i)=>v<base.points[i]-1e-6))return 'Потеря пожелания';
 if(!t.facts.belt)return 'Утрачен пояс';
 if(t.rules.some((v,i)=>v.pass!==true&&v.pass!==base.rules[i].pass))return 'Изменились условия или появились замечания';
 return 'Нет улучшения';
}

function solve(ctx,r,more) {
 const g=r.target;
 const rows=houses[r.house].groups[g],x=r.runs.expanded;
 assert.equal(x.g,g);
 const tint=tints.find(t=>t.id===r.id);
 const base=tint?tint.trials[tint.pick]:rows[x.pick];
 const start=replay(ctx,base,g);
 const all=menuBest(base,rows);
 const menu=all===base?start:replay(ctx,all,g);
 const {best,log}=more||g===2?optimize(ctx,g,menu):{best:menu,log:[]};
 if(best!==start)assert.ok(better(start,best));
 return {id:r.id,job:jobs[g],text:r.text,start,menu,best,log};
}

export function main(more,ids) {
 const dir='outputs/gf87/'+(more?'optional':'rows');
 mkdirSync(dir,{recursive:true});
 for(const id of ids) {
  const ctx=context(id);
  assert.deepEqual(ctx.project,houses[id].project);
  const jobs=records.filter(r=>r.house===id&&(!more||r.target!==2)).map(r=>solve(ctx,r,more));
  assert.equal(jobs.length,more?2:3);
  const dst=dir+'/'+id+'.json';
  if(existsSync(dst)) assert.deepEqual({id,jobs},JSON.parse(readFileSync(dst)));
  else save(dst,{id,jobs});
  console.log(id,jobs.map(t=>[t.start.a,t.best.a,t.log.length].map(Math.round).join('/')).join(' '));
 }
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)main(false,process.argv.slice(2));
