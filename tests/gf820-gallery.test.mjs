import test from 'node:test';
import assert from 'node:assert/strict';
import {Script} from 'node:vm';
import {build,firstCase} from '../tools/hybrid/gf820/gallery.mjs';

function panel(){
 const base={image:'before',s:0,a:80,covered:0,total:4,code:null,scale:null,loss:0,
  reason:'',attempts:[]};
 const attempt={code:45,scale:1,reason:'Слишком близко к углу </script> $&',ok:false};
 const direct={...base,attempts:[attempt],reason:'Сохранён исходник'};
 const applied={code:47,scale:.8,reason:'',ok:true};
 const net={image:'after',s:75,a:80,covered:3,total:4,code:47,scale:.8,loss:2.6,
  reason:'Окно у угла осталось без ставен',attempts:[applied]};
 const net2={...net,attempts:[attempt,applied]};
 const item={id:'591-h01',job:'shutters',base,direct,rule:direct,net,net2,rule2:net2,oracle:net};
 const empty={...item,id:'591-h02',net:direct,net2:direct,rule2:direct,oracle:direct};
 return {cases:[empty,item],images:{before:'AA==',after:'AQ=='}};
}

test('prefer one network attempt, then two, then an illustrated result',()=>{
 const {cases}=panel();
 assert.deepEqual(firstCase(cases),{index:1,method:'net'});
 cases[1].net=cases[1].direct;
 assert.deepEqual(firstCase(cases),{index:1,method:'net2'});
 cases[1].net2=cases[1].direct;
 assert.equal(firstCase(cases).index,1);
});

test('one offline page keeps attempts and frames, including literal HTML in reasons',()=>{
 const data=panel(),html=build(data);
 assert.doesNotMatch(html,/https?:\/\/|<link\b|<script src=|fetch\(|углу <\/script>/);
 for(const id of ['house','job','method','link','base','choice','attempts','summary'])
  assert(html.includes('id="'+id+'"'),id);
 const json=html.match(/<script id="payload" type="application\/json">([\s\S]*?)<\/script>/)[1];
 assert.deepEqual(JSON.parse(json).data,data);
 assert.doesNotThrow(()=>new Script(html.match(/<script>([\s\S]*?)<\/script>/)[1]));
});

test('reject ambiguous links, missing images, impossible counts or inconsistent attempts',()=>{
 for(const alter of [
  d=>d.cases.push(d.cases[0]),d=>delete d.images.after,d=>d.cases[1].net.covered=5,
  d=>d.cases[1].net.total=7,d=>d.cases[1].net2.attempts[0].ok=0,
  d=>d.cases[1].job='unknown',d=>d.cases[1].net.loss=NaN
 ]){
  const data=panel();
  alter(data);
  assert.throws(()=>build(data));
 }
});
