import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {lib} from '../tools/hybrid/gf88/scan.mjs';
import {graph} from '../tools/hybrid/gf861/v2/graph.mjs';
import {branches,parseBatch} from '../tools/hybrid/gf861/v2/search.mjs';

const panel=JSON.parse(readFileSync('outputs/gf861/panel.json'));
const house=panel.houses[11],brief=panel.briefs[0],g=graph(lib,house);
const p={style:3,roof:'flat',material:'brick',secondary:'wood',finish:'plain',bands:[],decor:[],
 composition:'balanced',rhythm:'regular',order:'observe',profile:'wide',ops:[]};
test('B0 mirrors native, reuse verbatim',()=>{
 const source=path=>readFileSync('tools/hybrid/gf861/'+path+'.mjs','utf8');
 const old=source('search'),v2=source('v2/native').replaceAll('export function','function');
 assert.ok(v2.includes(old.slice(old.indexOf('function nativeInputs'),old.indexOf('function execute'))));
});
test('bad answer burns a batch, no parsing prose or silently truncating',()=>{
 for(const bad of ['no','null','{"programs":[1]}','```json\n{}\n```']){
  const batch=parseBatch(bad,1);
  assert.equal(batch.length,9);assert.ok(batch.every(item=>item.parseError));
 }
});
test('shared 3, patch by earlier slot only, exact costs, no future answers',async()=>{
 const prompts=[];
 const infer=async (prompt,round)=>{
  prompts.push(prompt);
  const patches=[{base:1,changes:{style:4}},{base:7,changes:{style:2}},{base:1,changes:{ops:[]}}];
  const programs=Array(9).fill(p).map((v,i)=>i===8?{...v,marker:'NEVERSEETHIS'}:v);
  return JSON.stringify(round===1?{programs}:{patches});
 };
 const [once,agent]=await branches({house,brief,graph:g,infer,cache:new Map()});
 assert.equal(prompts.length,3);
 assert.ok(prompts.every(s=>!s.includes('NEVERSEETHIS')&&s.includes(brief.text)));
 assert.ok(prompts[1].includes('"slot":3')&&!prompts[1].includes('"slot":4'));
 assert.ok(prompts[2].includes('"slot":6'));
 assert.equal(agent.trials.length,9);assert.equal(once.trials.length,9);
 assert.equal(once.trials[8].result.calls,0);
 assert.deepEqual(agent.trials[3].dsl,{...p,style:4});
 assert.equal(agent.trials[4].result.calls,0);
 assert.ok(agent.trials[1].replay);
 assert.deepEqual(agent.trials.slice(0,3).map(t=>t.result),once.trials.slice(0,3).map(t=>t.result));
});
test('invalid request cannot mint a parent or a free retry',async()=>{
 const [once,agent]=await branches({house,brief,graph:g,infer:async()=>'{',cache:new Map()});
 for(const t of [agent,once]){
  assert.equal(t.trials.length,9);assert.deepEqual(t.portfolio,[]);
  assert.ok(t.trials.every(v=>v.result.calls===0&&!v.result.ok));
 }
});
test('journal rejects a different question or missing answer on replay',async()=>{
 const {journal}=await import('../tools/hybrid/gf861/v2/run.mjs');
 const fs=await import('node:fs'),tmp=fs.mkdtempSync('/tmp/gf861-test-');
 try{
  fs.mkdirSync(tmp+'/predictions');
  const ask=journal(tmp,'foo','replay');
  await assert.rejects(ask('light',1,'x'));
  fs.writeFileSync(tmp+'/predictions/foo-light-1.json',JSON.stringify({prompt:'x',text:'y'}));
  await assert.rejects(ask('light',1,'z'));
  assert.equal(await ask('light',1,'x'),'y');
 }finally{fs.rmSync(tmp,{recursive:true})}
});
test('matched CPU probe has same graph and only three attempts per model',async()=>{
 const {probePrompt,scoreProbe}=await import('../tools/hybrid/gf861/v2/probe.mjs');
 assert.ok(probePrompt(house,g,brief).includes(JSON.stringify(g)));
 const trial=scoreProbe(house,brief,'{"programs":[]}');
 assert.equal(trial.trials.length,3);
 assert.equal(trial.trials[0].result.calls,0);
});
