import {test} from 'node:test';
import assert from 'node:assert/strict';
import {plans,guard,choose,protect} from '../tools/hybrid/gf824/run.mjs';

const diff=(...codes)=>({lost:codes.map((code,i)=>({code,wall:i+1})),added:[]});
test('repairs target only affected codes and use zero-based walls',()=>{
 assert.deepEqual(plans(diff(128,55)),[]);
 assert.deepEqual(plans(diff(17,128))[0],{walls:[0],boards:false,fold:false,spacing:true});
 assert.deepEqual(plans(diff(45)).map(x=>x.fold),[true]);
 const both=plans(diff(13,47));
 assert.deepEqual(both.map(x=>[x.boards,x.fold,x.spacing]),[[true,false,true],[false,true,true]]);
 assert.deepEqual(both[0].walls,[0,1]);
});
test('floor for each goal, daylight and privacy',()=>{
 const old={finish:88,shutters:33,a:80};
 const next={...old,priorLoss:0,loss:0,rays:2};
 assert.equal(guard(old,next,2),'');
 for(const change of [{finish:87},{shutters:31},{a:79},{loss:.001},{priorLoss:1},{rays:3}]){
  assert(guard(old,{...next,...change},2));
 }
 assert.throws(()=>guard(old,{...next,loss:NaN},2));
});
test('rank accepted projects by S, A, extras and stable order, otherwise roll back',()=>{
 const r={ok:true,s:70,a:80,extra:3};
 assert.equal(choose([]),-1);
 assert.equal(choose([{...r,ok:false}]),-1);
 assert.equal(choose([r,{...r,a:100,s:60},{...r,extra:2},r]),2);
 assert.equal(choose([r,{...r,a:81,extra:8}]),1);
});
test('protection detects lost items even when code remains, repaints and changed opening',()=>{
 const part={id:45,wall:0,opening:1,color:'red'};
 const home=(...parts)=>({decor:{parts,rooftop:[]},metrics:{finishes:{zones:[]}}});
 const h=home(part,part);
 assert.equal(protect(h,h),'');
 assert(protect(h,home(part)));
 assert(protect(h,home(part,{...part,opening:2})));
 assert(protect(h,home(part,{...part,color:'black'})));
});
test('extra shadows include slats, beam ends and Z shutters once',async()=>{
 const {extraBoxes}=await import('../tools/hybrid/gf824/shadows.mjs');
 const parts=[13,17,48,47,45].map(id=>({id,wall:0,points:[[1,1],[1.5,2]],z:.028,depth:.023}));
 const boxes=extraBoxes({walls:[{start:[0,0],end:[4,0],length:4}],decor:{parts}});
 assert.equal(boxes.length,3);
 assert.deepEqual(boxes[0].size,[.5,1,.023]);
 assert(boxes.every(box=>box.center.every(Number.isFinite)));
});
