import test from 'node:test';
import assert from 'node:assert/strict';
import {install} from '../tools/hybrid/gf821/install.mjs';

install();
const {quality}=await import('../tools/hybrid/gf822/quality.mjs');
const {generate}=await import('../tools/hybrid/fresh/synth/core.mjs');
const {evaluate}=await import('../tools/hybrid/gf8/engine.mjs');
const {makeProject}=await import('../tools/hybrid/gf819/surface.mjs');
const {setup}=await import('../tools/hybrid/gf820/scan.mjs');
const {panel}=await import('../tools/hybrid/gf821/run.mjs');
const {structure}=await import('../tools/hybrid/gf817/confirm.mjs');
const houses=panel(),first=setup(houses[0]);

function widen(state,by,group=false){
 const project=structuredClone(state.ctx.project);
 const {nodes}=structure(project,state.before);
 const living=nodes.filter(n=>n.use==='living');
 const walls=new Set(living.map(n=>n.wall));
 for(const n of group?nodes.filter(n=>walls.has(n.wall)):living){
  project.input.fixed[n.wall][n.index].width=+(n.width+by).toFixed(9);
 }
 return project;
}

function check(state,p,signals=state.ctx.base.signals){
 const h=generate(state.ctx.lib,structuredClone(p.input));
 return quality(state,h,signals,p);
}

test('601-h01 reproduces A and all applicability flags, accepts aligned growth',()=>{
 const {ctx,base}=first;
 assert.deepEqual(check(first,ctx.project),{ok:true,reason:'',a:base.a,flags:base.flags});
 const p=widen(first,.10);
 const ev=evaluate(ctx,p,['window']);
 assert.ok(ev.ok,ev.reason);
 assert.equal(check(first,p,ev.signals).ok,true);
 assert.match(check(first,widen(first,.05)).reason,/сетки/);
 assert.match(check(first,widen(first,.10,true)).reason,/типоразмеров/);
});

test('rejects mismatched drawings, moved axes, partial groups and changes outside living walls',()=>{
 const p=widen(first,.10);
 const {before,ctx}=first;
 assert.match(quality(first,before,ctx.base.signals,p).reason,/проект/);
 const moved=structuredClone(p);
 moved.input.fixed[0][0].u+=.05;
 assert.match(check(first,moved).reason,/проём/);
 const partial=structuredClone(p);
 partial.input.fixed[5][0].width=ctx.project.input.fixed[5][0].width;
 assert.match(check(first,partial).reason,/ширин/);
 const other=structuredClone(p);
 other.input.fixed[0][0].width+=.1;
 assert.match(check(first,other).reason,/ширин/);
});

test('601-h04 notices broken symmetry and reveals a missing belt',()=>{
 const state=setup(houses[3]);
 const widened=check(state,widen(state,.1));
 assert.equal(widened.ok,false);
 assert.match(widened.reason,/симметрия/);
 const plain=structuredClone(state.ctx.project);
 plain.input.finish='plain';
 const lost=check(state,plain);
 assert.equal(lost.ok,false);
 assert.equal(lost.flags[4],false);
 assert.match(lost.reason,/рекомендации 5/);
});

test('601-h06 recomputes entrance contrast and refuses loss of main coverage',()=>{
 const state=setup(houses[5]);
 assert.equal(state.base.flags[5],false);
 const p=makeProject(state.ctx.project,{theme:3,material:'plaster',reduce:false});
 const ev=evaluate(state.ctx,p,['material','theme']);
 assert.ok(ev.ok,ev.reason);
 const updated=check(state,p,ev.signals);
 assert.equal(updated.ok,true);
 assert.equal(updated.flags[5],true);
 assert(updated.a>state.base.a);
 const h=generate(state.ctx.lib,structuredClone(p.input));
 h.metrics.finishes.exposedMain=0;
 const lost=quality(state,h,ev.signals,p);
 assert.equal(lost.ok,false);
 assert.equal(lost.flags[9],false);
 assert.match(lost.reason,/рекомендации 10/);
});
