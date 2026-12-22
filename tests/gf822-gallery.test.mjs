import test from 'node:test';
import assert from 'node:assert/strict';
import {Script} from 'node:vm';
import {build,prepare} from '../tools/hybrid/gf822/gallery.mjs';

function example(){
 const base={image:'AQ==',s:0,a:90,loss:0,width:0,shutters:0,finish:0,label:'Исходный дом'};
 const best={image:'Ag==',s:100,a:100,loss:4.876,width:100,shutters:100,finish:100,label:'После поиска'};
 const vision=[
  {opening:1,direct:['caps','flowers'],isolated:['shutters','same']},
  {opening:4,direct:['shutters','same'],isolated:['shutters','shutters']}
 ];
 return {cases:[
  {id:'601-h01',base,first:best,best,vision:[],issues:[]},
  {id:'601-h02',base,first:base,best:base,issues:['Отказ </script> $&']},
  {id:'601-h03',base,first:base,best,vision,issues:['Откат']}
 ]};
}

test('prefer a newly solved request and count complete pairs separately from full houses',()=>{
 const data=example();
 const {initial,summary,filters,checks}=prepare(data);
 assert.equal(initial,2);
 assert.equal(summary.base.full,0);
 assert.equal(summary.first.full,1);
 assert.equal(summary.best.full,2);
 assert.equal(summary.best.s,200/3);
 assert.deepEqual(filters,{all:[0,1,2],gain:[2],partial:[1],errors:[2]});
 assert.deepEqual(checks,{total:2,direct:1,isolated:1});
 data.cases.pop();
 assert.equal(prepare(data).initial,0);
});

test('reject duplicate houses, invalid scores or unpaired predictions',()=>{
 for(const alter of [
  d=>d.cases.push(d.cases[0]), d=>d.cases[0].base.image='',
  d=>d.cases[0].base.width=101, d=>d.cases[1].best.loss=NaN,
  d=>d.cases[2].vision[0].direct.pop(), d=>d.cases[2].vision[1].isolated[1]='unknown',
  d=>d.cases[2].vision[1].opening=1
 ]){
  const data=example();
  alter(data);
  assert.throws(()=>build(data));
 }
});

test('embed drawings and escaped text on a single offline page with valid JS',()=>{
 const data=example(),html=build(data);
 assert.doesNotMatch(html,/https?:\/\/|<link\b|<script src=|fetch\(|Отказ <\/script>/);
 for(const id of ['filter','house','stages','link','base','choice','issues','vision','summary'])
  assert(html.includes('id="'+id+'"'),id);
 const json=html.match(/<script id="payload" type="application\/json">([\s\S]*?)<\/script>/)[1];
 assert.deepEqual(JSON.parse(json).cases,data.cases);
 assert.doesNotThrow(()=>new Script(html.match(/<script>([\s\S]*?)<\/script>/)[1]));
});
