import assert from 'node:assert/strict';
import {existsSync,mkdirSync,readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {checkPlane,installSlope} from '../gf84/slope.mjs';
import {clearance} from '../gf84/clearance.mjs';
installSlope();
const {lib,trial}=await import('../gf84/run.mjs');
const {diagnostics}=await import('./quality.mjs');
const {applyPatch,computePatch}=await import('../gf8/gallery/patch.mjs');
const {ACTIONS,applyAction}=await import('../gf8/actions.mjs');
const {menu}=await import('../gf84/policy.mjs');
const {loadHouse}=await import('../gf5/measure.mjs');
const {createContext}=await import('../gf8/engine.mjs');
const {generate}=await import('../fresh/synth/core.mjs');
const {save}=await import('../gf82/run.mjs');
const {score}=await import('../gf82/choice.mjs');
const {measure,withBelt}=await import('../gf82/inspect.mjs');
const {issuesFor}=await import('../gf82/limits.mjs');

const names=JSON.parse(readFileSync(new URL('menu.json',import.meta.url)));
const jobs=['roof','color','garden'];
const root='outputs/gf85';
const edit=(p,id)=>applyAction(p,ACTIONS.find(a=>a.id===id));
const houseGeometry=p=>generate(lib,structuredClone(p.input));
const red=p=>edit(p,'theme_7');
const garden=p=>edit(p,'garden_3');

function proposal(ctx,group,id) {
 const base=ctx.project;
 if(!id) return base;
 if(group===2) {
  if(id===5) return garden(base);
  const action=['w+30','w+20','w+10','sill-10',null,'w+30'][id-1];
  const next=edit(base,'window_living_'+action);
  return id===6?next:garden(next);
 }
 const accent=edit(edit(base,'secondary_wood'),'finish_entry');
 const wood=withBelt(ctx,accent)??accent;
 if(group===1) return [red(wood),red(base),wood,red(edit(base,'secondary_wood')),red(accent)][id-1];
 if(id===5) return wood;
 const from=base.input.roof;
 const first=from==='gable'?'shed':'gable';
 const target=id===2||id===3?from==='shed'?'gable':'shed':first;
 const rise=[1.3,1.6,1,1.6,0,1.3][id-1];
 const candidates=menu(id===6?base:wood,from==='flat').filter(p=>p.input.roof===target&&p.input.rise===rise);
 assert.ok(candidates.length);
 const p=candidates.at(-1);
 if(target==='shed'&&(id===2||id===3)) p.input.gf84Slope=id===2?'rear':'left';
 return p;
}

function rejected(reason) {
 assert.ok(reason?.trim());
 const issues=issuesFor(reason).map(x=>x.id==='unknown'?x.why:x.label);
 return {ok:false,reason,patch:null,feedback:issues.join(', ').slice(0,92)};
}

export function evaluate(ctx,group,id) {
 let p;
 try {p=proposal(ctx,group,id);}
 catch(err) {
  if(err.constructor===Error&&['Нарушена граница комнаты','Недопустимая отметка подоконника',
   'Нет подходящих окон гостиной'].includes(err.message)) return rejected(err.message);
  throw err;
 }
 const job=jobs[group];
 const phase=p.input.gf84Vent?'vent':p.input.roof!==ctx.project.input.roof?'rise':'base';
 const raw=group===0?trial(ctx,p,phase):measure(ctx,p,job);
 if(!raw.ok) return rejected(raw.reason);
 const h=houseGeometry(p);
 if(p.input.gf84Slope) assert.ok(checkPlane(h,h.c.level*h.c.floors));
 if(p.input.gf84Vent&&!clearance(h).ok) return rejected('Пересечение вентиляции на соседних стенах');
 const patch=computePatch(ctx.project,p);
 assert.deepEqual(applyPatch(ctx.project,patch),p);
 const fields=Object.values(patch).reduce((n,x)=>n+Object.keys(x.set).length+x.del.length,0);
 const goals=score(job,raw,ctx.base.signals);
 const quality=diagnostics(goals.rules,h);
 const notes=quality.rules.filter(r=>r.pass===false).map(r=>r.label);
 const feedback='S '+Math.round(goals.s)+' A '+Math.round(quality.a)+'. '+notes.join(', ').slice(0,76);
 const {facts,signals,hash}=raw;
 return {ok:true,patch,fields,hash,facts,signals,feedback,s:goals.s,...quality,
  exception:raw.exception??"none",evidence:raw.evidence??null};
}

export function context(id) {
 assert.match(id,/^h(0[1-9]|[12]\d|30)$/);
 return createContext(lib,loadHouse({id,dir:root+'/houses/'+id}));
}

export function computeHouse(id) {
 const ctx=context(id);
 const groups=names.map((menu,g)=>['Исходник',...menu].map((label,i)=>({label,...evaluate(ctx,g,i)})));
 assert.ok(groups.every(rows=>rows[0].ok&&rows[0].hash===ctx.base.hash));
 return {id,project:ctx.project,groups};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url) {
 mkdirSync(root+'/rows',{recursive:true});
 for(const id of process.argv.slice(2)) {
  const dst=root+'/rows/'+id+'.json';
  assert.ok(!existsSync(dst));
  save(dst,computeHouse(id));
  console.log(id);
 }
}
