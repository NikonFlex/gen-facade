import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {generate} from '../fresh/synth/core.mjs';
import {check31} from '../fresh/synth/check31.mjs';
import {save} from '../gf82/run.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {raster} from '../gf815/eyes.mjs';
import {facts} from '../gf819/surface.mjs';
import {root,batch,attach,lossOf} from './scan.mjs';
import {roomLight} from './light.mjs';

const codes={flowers:[54],caps:[39,40],shutters:[45,47]};
const budgets={base:0,direct:1,rule:1,net:1,net2:2,rule2:2};
export function verifyChoice(task,pick){
 const {attempts}=pick;
 assert.equal(attempts.length,new Set(attempts).size);
 let best=task.base,idx=-1;
 for(const i of attempts){
  const a=task.actions[i],r=a.result;
  if(!r.ok||r.s<best.s||r.s===best.s&&r.a<best.a)continue;
  if(r.s===best.s&&r.a===best.a){
   if(idx<0)continue;
   const delta=Math.abs(a.scale-1)-Math.abs(task.actions[idx].scale-1);
   if(delta>0||delta===0&&i>idx)continue;
  }
  best=r;
  idx=i;
 }
 assert.equal(pick.idx,idx);
 assert.equal(pick.s,best.s);
 assert.equal(pick.a,best.a);
}
function matches(p,wall,job){
 return p.wall===wall&&codes[job].includes(p.id);
}
export function attachments(h,wall,job){
 const ids=new Set();
 for(const p of h.decor.parts.filter(p=>matches(p,wall,job))){
  assert.equal(h.walls[wall].openings[p.opening]?.kind,'window');
  ids.add(p.opening);
 }
 return [...ids].sort((a,b)=>a-b);
}
function render(frame,task,i){
 const {doc,item,before,box,images,checks}=frame;
 const {job,base}=task,wall=doc.wall;
 const a=task.actions[i],r=a?a.result:base;
 const project=a?attach(item.project,a,wall):item.project;
 const h=a?generate(lib,structuredClone(project.input)):before;
 const image=item.id+(a?'-'+a.code+'-'+a.scale:'');
 const openings=attachments(h,wall,job);
 assert.equal(r.covered,openings.length);
 assert.equal(r.total,h.walls[wall].openings.filter(o=>o.kind==='window').length);
 assert.equal(r.s,r.total?100*r.covered/r.total:0);
 if(a){
  assert(r.ok);
  check31(h,before);
  assert.deepEqual(h.walls,before.walls);
  assert.deepEqual(h.planes,before.planes);
  assert.deepEqual(facts(h),facts(before));
  assert.deepEqual(h.decor.parts.filter(p=>p.id!==a.code),before.decor.parts);
  assert.equal(h.decor.parts.filter(p=>p.id===a.code).every(p=>p.wall===wall),true);
  assert.deepEqual([...r.selected].sort((x,y)=>x-y),openings);
  assert.deepEqual(roomLight(h,item.house.plan),r.light);
  assert.equal(lossOf(doc.light,r.light).loss,r.loss);
  assert(r.loss<=5+1e-6&&r.area<=.25+1e-6&&r.a===base.a);
 }
 images[image]??=raster(h,wall,box);
 // Remove only one attachment. A changed crop cannot be credited to a neighbouring window.
 for(const opening of openings){
  const parts=h.decor.parts.filter(p=>!(matches(p,wall,job)&&p.opening===opening));
  const removed=raster({...h,decor:{...h.decor,parts}},wall,box);
  checks.push({image,job,opening,removed});
 }
 return {image,s:r.s,a:r.a,total:r.total,covered:r.covered,loss:r.loss??0,
  code:a?.code??null,scale:a?.scale??null};
}
async function audit(item,cases){
 const {why}=await import('./why.mjs');
 const doc=read(root+'test/'+item.id+'.json');
 assert.equal(doc.key,item.key);
 assert.equal(doc.id,item.id);
 assert.equal(cases.length,3);
 const before=generate(lib,structuredClone(item.project.input));
 assert.deepEqual(roomLight(before,item.house.plan),doc.light);
 const w=before.walls[doc.wall];
 const box=[40+Math.ceil(w.length*40),
  40+Math.ceil(40*Math.max(...w.top.map(t=>t[1]),before.c.level*before.c.floors+before.c.rise))];
 const frame={item,before,doc,box,images:{},checks:[]};
 const rows=doc.jobs.map(task=>{
  const {job,actions,base}=task;
  const {methods}=cases.find(x=>x.job===job);
  assert.deepEqual(actions.map(a=>[a.code,a.scale]),codes[job].flatMap(id=>[[id,1],[id,.75]]));
  assert.deepEqual(methods.direct.attempts,[0]);
  assert.deepEqual(methods.rule.attempts,[1]);
  assert.deepEqual(methods.rule2.attempts,actions.length===2?[1,0]:[1,3]);
  assert.equal(methods.net.attempts[0],methods.net2.attempts[0]);
  const variants={},row={id:item.id,job};
  const tries=actions.map(({code,scale,result:r})=>({code,scale,ok:r.ok,
   reason:r.ok?'Оформлено окон '+r.covered+' из '+r.total:why(before,doc.wall,code,scale,r.reason)}));
  for(const [name,n] of Object.entries({...budgets,oracle:actions.length})){
   const pick=methods[name];
   assert.equal(pick.attempts.length,n);
   verifyChoice(task,pick);
   const v=variants[pick.idx]??=render(frame,task,pick.idx);
   const attempts=pick.attempts.map(i=>tries[i]);
   let reason='';
   if(base.s===100)reason='Вся просьба уже выполнена в исходнике.';
   else if(pick.idx<0&&attempts.length){
    const why=[...new Set(attempts.map(t=>t.reason))].join('. ');
    reason='Оставлен исходник. '+why+'.';
   }else if(pick.idx>=0)reason=v.s===100?'Оформлены все окна на стене входа.':'Оформлена только часть окон.';
   row[name]={...v,reason,attempts};
  }
  return row;
 });
 return {id:item.id,images:frame.images,checks:frame.checks,cases:rows};
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [part='0',count='1']=process.argv.slice(2);
 const {cases}=read(root+'test.json');
 assert.equal(cases.length,144);
 mkdirSync(root+'audit',{recursive:true});
 for(const [i,item] of batch('test').entries()){
  if(i%+count!==+part)continue;
  const data=await audit(item,cases.filter(c=>c.id===item.id));
  save(root+'audit/'+item.id+'.json',data);
  console.log(item.id,Object.keys(data.images).length,data.checks.length);
 }
}
