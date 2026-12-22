import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {generate} from '../fresh/synth/core.mjs';
import {check31} from '../fresh/synth/check31.mjs';
import {lab} from '../fresh/synth/colour.mjs';
import {ACTIONS} from '../gf8/actions.mjs';
import {save} from '../gf82/run.mjs';
import {read,lib} from '../gf88/scan.mjs';
import {raster} from '../gf815/eyes.mjs';
import {panel,root,score,options} from './scan.mjs';
import {facts,makeProject,verifyZones} from './surface.mjs';

const names={...Object.fromEntries(ACTIONS.filter(a=>a.family==='material')
 .map(a=>[a.value,a.label.split(': ')[1]])),panel_grid:'Панели с сеткой',cassette:'Кассеты',
 blockhouse:'Блок-хаус',log:'Бревно',profiled_sheet:'Профлист',
 siding_dutch:'Голландский сайдинг',siding_wide:'Широкий сайдинг'};
const text={plaster:'Светлая штукатурка и тёмные рамы',brick:'Красный кирпич и светлые рамы',
 wood:'Дерево тёплого оттенка и светлые рамы'};
const displayed=['base','direct','rule','net','oracle'];

export function minimum(h,wall){
 const f=h.metrics.finishes.walls[wall];
 const colors=[h.colors.main,...f.zones.map(z=>z.color)];
 const trim=lab(h.colors.trim);
 const distance=colors.map(c=>Math.hypot(...lab(c).map((v,i)=>v-trim[i])));
 const values=[];
 for(const [i,o] of h.walls[wall].openings.entries()){
  if(o.kind!=='window')continue;
  const {main,parts}=f.visible.borders[i];
  const weights=[main,...parts],sum=weights.reduce((a,b)=>a+b,0);
  if(sum>0)values.push(weights.reduce((a,b,j)=>a+b*distance[j],0)/sum);
 }
 return values.length?Math.min(...values):null;
}

export function checkPick(doc,{job,allowed},pick){
 const {attempts,idx}=pick;
 assert.equal(attempts.length,new Set(attempts).size);
 let best={idx:-1,a:doc.base.a,s:doc.base.scores[job].s,reduce:false,edits:0};
 for(const i of attempts){
  const x=doc.actions[i],r=x.result;
  assert(allowed||!x.reduce);
  if(!r.ok)continue;
  const s=r.scores[job].s;
  if(s<best.s||s===best.s&&r.a<best.a)continue;
  if(s===best.s&&r.a===best.a){
   if(x.reduce&&!best.reduce)continue;
   if(x.reduce===best.reduce&&x.edits>=best.edits)continue;
  }
  best={idx:i,s,a:r.a,reduce:x.reduce,edits:x.edits};
 }
 assert.equal(idx,best.idx);
 for(const key of ['s','a','reduce'])assert.equal(pick[key],best[key]);
}

function build(frame,idx){
 const {doc,before,item}=frame;
 const opt=doc.actions[idx],r=opt?opt.result:doc.base;
 const p=opt?makeProject(item.project,opt,before):item.project;
 const h=generate(lib,structuredClone(p.input));
 if(opt)verifyZones(before,h,opt);
 check31(h,before);
 assert.deepEqual(h.walls,before.walls);
 assert.deepEqual(facts(h),r.f);
 for(const j of Object.keys(text))assert.deepEqual(score(j,r.f),r.scores[j]);
 const wall=r.f.wall,box=frame.box;
 const png=raster(h,wall,box);
 const pattern=!!h.material.svg&&h.c.texture!==false;
 const texture=pattern&&png!==raster({...h,material:{...h.material,svg:''}},wall,box);
 const image=item.id+'-'+idx;
 frame.images[image]=png;
 return {image,theme:lib.themes[h.c.theme].name,material:names[h.c.material],
  contrast:r.f.contrast,minimum:minimum(h,wall),texture,materialId:h.c.material};
}
function variant(frame,c,name){
 const pick=c.methods[name],i=pick.idx;
 const {scores}=i<0?frame.doc.base:frame.doc.actions[i].result;
 const {share,reason}=scores[c.job];
 const v=frame.variants[i]??=build(frame,i);
 const notes=[];
 if(reason)notes.push(reason);
 if(i===-1&&pick.attempts.length===1){
  const attempt=frame.doc.actions[pick.attempts[0]].result;
  notes.push(attempt.ok?'Оставлен исходник по итогам сравнения':'Отказ. '+attempt.reason);
 }
 if(v.minimum!==null&&v.minimum<.25&&v.contrast>=.25)
  notes.push('У отдельного окна контраст ниже 0,25');
 if(pick.s===100&&!v.texture&&c.job!=='plaster')notes.push('Фактура не видна на чертеже');
 return {...v,s:pick.s,a:pick.a,reduce:pick.reduce,share,reason:notes.join('. ')};
}

function review(frame,c){
 const permitted=frame.doc.actions.flatMap((x,i)=>c.allowed||!x.reduce?[i]:[]);
 assert.deepEqual(c.methods.oracle.attempts,permitted);
 for(const [name,n] of Object.entries({base:0,direct:1,rule:1,net:1,rule2:2,net2:2}))
  assert.equal(c.methods[name].attempts.length,n);
 for(const pick of Object.values(c.methods)){
  checkPick(frame.doc,c,pick);
  if(pick.idx>=0)frame.variants[pick.idx]??=build(frame,pick.idx);
 }
 const row={id:c.id,job:c.job,allowed:c.allowed,text:text[c.job]+'. Основное покрытие — от 50% входной стены.'};
 for(const name of displayed)row[name]=variant(frame,c,name);
 return row;
}
function auditHouse(item,cases){
 const doc=read(root+'test/'+item.id+'.json');
 assert.equal(doc.key,item.key);
 assert.equal(doc.id,item.id);
 assert.equal(cases.length,6);
 assert.deepEqual(doc.actions.map(({theme,material,reduce})=>({theme,material,reduce})),options(item.project.input));
 const before=generate(lib,structuredClone(item.project.input));
 const w=before.walls[doc.base.f.wall];
 const box=[40+Math.ceil(w.length*40),40+Math.ceil(40*Math.max(...w.top.map(p=>p[1]),before.c.level*before.c.floors+before.c.rise))];
 const frame={item,before,box,doc,variants:{},images:{}};
 const rows=cases.map(c=>review(frame,c));
 return {cases:rows,images:frame.images};
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [part='0',total='1']=process.argv.slice(2);
 const report=read(root+'test.json'),batch=panel('test');
 assert.equal(report.cases.length,batch.length*6);
 mkdirSync(root+'audit',{recursive:true});
 if(part==='join'){
  const files=batch.map(item=>read(root+'audit/'+item.id+'.json'));
  save(root+'gallery.json',{stats:report.stats,cases:files.flatMap(f=>f.cases),
   images:Object.assign({},...files.map(f=>f.images))});
 }else for(const [i,item] of batch.entries())if(i%+total===+part){
  const data=auditHouse(item,report.cases.filter(c=>c.id===item.id));
  save(root+'audit/'+item.id+'.json',data);
  console.log(item.id,Object.keys(data.images).length);
 }
}
