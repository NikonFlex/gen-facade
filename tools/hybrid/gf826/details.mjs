import {root,panel,projectFor} from './run.mjs';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const {diffDecorParts,TARGET_REASON}=await import('../gf823/details.mjs');
const {generate}=await import('../fresh/synth/core.mjs');
const {measureFacade}=await import('../fresh/arch35/facade.mjs');
const {lib,read}=await import('../gf88/scan.mjs');
const {save}=await import('../gf82/run.mjs');
const labels={corner:'Углы',pier:'Простенки',aspect:'Пропорции проёмов'};

export function diagnose(before,after,reason,measure=measureFacade){
 if(reason===TARGET_REASON){
  const {lost,added}=diffDecorParts(before.decor,after.decor);
  assert(lost.length||added.length);
  return {lost,added};
 }
 if(reason.split('; ').includes('геометрия')){
  const a=measure(before),b=measure(after);
  const violations=([pass,total])=>total-pass;
  const geometry=Object.keys(labels).filter(k=>violations(b[k])>violations(a[k])).map(k=>labels[k]);
  assert(geometry.length);
  return {geometry};
 }
 return {};
}

const build=p=>generate(lib,structuredClone(p.input));
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const details={};
 for(const item of [...panel(true).filter(t=>t.id.startsWith('611-')),...panel(false)]){
  const dir=item.id.startsWith('611-')?'train/':'test/';
  const doc=read(root+dir+item.id+'.json');
  assert.equal(item.key,doc.key);
  let base;
  details[item.id]=doc.rows.map((r,index)=>{
   const {reason}=r;
   if(reason!==TARGET_REASON&&!reason.includes('геометрия'))return {index,reason};
   base??=build(item.project);
   const next=build(projectFor(item.project,r));
   return {index,reason,...diagnose(base,next,reason)};
  });
 }
 save(root+'details.json',details);
}
