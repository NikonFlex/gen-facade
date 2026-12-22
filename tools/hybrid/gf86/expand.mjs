import assert from 'node:assert/strict';
import {existsSync,mkdirSync,readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {context} from '../gf85/engine.mjs';
import {findRoom,roundMeters} from '../gf5/geometry.mjs';
import {applyPatch,computePatch} from '../gf8/gallery/patch.mjs';
import {diagnostics} from '../gf85/quality.mjs';
const {trial}=await import('../gf84/run.mjs');
const {menu}=await import('../gf84/policy.mjs');
const {generate}=await import('../fresh/synth/core.mjs');
const {checkPlane}=await import('../gf84/slope.mjs');
const {clearance}=await import('../gf84/clearance.mjs');
const {measure}=await import('../gf82/inspect.mjs');
const {score}=await import('../gf82/choice.mjs');
const {save}=await import('../gf82/run.mjs');

export function enlarge(base,lift,width) {
 const p=structuredClone(base);
 p.yard.garden='3';
 const {fixed,rooms,level}=p.input;
 let count=0;
 fixed.forEach((xs,i)=>{
  for(const w of xs) {
   if(w.kind!=='window'||findRoom(rooms,level,i,w).use!=='living')continue;
   w.t=roundMeters(w.t+lift/100);
   w.width=roundMeters(w.width+width/100);
   count++;
  }
 });
 assert.ok(count);
 return p;
}

export function roofOptions(from) {
 const slopes=[['right',1.6],['rear',1],['left',1.6],[null,1],['right',1]];
 if(from==='shed')return [1,1.9,2.2].map(rise=>({roof:'gable',rise}));
 return slopes.map(([side,rise])=>({roof:'shed',rise,side}));
}

function roofs(base,wood) {
 const parts=menu(wood,base.input.roof==='flat');
 return roofOptions(base.input.roof).map(({roof,rise,side})=>{
  const p=structuredClone(parts.findLast(t=>t.input.roof===roof));
  p.input.rise=rise;
  if(side)p.input.gf84Slope=side;
  const direction={left:'влево',right:'вправо',rear:'к саду'}[side]??'к улице';
  const name=roof==='gable'?'Двускатная':'Скат '+direction;
  return {label:name+' · '+rise+' м и дерево',p};
 });
}

function check(ctx,job,p) {
 if(job==='garden')return measure(ctx,p,job);
 const result=trial(ctx,p,p.input.gf84Vent?'vent':'rise');
 if(!result.ok)return result;
 const h=generate(ctx.lib,structuredClone(p.input));
 if(p.input.gf84Slope)assert.ok(checkPlane(h,h.c.level*h.c.floors));
 if(p.input.gf84Vent&&!clearance(h).ok)return {ok:false,reason:'Пересечение вентиляции на соседних стенах'};
 return result;
}

function inspect(ctx,job,{p,label}) {
 const raw=check(ctx,job,p);
 if(!raw.ok) {
  assert.ok(raw.reason?.trim());
  return {label,ok:false,reason:raw.reason,patch:null};
 }
 const patch=computePatch(ctx.project,p);
 assert.deepEqual(applyPatch(ctx.project,patch),p);
 const {facts,signals,hash}=raw;
 const {s,rules}=score(job,raw,ctx.base.signals);
 assert.ok(signals.living>=ctx.base.signals.living*.95-1e-6);
 assert.ok(signals.privateRays<=ctx.base.signals.privateRays);
 if(job==='roof')assert.ok(facts.wood&&facts.belt&&facts.roofChanged&&facts.covered);
 else assert.ok(facts.japanese);
 const quality=diagnostics(rules,generate(ctx.lib,structuredClone(p.input)));
 const fields=Object.values(patch).reduce((n,x)=>n+Object.keys(x.set).length+x.del.length,0);
 return {label,ok:true,patch,fields,hash,s,facts,signals,...quality,exception:raw.exception??'none'};
}

export function expand(id) {
 const ctx=context(id);
 const old=JSON.parse(readFileSync('outputs/gf85/rows/'+id+'.json'));
 assert.deepEqual(ctx.project,old.project);
 assert.equal(old.id,id);
 for(const rows of old.groups)assert.equal(rows[0].hash,ctx.base.hash);
 const t=old.groups[0][5];
 assert.ok(t.ok&&t.facts.wood&&t.facts.belt);
 const wood=applyPatch(ctx.project,t.patch);
 const roof=roofs(ctx.project,wood).map(c=>inspect(ctx,'roof',c));
 const garden=[[20,0],[10,0],[30,0],[20,10],[10,10]].map(([up,w])=>inspect(ctx,'garden',{
  label:'Японский сад · верх +'+up+' см'+(w?', ширина +'+w+' см':''),
  p:enlarge(ctx.project,up,w)
 }));
 return {id,groups:[roof,[],garden]};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url) {
 mkdirSync('outputs/gf86/rows',{recursive:true});
 for(const id of process.argv.slice(2)) {
  const dst='outputs/gf86/rows/'+id+'.json';
  const doc=expand(id);
  if(existsSync(dst))assert.deepEqual(doc,JSON.parse(readFileSync(dst)));
  else save(dst,doc);
  console.log(id,doc.groups.flat().filter(x=>x.ok).length);
 }
}
