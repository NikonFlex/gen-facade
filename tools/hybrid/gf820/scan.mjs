import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {generate} from '../fresh/synth/core.mjs';
import {check31} from '../fresh/synth/check31.mjs';
import {loadHouse} from '../gf5/measure.mjs';
import {isRefusalError} from '../gf6/engine.mjs';
import {evaluate} from '../gf8/engine.mjs';
import {save} from '../gf82/run.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {topology} from '../gf815/scan.mjs';
import {structure} from '../gf817/confirm.mjs';
import {panel,start} from '../gf819/scan.mjs';
import {roomLight} from './light.mjs';

export const root='outputs/gf820/';
const menu={flowers:[54],shutters:[45,47],caps:[39,40]};
const eps=1e-6;
export function batch(split){
 if(split==='train')return panel(split);
 assert.equal(split,'test');
 const seen=new Set(['train','diag','test'].flatMap(s=>panel(s).map(x=>x.key)));
 return Array.from({length:48},(_,i)=>{
  const id='h'+String(i+1).padStart(2,'0');
  const house=loadHouse({id,dir:root+'series/source/houses/'+id});
  const key=JSON.stringify(house.plan.pts.map(pt=>pt.map(x=>+x.toFixed(6))));
  assert(!seen.has(key),'Повтор контура '+id);
  seen.add(key);
  return {id:'591-'+id,key,house,project:house.project};
 });
}
export function attach(base,{code,scale},wall){
 const p=structuredClone(base),d=p.input.decor;
 assert(!d.forbid?.includes(code));
 if(!d.items.includes(code))d.items.push(code);
 d.overrides={...d.overrides,[code]:{...d.overrides?.[code],wall,scale}};
 return p;
}
export function composition({nodes,edges},selected){
 for(const [key,why] of [['mirror','Нарушена симметрия пары'],['axis','Разрыв вертикальной оси'],['neighbour','Пропуск в ряду окон']])
  for(const [i,j] of edges[key])
   if(selected.includes(nodes[i].index)!==selected.includes(nodes[j].index))return why;
 return '';
}

