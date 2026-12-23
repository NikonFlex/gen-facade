import './install.mjs';
import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {choose} from './choice.mjs';

const prior=await import('../gf827/run.mjs');
const {generate}=await import('../fresh/synth/core.mjs');
const {lib,read}=await import('../gf88/scan.mjs');
const {save}=await import('../gf82/run.mjs');
export const {panel,projectFor}=prior;
export const root='outputs/gf828/';
const build=p=>generate(lib,structuredClone(p.input));

function site(id,wall,opening){
 if([13,17].includes(id))return [id,wall,null];
 if([45,47,48].includes(id)){
  assert(Number.isInteger(opening)&&opening>=0);
  return [id,wall,opening];
 }
 return null;
}

export function anchors(parts){
 const unique=new Map();
 for(const p of parts){
  const key=site(p.id,p.wall,p.opening);
  if(key)unique.set(key.join(),key);
 }
 return [...unique.values()];
}

export function additions(doc,details,sites){
 assert.equal(details.length,doc.rows.length);
 const old=new Set(sites.map(String));
 return doc.rows.flatMap((row,source)=>{
  const d=details[source];
  assert.equal(d.index,source);
  if(row.ok||!d.added?.some(p=>{
   const key=site(p.code,p.wall-1,p.opening===null?null:p.opening-1);
   return key&&!old.has(String(key));
  }))return [];
  const {ok,reason,...proposal}=row;
  return [{...proposal,source,repair:{walls:[],...row.repair,sites}}];
 });
}

export function measure(item,doc){
 const measured=prior.measure(item,doc);
 if(!doc.rows.some(r=>r.repair?.sites))return measured;
 const original=anchors(build(item.project).decor.parts);
 for(const r of measured.rows){
  if(!r.repair?.sites)continue;
  assert.deepEqual(r.repair.sites,original);
  if(r.ok){
   const parts=build(projectFor(item.project,r)).decor.parts;
   assert.deepEqual(anchors(parts).map(String).sort(),original.map(String).sort());
  }
 }
 return measured;
}

export function run(item,details){
 const doc=read(prior.root+'test/'+item.id+'.json');
 assert.equal(doc.key,item.key);
 assert.equal(doc.id,item.id);
 const rows=additions(doc,details,anchors(build(item.project).decor.parts));
 if(rows.length){
  const more=measure(item,{...doc,rows});
  assert.deepEqual(more.base,doc.base);
  doc.rows.push(...more.rows);
 }
 return {...doc,picks:choose(doc)};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const details=read(prior.root+'details.json');
 mkdirSync(root+'rows',{recursive:true});
 for(const item of panel()){
  const path=root+'rows/'+item.id+'.json';
  assert(!existsSync(path),path);
  const doc=run(item,details[item.id]);
  save(path,doc);
  console.log(item.id,doc.rows.length-details[item.id].length,doc.picks.minimal,doc.picks.quality);
 }
}
