import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {install} from './install.mjs';
import {verifyTint} from './tint.mjs';
import {verifyVents} from './vent.mjs';
install();
const {select,menu,gate}=await import('./policy.mjs');
const {context,save}=await import('../gf82/run.mjs');
const {score}=await import('../gf82/choice.mjs');
const {issuesFor}=await import('../gf82/limits.mjs');
const {applyPatch,computePatch}=await import('../gf8/gallery/patch.mjs');
const {read}=await import('../gf83/run.mjs');
const {flow}=await import('../gf83/flow.mjs');
const {check}=await import('../gf83/check.mjs');
const {generate}=await import('../fresh/synth/core.mjs');
const {isRefusalError}=await import('../gf6/engine.mjs');
const {check31}=await import('../fresh/synth/check31.mjs');
const {load}=await import('../fresh/world33/cases.mjs');
const {DEFAULT_SITE}=await import('../gf5/measure.mjs');
export const {lib}=load(DEFAULT_SITE);
const geometry=(ctx,p)=>generate(ctx.lib,structuredClone(p.input));
const failed=(reason,evidence)=>({ok:false,reason,hash:'',signals:null,facts:null,exception:'none',strictReason:'',evidence});

function ventCheck(ctx,p) {
 const input=ctx.project.input;
 assert.equal(input.roof,'flat');
 const h=geometry(ctx,p);
 const applied=check31(h).applied;
 const rec=ctx.baseCtx.rec;
 const vents=verifyVents(geometry(ctx,ctx.project),h);
 const path=flow(h);
 const lost=rec.applied.filter(i=>!applied.includes(i));
 const reason=gate(rec,input.decor,applied)||(!vents.ok&&vents.reason)||(!path.ok&&path.reason);
 const evidence={vents,flow:path,lost,note:'Выходов вентиляции до и после — '+vents.before+' и '+vents.after+'.'};
 if(reason) return failed(reason,evidence);
 assert.deepEqual(lost,[127]);
 const copy={...rec,applied:rec.applied.filter(i=>i!==127)};
 const result=check({...ctx,baseCtx:{...ctx.baseCtx,rec:copy}},p);
 evidence.originalException=result.exception;
 if(result.ok) {
  assert.equal(result.signals.outlets,path.outlets);
  assert.ok(result.facts.covered);
 }
 return {...result,evidence,exception:result.ok?'vent':'none'};
}

function inspect(ctx,p,phase,parent) {
 const vent=p.input.gf84Vent;
 let raw;
 try {
  raw=vent?ventCheck(ctx,p):check(ctx,p);
 } catch(error) {
  if(!isRefusalError(error)) throw error;
  return failed(error.message,{note:error.message,flow:null,lost:[]});
 }
 if(!raw.ok) return raw;
 const h=geometry(ctx,p);
 const ev=raw.evidence;
 if(phase==='rise'||phase==='vent') {
  ev.flow=flow(h);
  if(!ev.flow.ok) return failed(ev.flow.reason,ev);
  assert.equal(raw.signals.outlets,ev.flow.outlets);
  ev.angles=h.planes.map(([x,y])=>Math.atan(Math.hypot(x,y))*180/Math.PI);
  ev.note+=' Подъём '+p.input.rise+' м. Углы скатов '+ev.angles.map(a=>a.toFixed(1)+'°').join(', ')+'.';
 }
 if(phase==='tint') {
  const color=ctx.lib.themes[p.input.gf84Tint].colors.accent;
  ev.tint=verifyTint(geometry(ctx,parent),h,color);
  if(!ev.tint.ok) return failed(ev.tint.reason,ev);
  assert.equal(raw.facts.delta,ev.tint.after);
  ev.note+=' Изменён только оттенок деревянной полосы входа.';
 }
 if(!raw.facts.belt) return failed('Утрачен исходный пояс',ev);
 return raw;
}

export function trial(ctx,p,phase,parent) {
 const original=ctx.original??ctx.project;
 const patch=computePatch(original,p);
 assert.deepEqual(applyPatch(original,patch),p);
 assert.ok(!patch.yard);
 const fields=[...Object.keys(patch.input?.set??{}),...(patch.input?.del??[])].map(k=>'input.'+k);
 const raw=inspect(ctx,p,phase,parent);
 const values=raw.ok?score('roof',raw,ctx.base.signals):{s:null,a:null,rules:[],parts:[]};
 if(!raw.ok) assert.ok(raw.reason);
 const issues=raw.ok?values.rules.filter(r=>!r.pass).map(r=>r.label):
  issuesFor(raw.reason).map(i=>i.id==='unknown'?raw.reason:i.label+' — '+i.why);
 if(!raw.ok&&!issues.length) issues.push(raw.reason);
 return {...raw,...values,issues,phase,fields,patch:raw.ok?patch:null};
}

function control(ctx,old) {
 assert.deepEqual(ctx.project,old.project);
 const saved=old.trials[old.picks.color];
 const p=applyPatch(ctx.project,saved.patch);
 const base=trial(ctx,ctx.project,'base');
 assert.equal(base.hash,old.trials[0].hash);
 if(saved.paint) {
  const ref=structuredClone(ctx.project);
  ref.input.colors=p.input.colors;
  ctx={...ctx,original:ctx.project,project:ref};
 }
 const prior=trial(ctx,p,'prior');
 for(const k of ['s','a','hash','facts','signals']) assert.deepEqual(prior[k],saved[k],k);
 assert.deepEqual(prior.patch,saved.patch);
 return {ctx,p,trials:[{...base,label:'Исходный дом'},{...prior,label:'GF8.3 · '+saved.label}]};
}

function roofs(state,phase) {
 const {ctx,p,trials}=state;
 const vent=phase==='vent';
 if(trials[1].s===100||vent&&ctx.project.input.roof!=='flat') return;
 for(const next of menu(p,vent)) {
  const {roof,rise,decor}=next.input;
  const name=roof==='gable'?'Двускатная':'Односкатная';
  const extra=decor.items.length>p.input.decor.items.length?' с доборами':'';
  const label=name+' '+rise+' м'+extra+(vent?' и вентиляцией':'');
  trials.push({...trial(ctx,next,phase),label});
 }
}

export function runHouse(lib,id) {
 const old=read('outputs/gf83/local/'+id+'.json');
 const state=control(context(lib,id),old);
 const {trials,ctx}=state;
 const picks={prior:1};
 for(const phase of ['rise','vent']) {
  roofs(state,phase);
  picks[phase]=select(trials);
 }
 const winner=trials[picks.vent];
 if(winner.facts.wood&&!winner.facts.contrast) {
  const parent=applyPatch(old.project,winner.patch);
  for(const [code,label] of [[8,'Сосна'],[9,'Медовая лиственница']]) {
   const next=structuredClone(parent);
   next.input.gf84Tint=code;
   trials.push({...trial(ctx,next,'tint',parent),label:'Только вход · '+label});
  }
 }
 picks.tint=select(trials);
 return {id,project:old.project,trials,picks};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url) {
 const dir=process.env.GF84_ROWS||'outputs/gf84/rows';
 mkdirSync(dir,{recursive:true});
 for(const id of process.argv.slice(2)) {
  assert.match(id,/^(471|481)-h\d{2}$/);
  const path=dir+'/'+id+'.json';
  assert.ok(!existsSync(path),path);
  const doc=runHouse(lib,id);
  save(path,doc);
  console.log(id,doc.trials.length,doc.picks,doc.trials[doc.picks.tint].s);
 }
}
