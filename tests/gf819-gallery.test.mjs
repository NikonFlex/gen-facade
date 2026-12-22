import test from 'node:test';
import assert from 'node:assert/strict';
import {Script} from 'node:vm';
import {build,firstCase} from '../tools/hybrid/gf819/gallery.mjs';

function example(){
 const base={image:'before',material:'Бетон',theme:'Графит',s:0,a:80,share:0,contrast:null,
  reduce:false,reason:'Пояс закрывает покрытие'};
 const direct={...base,material:'Штукатурка',s:30};
 const complete={...direct,image:'after',s:100,share:.62,contrast:.35,reduce:true,reason:''};
 const cases=['plaster','wood','brick'].flatMap(job=>[false,true].map(allowed=>{
  const net=allowed&&job==='wood'?complete:direct;
  return {id:'581-h01',job,text:'Просьба </script> $&',allowed,base,direct,rule:direct,net,oracle:net};
 }));
 const plain={full:0,s:30,a:80},chosen={full:1,s:250/6,a:80};
 return {cases,images:{before:'AA==',after:'AQ=='},stats:{direct:plain,rule:plain,net:chosen,oracle:chosen}};
}

test('open a genuine improvement first, otherwise use the first case',()=>{
 const {cases}=example();
 assert.equal(firstCase(cases),cases[3]);
 assert.equal(firstCase(cases.slice(0,3)),cases[0]);
});

test('one offline page embeds the complete panel without interpreting data as HTML',()=>{
 const data=example();
 const html=build(data);
 assert.doesNotMatch(html,/https?:\/\/|<link\b|<script src=|fetch\(|Просьба <\/script>/);
 for(const id of ['house','job','allowed','method','request','base','direct','choice','summary'])
  assert(html.includes('id="'+id+'"'),id);
 const json=html.match(/<script id="data" type="application\/json">([\s\S]*?)<\/script>/)[1];
 assert.deepEqual(JSON.parse(json),data);
 const script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
 assert.doesNotThrow(()=>new Script(script));
});

test('reject incomplete panels, broken measurements and forbidden belt changes',()=>{
 for(const breakInput of [
  d=>d.cases.pop(),d=>d.cases.push(d.cases[0]),d=>delete d.images.after,
  d=>d.cases[0].net.share=1.1,d=>d.cases[0].net.reduce=true,
  d=>d.cases[0].base.contrast=undefined,d=>d.stats.net.full=7
 ]){
  const payload=example();
  breakInput(payload);
  assert.throws(()=>build(payload));
 }
});

test('review does not bypass permission and separates the diagnostic result',()=>{
 const d=example();
 d.review={net:{verified:1,total:6}};
 d.cases.forEach(c=>c.checked={...c.net});
 assert.match(build(d),/После проверки/);
 d.cases[0].checked.reduce=true;
 assert.throws(()=>build(d));
});
