import test from 'node:test';
import assert from 'node:assert/strict';
import {signals,linked,variants} from '../tools/hybrid/gf814/render.mjs';

const win=(u,y)=>({u,b:y+.9,t:y+2.3,width:1.2,kind:'window',panes:2});
const xs=[win(2,0),win(6,0),win(2,3),win(6,3)];
const wall={length:8,top:[[0,6],[8,6]]};
const config={floors:2,level:3,tolerance:.01};
test('links all matching storeys but not the next window',()=>{
 assert.deepEqual(linked(xs,config),[[0,2],[1,3]]);
 assert.equal(signals(xs.slice(0,2),xs.slice(0,2),wall,config).vertical,null);
});
test('a joint shift can preserve verticals but lose symmetry',()=>{
 const input={fixed:[xs],theme:1};
 const vs=variants(input,0,config);
 const result=n=>signals(xs,vs.find(v=>v.name===n).input.fixed[0],wall,config);
 assert.equal(result('one10').vertical,10);
 assert.equal(result('axis10').vertical,0);
 assert.ok(result('axis10').mirror>5);
 assert.equal(result('balanced').mirror,0);
 assert.equal(result('balanced').vertical,0);
 assert.equal(xs[0].u,2);
});
test('no vertical penalty for a width-only change, honest asymmetric baseline',()=>{
 const before=structuredClone(xs);
 before[0].width+=.2;
 assert.equal(signals(before,xs,wall,config).mirror,0);
 assert.equal(signals(xs,before,wall,config).vertical,0);
});

test('inapplicable axes are excluded and false alarms separated',async()=>{
 const {metric,restore}=await import('../tools/hybrid/gf814/report.mjs');
 const cases=[[null,null],[5,4],[0,6],[1,1],[9,9]].map(([vertical,n])=>({truth:{vertical},net:{vertical:n}}));
 const m=metric(cases,'net','vertical',5);
 assert.deepEqual([m.tp,m.fp,m.fn,m.tn,m.f1],[1,1,1,1,.5]);
 assert.deepEqual(restore(xs,[[140,260],[540,660],[140,260],[540,660]]),xs);
 assert.throws(()=>restore(xs,[null,null,null,null]));
});

test('keep the requested shift, veto rhythm damage and count false approvals',async()=>{
 const {select}=await import('../tools/hybrid/gf814/diagnostics.mjs');
 const ok={vertical:0,mirror:0,other:[]};
 const options=[{name:'axis10',net:{...ok,other:['простенки']}},{name:'one10',net:{...ok,vertical:10}},
 {name:'wall',net:ok},{name:'balanced',net:ok},{name:'theme',net:ok}];
 assert.equal(select(options,'net').name,'balanced');
 assert.equal(select(options.slice(0,2),'net'),null);
});
test('a third shared axis can restore rhythm without moving a door',async()=>{
 const {third}=await import('../tools/hybrid/gf814/recheck.mjs');
 assert.equal(third(xs,config),null);
 const three=[win(2,0),win(4,0),win(10,0),win(2,3),win(4,3),win(10,3),{...win(7,0),kind:'entry'}];
 const ys=third(three,config);
 assert.deepEqual(ys.map(o=>o.u),[2.1,4.05,9.9,2.1,4.05,9.9,7]);
 assert.equal(three[0].u,2);
});
test('widen a whole set without changing centres, doors or input',async()=>{
 const {widen}=await import('../tools/hybrid/gf814/repair.mjs');
 const row=[...xs,{...win(7,0),kind:'entry'}];
 const ys=widen(row,10);
 assert.deepEqual(ys.map(o=>o.width),[1.3,1.3,1.3,1.3,1.2]);
 assert.deepEqual(ys.map(o=>o.u),row.map(o=>o.u));
 assert.equal(row[0].width,1.2);
});
test('a matched wall never permits unrelated edits elsewhere on the house',async()=>{
 const {verifyProject}=await import('../tools/hybrid/gf814/audit.mjs');
 const input={fixed:[xs,xs],theme:1};
 const next=variants(input,0,config).find(v=>v.name==='balanced').input;
 const sample={w:0,wall,config,before:xs};
 verifyProject({input},{input:next},sample);
 assert.throws(()=>verifyProject({input},{input:{...next,theme:2}},sample));
 assert.throws(()=>verifyProject({input},{input},sample));
});
