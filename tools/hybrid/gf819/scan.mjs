import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {generate} from '../fresh/synth/core.mjs';
import {lab} from '../fresh/synth/colour.mjs';
import {check31} from '../fresh/synth/check31.mjs';
import {loadHouse} from '../gf5/measure.mjs';
import {createContext,evaluate} from '../gf8/engine.mjs';
import {save} from '../gf82/run.mjs';
import {diagnostics} from '../gf85/quality.mjs';
import {dataset,lib,read,evaluate as baseline} from '../gf88/scan.mjs';
import {reserve} from '../gf89/scan.mjs';
import {decorFlags} from '../gf811/decor.mjs';
import {series} from '../gf813/render.mjs';
import {items,selectFresh} from '../gf815/scan.mjs';
import {fresh} from '../gf816/scan.mjs';
import {homes} from '../gf817/control.mjs';
import {confirmHomes,dir} from '../gf817/confirm.mjs';
import {facts,makeProject,verifyZones} from './surface.mjs';

export const root='outputs/gf819/';
export const themes={plaster:[3,4],brick:[7,33],wood:[17,20]};
const jobs=Object.keys(themes);
const threshold=.25;
const eps=1e-8;

function loadBatch(folder){
 return Array.from({length:48},(_,i)=>{
  const id='h'+String(i+1).padStart(2,'0');
  const house=loadHouse({id,dir:folder+'series/source/houses/'+id});
  const key=JSON.stringify(house.plan.pts.map(pt=>pt.map(x=>+x.toFixed(6))));
  return {id:'581-'+id,key,house,project:house.project};
 });
}

export function panel(split){
 if(split==='train')return homes('test');
 if(split==='diag')return confirmHomes();
 assert.equal(split,'test');
 const previous=[dataset(true),reserve(),series(501),series(511),loadBatch('outputs/gf814/'),
  items('test'),fresh(),homes('test'),loadBatch(dir),loadBatch('outputs/gf818/')].flat();
 return selectFresh(loadBatch(root),new Set(previous.map(d=>d.key)));
}

export function options(c){
 const reduce=c.finish==='base'&&!c.bands?.length;
 return (reduce?[false,true]:[false]).flatMap(b=>jobs.flatMap(material=>
  themes[material].map(theme=>({material,theme,reduce:b}))));
}

export function score(job,f){
 const [l,a,b]=lab(f.main),t=lab(f.trim)[0];
 const tone={plaster:l>=.75,brick:a>=.07&&b>0,wood:b>=.07&&l>=.50&&l<=.75};
 const match=job===f.material&&tone[job],measured=f.contrast!==null;
 const share=match?f.mainShare:0,trim=job==='plaster'?t<=.45:t>=.8;
 const contrast=measured&&f.contrast>=threshold-eps;
 const s=70*Math.min(1,2*share)+15*(Number(measured&&trim)+Number(contrast));
 const issues=[];
 if(!match)issues.push('Нужны другой материал или оттенок');
 else if(share<.5)issues.push(share?'Основное покрытие занимает меньше половины стены':'Покрытие скрыто');
 if(!measured)issues.push('Нет примыкания к окнам для проверки');
 else{
  if(!trim)issues.push('Светлота рам не соответствует просьбе');
  if(!contrast)issues.push('Слабый контраст рам и отделки');
 }
 return {s,share,reason:issues.join('. ')};
}

export function grade(old,next){
 assert.equal(old.length,next.length);
 const lost=next.flatMap((v,i)=>v===false&&old[i]!==false?[i]:[]);
 return lost.length?'Новое замечание по рекомендации '+lost.map(i=>i+1).join(', '):'';
}
function quality(h,base){
 // Geometry is immutable. Belt material and extent were independently checked in verifyZones.
 const flags=base.flags.slice(0,6);
 const z=h.c.finish==='entry'&&h.metrics.finishes.zones.find(z=>z.role==='accent'&&
  h.walls[z.wall].openings.some(o=>o.kind==='entry'&&o.u>=z.from&&o.u<=z.to));
 flags[5]=!z||z.main.delta>=.1-1e-6;
 const q=diagnostics(flags.map(pass=>({pass})),h);
 return {a:q.a,flags:q.rules.map(r=>r.pass)};
}
const describe=(f,quality,hash)=>({f,...quality,hash,
 scores:Object.fromEntries(jobs.map(j=>[j,score(j,f)]))});

function verifyFixed(before,h,ctx,signals){
 check31(h,before);
 assert.deepEqual(h.walls,before.walls);
 assert.deepEqual(h.planes,before.planes);
 assert.deepEqual(decorFlags(before,h),[]);
 const geometry=x=>x.decor.parts.map(({color,...rest})=>rest);
 assert.deepEqual(geometry(h),geometry(before));
 for(const k of ['living','privateRays','checks','outlets','gardenHash','applied'])
  assert.deepEqual(signals[k],ctx.base.signals[k],k);
}

export function trial(state,option){
 const {ctx,before,base}=state;
 const p=makeProject(ctx.project,option,before);
 const result=evaluate(ctx,p,['theme','material','finish']);
 if(!result.ok)return {ok:false,reason:result.reason};
 const h=generate(lib,structuredClone(p.input));
 verifyFixed(before,h,ctx,result.signals);
 verifyZones(before,h,option);
 const q=quality(h,base);
 const reason=grade(base.flags,q.flags);
 if(reason)return {ok:false,reason};
 return {ok:true,...describe(facts(h),q,result.hash)};
}

export function start(item){
 const ctx=createContext(lib,item.house);
 const before=generate(lib,structuredClone(ctx.project.input));
 const b=baseline(ctx,ctx.project);
 assert(b.ok&&b.hash===ctx.base.hash);
 assert.deepEqual(quality(before,b).flags,b.flags);
 const base=describe(facts(before),{a:b.a,flags:b.flags},b.hash);
 return {ctx,before,base};
}

const dist=(u,v)=>Math.hypot(...u.map((x,i)=>x-v[i]));
const oneHot=key=>jobs.map(k=>Number(k===key));
function preview(state,opt){
 const {before:h,base:{f}}=state;
 const c=h.c, palette=lib.themes[opt.theme].colors;
 const main=lab(palette.main),accent=lab(palette.accent),trim=lab(palette.trim);
 const share=opt.reduce?1-.6/(c.floors*c.level):f.mainShare;
 const estimate=dist(main,trim)*share+dist(accent,trim)*(1-share);
 const edits=Number(opt.material!==c.material)+Number(opt.theme!==c.theme)+2*Number(opt.reduce);
 const x=[...oneHot(opt.material),...main,...accent,...trim,Number(opt.reduce),share,
  dist(main,trim),dist(accent,trim),estimate,f.mainShare,f.windowCount/10,
  c.floors/2,Number(c.finish==='base'),Number(c.finish==='entry'),edits/4];
 return {x,edits,estimate,share};
}
export function measure(item){
 const state=start(item);
 const actions=options(item.project.input).map(opt=>({
  ...opt,...preview(state,opt),result:trial(state,opt)
 }));
 return {id:item.id,key:item.key,base:state.base,belt:item.project.input.finish==='base',actions};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [split,part='0',total='1']=process.argv.slice(2);
 mkdirSync(root+split,{recursive:true});
 for(const [i,item] of panel(split).entries()){
  if(i%+total!==+part)continue;
  const path=root+split+'/'+item.id+'.json';
  if(existsSync(path)){assert.equal(read(path).key,item.key);continue}
  const doc=measure(item);
  save(path,doc);
  console.log(item.id,doc.actions.length);
 }
}
