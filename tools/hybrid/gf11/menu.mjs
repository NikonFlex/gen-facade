import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {isDeepStrictEqual} from 'node:util';
import {generate} from '../fresh/synth/core.mjs';
import {catalogue,checkGrid} from '../fresh/arch37/catalogue.mjs';
import {findRoom,roundMeters} from '../gf5/geometry.mjs';
import {isRefusalError} from '../gf6/engine.mjs';
import {read} from '../gf88/scan.mjs';
import {blank,draw,LIMIT} from '../gf10/layout.mjs';

const win=o=>o.kind==='window';
const occupied=new Set(['living','bedroom','kitchen']);
const rank=item=>createHash('sha256').update('gf11/782/'+item.id).digest('hex');
const eps=1e-7;
const floor=(o,input)=>1+Math.floor((o.b+eps)/input.level);
const zone=(input,w,o)=>findRoom(input.rooms,input.level,w,o);

export function panels(){
 const past=Object.values(read('outputs/gf10/panel.json')).flat();
 const ids=new Set(past.map(p=>p.id));
 const sample=prefix=>read(prefix+'test.json').filter(p=>!ids.has(p.id))
  .sort((a,b)=>rank(a).localeCompare(rank(b))).slice(0,48);
 const main=sample('outputs/gf91/');
 const repeat=sample('outputs/gf91/confirm/outputs/gf91/');
 assert.equal(main.length+repeat.length,96);
 const all=[...read('outputs/gf91/train.json'),...past.filter(p=>!p.id.startsWith('gf')),...main,...repeat];
 for(const k of ['id','key'])assert.equal(new Set(all.map(p=>p[k])).size,all.length);
 return {main,repeat};
}

export function sceneFor(source,plan){
 const {input,doors}=blank(source);
 // Only the evaluator sees the specified surface and decoration.
 const {material,theme,colors,decor}=source;
 Object.assign(input,{material,theme,colors:colors??{},decor});
 assert.deepEqual(input.rooms,plan.zones);
 return {input,doors,plan};
}

function skeletons(lib,{input,doors}){
 const order=input.roof==='gable'?'gable':'entry';
 const options=[input,...['balanced','quiet','open'].flatMap(composition=>
  ['regular','paired'].map(rhythm=>({...input,composition,rhythm,order})))];
 const seeds=new Map();
 for(const [index,c] of options.entries()){
  try{
   const fixed=catalogue(generate(lib,structuredClone(c)));
   if(!isDeepStrictEqual(fixed.map(row=>row.filter(o=>!win(o))),doors))continue;
   const key=JSON.stringify(fixed);
   if(!seeds.has(key))seeds.set(key,{fixed,index,tag:'seed'});
  }catch(error){
   if(!isRefusalError(error))throw error;
  }
 }
 return [...seeds.values()];
}

function fits(input,w,row){
 for(const a of row.filter(win)){
  const z=zone(input,w,a);
  if(a.u-a.width/2<z.from+.15-eps||a.u+a.width/2>z.to-.15+eps)return false;
  for(const b of row)if(b!==a&&floor(a,input)===floor(b,input)){
   if(Math.abs(a.u-b.u)<(a.width+b.width)/2+.45-eps)return false;
  }
 }
 return true;
}

function add(out,input,candidate,w){
 try{
  checkGrid(candidate.fixed);
  if(fits(input,w,candidate.fixed[w]))out.push(candidate);
 }catch(error){
  if(!isRefusalError(error))throw error;
 }
}

function shifts(input,fixed,w){
 const row=fixed[w];
 if(!row.some(o=>win(o)&&occupied.has(zone(input,w,o).use)))return [];
 const out=[];
 for(const dx of [-.4,.4]){
  const next=structuredClone(fixed);
  for(const o of next[w].filter(win))o.u=roundMeters(o.u+dx);
  try{
   if(next[w].some((o,i)=>win(o)&&zone(input,w,o).id!==zone(input,w,row[i]).id))continue;
   add(out,input,{fixed:next,tag:'shift',w,dx},w);
  }catch(error){
   if(!isRefusalError(error))throw error;
  }
 }
 return out;
}

function counts(input,fixed,entries){
 const out=[];
 for(const {o,i,w,z} of entries){
  if(!occupied.has(z.use))continue;
  if(entries.some(p=>p.o!==o&&p.z.id===z.id)){
   const next=structuredClone(fixed);
   next[w].splice(i,1);
   add(out,input,{fixed:next,tag:'remove',w},w);
  }
  const span=o.width+.6;
  if(2*o.width+.9>z.to-z.from+eps)continue;
  const left=Math.round(((z.from+z.to-span-o.width)/2)*20)/20+o.width/2;
  const next=structuredClone(fixed);
  next[w].splice(i,1,...[left,left+span].map(u=>({...o,u:roundMeters(u)})));
  add(out,input,{fixed:next,tag:'split',w},w);
 }
 return out;
}

function weave(lists){
 const out=[];
 for(let i=0;i<Math.max(0,...lists.map(a=>a.length));i++){
  for(const a of lists)if(a[i])out.push(a[i]);
 }
 return out;
}

export function variants(input,fixed){
 try{ return derive(input,fixed); }
 catch(error){
  if(error.message==="Нарушена граница комнаты")return [];
  throw error;
 }
}

function derive(input,fixed){
 const entries=fixed.flatMap((row,w)=>row.flatMap((o,i)=>
  win(o)?[{o,w,i,z:zone(input,w,o)}]:[]));
 const moved=weave(fixed.map((_,w)=>shifts(input,fixed,w)));
 const divided=counts(input,fixed,entries);
 return weave([divided.filter(o=>o.tag==='split'),moved,divided.filter(o=>o.tag==='remove')]);
}

export function menus(lib,clean){
 assert.equal(clean.input.fixed,null);
 const seeds=skeletons(lib,clean);
 const shifted=seeds.map(s=>variants(clean.input,s.fixed).map(o=>({...o,index:s.index})));
 const unique=new Map();
 for(const candidate of [...seeds,...weave(shifted)]){
  const key=JSON.stringify(candidate.fixed);
  if(!unique.has(key))unique.set(key,candidate);
  if(unique.size===LIMIT)break;
 }
 const control=draw(lib,clean).map(({fixed,index,profile})=>({fixed,index,profile,tag:'size'}));
 return {control,design:[...unique.values()]};
}
