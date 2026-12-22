import {existsSync} from 'node:fs';
import test from 'node:test';
import assert from 'node:assert/strict';
import {lib,read} from '../tools/hybrid/gf88/scan.mjs';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {solveRow} from '../tools/hybrid/gf817/rows.mjs';
import {extend} from '../tools/hybrid/gf817/scan.mjs';
import {traceParts,verifyRun} from '../tools/hybrid/gf817/audit.mjs';
import {inspectTrim} from '../tools/hybrid/gf817/trim.mjs';
import {sample,structure} from '../tools/hybrid/gf817/confirm.mjs';

test('joint move keeps paired windows centred and the pier wide enough',()=>{
 const row=[1.6,3.6].map(u=>({kind:'window',u,b:.5,t:2.5,width:1.6,panes:2}));
 const wall={index:0,openings:row,length:5.2,margins:[.45,.45]};
 const rooms=[{wall:0,from:0,to:5.2,floor:1,use:'living'}];
 const h={c:{level:3,rooms,floors:1},r:{axisTolerance:.15,pier:.4}};
 const env=row.map(()=>({side:.2,top:0}));
 const plans=solveRow(h,wall,env,row.map(o=>({...o,width:1.8})));
 assert.ok(plans.length);
 for(const [a,b] of plans){
  assert.ok(a.u<1.6&&b.u>3.6);
  assert.ok(Math.abs(a.u+b.u-5.2)<1e-7);
  assert.ok(b.u-a.u>=2.2-1e-7);
 }
 assert.deepEqual(solveRow(h,wall,env,row.map(o=>({...o,width:2.3}))),[]);
 assert.equal(row[0].u,1.6);
});

test('reject stale controls before attempting an extension',()=>{
 assert.throws(()=>extend({id:'541-h13'},{id:'551-h13'}),/control/);
});

test('track linked trim and reject a plan losing it',()=>{
 const part=(x)=>({wall:1,opening:2,id:47,points:[[x,1],[x,2]]});
 const h=(...parts)=>({decor:{parts}});
 assert.equal(traceParts(h(part(0)),h(part(.2))).length,1);
 assert.equal(traceParts(h(part(0)),h(part(0))).length,0);
 assert.throws(()=>traceParts(h(part(0)),h()),/attachment/);
});
test('a control cannot claim an expanded ceiling',()=>{
 const base={lux:100,garden:true,a:85,ok:true};
 const doc={base,priorCount:1,actions:[{code:5,result:base},{code:2000,result:{...base,lux:125}}]};
 const r={pick:2000,s:100,a:85};
 verifyRun(doc,10,'ceiling',r);
 assert.throws(()=>verifyRun(doc,10,'exhaustive',r));
});

test('local construction detects disappearing trim without daylight or outcome labels',()=>{
 const h={decor:{parts:[{wall:0,opening:0,id:8}]}};
 const p={input:{fixed:[]}};
 assert.equal(inspectTrim(h,p,()=>h),'');
 assert.match(inspectTrim(h,p,()=>({decor:{parts:[]}})),/деталь/);
 assert.throws(()=>inspectTrim(h,p,()=>{throw new TypeError('unexpected')}),TypeError);
});

test('systematic confirmation sample refuses repeats and incomplete batches',()=>{
 const batch=Array.from({length:48},(_,i)=>({key:String(i+1)}));
 const ids=sample(batch,new Set()).map(v=>+v.key);
 assert.equal(ids.length,24);
 assert(!ids.includes(41)&&ids.includes(43));
 assert.deepEqual(ids.slice(0,6),[1,4,5,8,9,12]);
 assert.throws(()=>sample(batch,new Set(['5'])));
 assert.throws(()=>sample(batch.slice(1),new Set()));
});
test('confirmation builds the same opening features as GF8.16',()=>{
 const id='551-h01';
 const path='outputs/gf817/prior/'+id+'.json';
 if(!existsSync(path))return;
 const {nodes,edges}=read(path);
 const project=read('outputs/gf817/series/source/houses/h01/project.json');
 assert.deepEqual(structure(project,generate(lib,project.input)),{nodes,edges});
});
