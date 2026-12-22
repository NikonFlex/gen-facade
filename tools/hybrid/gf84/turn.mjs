import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {checkPlane,directions,installSlope} from './slope.mjs';
import {clearance} from './clearance.mjs';
installSlope();
const {lib,trial}=await import('./run.mjs');
const {context,save}=await import('../gf82/run.mjs');
const {read}=await import('../gf83/run.mjs');
const {generate}=await import('../fresh/synth/core.mjs');
const {applyPatch}=await import('../gf8/gallery/patch.mjs');
const {menu,select}=await import('./policy.mjs');
const out='outputs/gf84/turn';
mkdirSync(out,{recursive:true});

function assess(ctx,p) {
 const candidate=trial(ctx,p,p.input.gf84Vent?'vent':'rise');
 const label='Скат '+directions[p.input.gf84Slope]+' · '+p.input.rise+' м';
 if(candidate.ok) {
  const h=generate(lib,structuredClone(p.input));
  assert.ok(checkPlane(h,h.c.level*h.c.floors));
  assert.ok(clearance(h).ok);
  assert.equal(candidate.s,100);
  assert.ok(h.c.roof!==ctx.project.input.roof);
 }
 return {...candidate,label};
}

function turn(id) {
 const doc=read('outputs/gf84/rows/'+id+'.json');
 const previous=doc.trials[doc.picks.tint];
 const ctx=context(lib,id);
 assert.deepEqual(ctx.project,doc.project);
 const original=ctx.project.input;
 const vent=original.roof==='flat';
 const parent=applyPatch(doc.project,previous.patch);
 const trials=[previous];
 if(original.roof==='shed') return {id,trials,pick:0,skip:'Нужен другой тип крыши'};
 if(vent&&ctx.baseCtx.rec.codes.includes(127)) return {id,trials,pick:0,skip:'Обязателен парапет'};
 assert.deepEqual(parent.input.colors,original.colors);
 for(const p of menu(parent,vent).filter(x=>x.input.roof==='shed')) {
  for(const key of Object.keys(directions)) {
   p.input.gf84Slope=key;
   trials.push(assess(ctx,p));
  }
 }
 const pick=select(trials);
 return {id,trials,pick};
}

const ids=read('outputs/gf84/results.json').partial;
for(const id of process.argv.length>2?process.argv.slice(2):ids) {
 assert.ok(ids.includes(id));
 const path=out+'/'+id+'.json';
 const row=turn(id);
 if(existsSync(path))assert.deepEqual(row,read(path));
 else save(path,row);
 console.log(id,row.trials.length,row.pick,row.trials[row.pick].s);
}
