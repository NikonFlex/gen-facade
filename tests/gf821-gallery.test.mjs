import test from 'node:test';
import assert from 'node:assert/strict';
import {Script} from 'node:vm';
import {build,prepare} from '../tools/hybrid/gf821/gallery.mjs';

function example(){
 const window={opening:2,yes:false,found:false,weak:false,score:.01};
 const base={image:'before',label:'Исходник',reason:'',s:0,a:90,loss:0,windows:[window]};
 const repair={...base,image:'after',s:100,label:'Крепление под отливом',
  windows:[{...window,yes:true,weak:true,score:.25}]};
 const fail={...base,reason:'Отказ </script> $&',windows:[{...window,found:true,score:.7}]};
 return {images:{before:'AA==',after:'AQ=='},cases:[
  {id:'601-h01',job:'caps',base,standard:fail,repair:base},
  {id:'601-h02',job:'flowers',base,standard:base,repair}
 ]};
}

test('open a gain first and distinguish false positives, missed details and weak contrast',()=>{
 const {initial,rows,stats}=prepare(example());
 assert.equal(initial,1);
 assert.deepEqual(rows[1],{gain:true,refusal:false,error:['repair'],weak:['repair']});
 assert.deepEqual(rows[0],{gain:false,refusal:true,error:['standard'],weak:[]});
 assert.equal(stats.repair.full,1);
 assert.equal(stats.repair.missed,1);
 assert.equal(stats.repair.extra,0);
 assert.equal(stats.standard.extra,1);
 assert.equal(stats.repair.weak,1);
 const d=example();
 d.cases[1].repair.windows[0].found=true;
 d.cases[1].repair.windows[0].score=.95;
 assert.deepEqual(prepare(d).rows[1].error,[]);
 assert.deepEqual(prepare(d).rows[1].weak,['repair']);
});

test('one offline page safely includes all cases, three stages and individual predictions',()=>{
 const d=example(),html=build(d);
 assert.doesNotMatch(html,/https?:\/\/|<link\b|<script src=|fetch\(|Отказ <\/script>/);
 for(const id of ['filter','house','job','stages','link','highlight','windows','summary'])
  assert(html.includes('id="'+id+'"'),id);
 const json=html.match(/<script id="payload" type="application\/json">([\s\S]*?)<\/script>/)[1];
 assert.deepEqual(JSON.parse(json).data,d);
 assert.doesNotThrow(()=>new Script(html.match(/<script>([\s\S]*?)<\/script>/)[1]));
});

test('refuse ambiguous identities, missing drawings, malformed probabilities and changed opening sets',()=>{
 for(const alter of [
  d=>d.cases.push(d.cases[0]),d=>delete d.images.after,
  d=>d.cases[1].repair.windows[0].score=1.1,d=>d.cases[1].repair.windows[0].found=0,
  d=>d.cases[1].repair.windows[0].opening=4,d=>d.cases[1].repair.windows.push(d.cases[1].repair.windows[0]),
  d=>d.cases[1].job='unknown',d=>d.cases[1].repair.loss=NaN
 ]){
  const d=example();
  alter(d);
  assert.throws(()=>build(d));
 }
});