const bounds=p=>{
 const x=p.points.map(v=>v[0]),y=p.points.map(v=>v[1]);
 return [Math.min(...x),Math.max(...x),Math.min(...y),Math.max(...y)];
};
// Union of projected rectangles. Counts occlusion conservatively even on top of existing trim.
export function projection(parts){
 const boxes=parts.map(bounds);
 const xs=[...new Set(boxes.flatMap(([l,r])=>[l,r]))].sort((a,b)=>a-b);
 let area=0;
 for(let i=1;i<xs.length;i++){
  const ranges=boxes.filter(([l,r])=>l<xs[i]&&r>xs[i-1]).sort((a,b)=>a[2]-b[2]);
  let top=-Infinity;
  for(const [,,b,t] of ranges){
   area+=Math.max(0,t-Math.max(b,top))*(xs[i]-xs[i-1]);
   top=Math.max(t,top);
  }
 }
 return area;
}
export function lossOf(base,now){
 assert.deepEqual(Object.keys(now).sort(),Object.keys(base).sort());
 let loss=0,room=null;
 for(const [id,b] of Object.entries(base)){
  assert([b,now[id]].every(n=>Number.isFinite(n)&&n>=0));
  const pct=b>0?100*(b-now[id])/b:0;
  if(pct>loss){loss=pct;room=id;}
 }
 return {loss,room};
}
function options(state,job){
 const {nodes,edges,wall,before,base}=state;
 const w=before.walls[wall],d=before.c.decor;
 const widths=nodes.map(n=>n.width);
 const gaps=nodes.map(n=>Math.min(n.u,w.length-n.u)-n.width/2);
 const has=code=>Number(before.decor.parts.some(p=>p.id===code&&p.wall===wall));
 return menu[job].flatMap(code=>[1,.75].map(scale=>{
  const x=[...Object.values(menu).flat().map(i=>Number(code===i)),scale,
   nodes.length/8,w.length/15,Math.min(3,...widths)/3,Math.max(0,...widths)/3,
   Math.min(3,...gaps)/3,edges.axis.length/4,edges.mirror.length/4,
   before.c.floors/2,base.f.mainShare,Number(d.forbid?.includes(code)??false),
   ...[37,38,39,40,42,45,47,54,57].map(has)];
  return {code,scale,x};
 }));
}
export function setup(item){
 const state=start(item),{before,base}=state,wall=base.f.wall;
 const nodes=structure(item.project,before).nodes.filter(n=>n.wall===wall);
 const edges=topology(nodes,before.r.axisTolerance);
 return {...state,wall,nodes,edges,light:roomLight(before,item.house.plan)};
}
function coverage(state,job,h){
 const {nodes,wall,base}=state;
 const selected=nodes.filter(n=>h.decor.parts.some(p=>p.wall===wall&&p.opening===n.index&&menu[job].includes(p.id)));
 const covered=selected.length,total=nodes.length;
 return {covered,total,s:total?100*covered/total:0,a:base.a};
}
const sorted=parts=>parts.map(p=>JSON.stringify(p)).sort();
export function trial(state,job,action){
 const {before,wall,ctx,nodes,base}=state;
 const {code}=action,d=ctx.project.input.decor;
 const fail=(reason,extra={})=>({ok:false,reason,...extra});
 if(!nodes.length)return fail('На стене входа нет окон');
 if(d.forbid?.includes(code))return fail('Эта деталь запрещена в проекте');
 if(d.required?.includes(code)||d.locks?.some(l=>l.id===code))return fail('Правка затрагивает закреплённую деталь');
 if(coverage(state,job,before).covered)return fail('На стене уже есть такой декор. Сохраняем исходную группу');
 if(before.decor.parts.some(p=>p.id===code))return fail('Замена затронет тот же декор на другой стене');
 const p=attach(ctx.project,action,wall);
 let h;
 try{h=generate(lib,structuredClone(p.input));}
 catch(error){if(!isRefusalError(error))throw error;return fail(error.message);}
 const parts=h.decor.parts.filter(t=>t.id===code);
 if(!parts.length)return fail(h.decor.log.find(r=>r.id===code&&r.wall===wall)?.reason||'Деталь не появилась');
 if(JSON.stringify(sorted(h.decor.parts.filter(t=>t.id!==code)))!==JSON.stringify(sorted(before.decor.parts)))
  return fail('Изменились прежние детали');
 assert.deepEqual(h.walls,before.walls);
 assert.deepEqual(h.planes,before.planes);
 assert.deepEqual(h.metrics.finishes,before.metrics.finishes);
 assert.deepEqual(h.decor.rooftop,before.decor.rooftop);
 const selected=[...new Set(parts.map(t=>t.opening))];
 for(const index of selected){
  const n=nodes.find(o=>o.index===index);
  const group=parts.filter(t=>t.opening===index);
  if(!n||group.some(t=>t.wall!==wall))return fail('Деталь вне нужного окна');
  const xs=group.flatMap(t=>t.points.map(([x])=>x));
  if(Math.abs((Math.min(...xs)+Math.max(...xs))/2-n.u)>eps)return fail('Смещение детали с оси окна');
 }
 const why=composition(state,selected);
 if(why)return fail(why,{selected});
 const area=projection(parts)/base.f.area;
 if(area>.25+eps)return fail('Декор перекрывает больше четверти открытой площади по оценке сверху',{area});
 const light=roomLight(h,ctx.house.plan),delta=lossOf(state.light,light);
 if(delta.loss>5+eps)return fail('Потеря света свыше 5% в комнате '+delta.room,{...delta});
 check31(h,before);
 const ev=evaluate(ctx,p,['decor']);
 if(!ev.ok)return fail(ev.reason);
 assert(ev.changed&&ev.signals.svgHash!==ctx.base.signals.svgHash);
 for(const k of ['checks','living','privateRays','outlets','gardenHash'])assert.deepEqual(ev.signals[k],ctx.base.signals[k]);
 return {ok:true,reason:'',...coverage(state,job,h),selected,area,light,...delta,hash:ev.hash};
}
export function measure(item){
 const state=setup(item);
 const jobs=Object.keys(menu).map(job=>{
  const base=coverage(state,job,state.before);
  const actions=options(state,job).map(a=>({...a,result:trial(state,job,a)}));
  return {job,base,actions};
 });
 return {id:item.id,key:item.key,wall:state.wall,light:state.light,flags:state.base.flags,jobs};
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [split,part='0',count='1',limit='48']=process.argv.slice(2);
 const dest=process.env.GF820_DIR||root;
 mkdirSync(dest+split,{recursive:true});
 for(const [i,item] of batch(split).slice(0,+limit).entries()){
  if(i%+count!==+part)continue;
  const path=dest+split+'/'+item.id+'.json';
  if(existsSync(path)){assert.equal(read(path).key,item.key);continue;}
  const doc=measure(item);
  save(path,doc);
  console.log(item.id,doc.jobs.map(j=>j.actions.filter(a=>a.result.ok).length));
 }
}
