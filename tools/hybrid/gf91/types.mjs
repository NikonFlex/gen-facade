import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {findRoom,roundMeters} from '../gf5/geometry.mjs';
import {isRefusalError} from '../gf6/engine.mjs';
import {screen} from '../gf810/menu.mjs';
import {otherRooms} from '../gf811/menu.mjs';
import {openHouse,row} from '../gf9/data.mjs';
import {checkCandidate} from '../gf9/engine.mjs';
import {catalogue,read,root,write} from './data.mjs';
import {projectFor} from './groups.mjs';
import {sizeKey} from './structure.mjs';

const actions=catalogue('plaster');
const main=actions.filter(a=>a.scope===0);
const secondary=[{dw:0,up:0},...main.map(({dw,up})=>({dw,up}))];
const cap=12;

function nonLiving(input){
 const {fixed,rooms,level}=input;
 const keys=new Set();
 fixed.forEach((xs,w)=>xs.forEach(o=>{
  if(o.kind==='window'&&findRoom(rooms,level,w,o).use!=='living')keys.add(sizeKey(o));
 }));
 assert.equal(keys.size,2);
 return [...keys].sort();
}

function option(state,a,edits){
 const base=state.ctx.project;
 const project=projectFor(state,a);
 let windows=0,delta=0;
 base.input.fixed.forEach((xs,w)=>xs.forEach((o,j)=>{
  if(o.kind!=='window')return;
  const v=project.input.fixed[w][j];
  const edit=edits[sizeKey(o)];
  if(edit){
   v.width=roundMeters(o.width+edit.dw/100);
   v.t=roundMeters(o.t+edit.up/100);
  }
  if(v.width===o.width&&v.t===o.t)return;
  windows++;
  delta+=Math.round(100*(v.width-o.width+v.t-o.t));
 }));
 const rooms=otherRooms(base,project).length;
 return {project,a,edits,rooms,windows,delta};
}

export function typeOptions(state){
 const [first,second]=nonLiving(state.ctx.project.input);
 return main.flatMap(a=>secondary.flatMap(b=>secondary.map(c=>option(state,a,{[first]:b,[second]:c}))));
}

export function orderOf(x,y){
 return x.rooms-y.rooms||x.windows-y.windows||x.delta-y.delta;
}

export function full(state,r){
 return r.ok&&r.finish.plaster===100&&1e3*(r.lux-state.base.lux)/state.base.lux>=100-1e-9;
}

function check(state,item){
 try{
  return row(checkCandidate(state,item.project,item.a));
 }catch(e){
  if(!isRefusalError(e))throw e;
  return {ok:false,reason:e.message};
 }
}

function inspect(item,doc){
 const state=openHouse(item);
 assert.deepEqual(row(state.base),doc.base);
 const prior=new Set(actions.map(a=>JSON.stringify(projectFor(state,a).input)));
 const extra=typeOptions(state).filter(v=>!prior.has(JSON.stringify(v.project.input)));
 const screened=extra.filter(v=>!screen(state.before,v.project).length).sort(orderOf);
 const tested=[];
 let success=false;
 for(const v of screened.slice(0,cap)){
  const {a,edits,rooms,windows,delta}=v;
  const result=check(state,v);
  if(result.ok)assert.equal(rooms,result.outside.length);
  tested.push({a,edits,rooms,windows,delta,result});
  if(full(state,result)){
   success=true;
   break;
  }
 }
 return {id:item.id,novel:extra.length,screened:screened.length,tested,success};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 mkdirSync(root+'types',{recursive:true});
 const records=[];
 for(const item of read('train.json')){
  const doc=read('train/'+item.id+'.json');
  if(doc.outcomes.plaster.some(r=>full(doc,r)))continue;
  const name='types/'+item.id+'.json';
  if(!existsSync(root+name))write(name,inspect(item,doc));
  const result=read(name);
  assert.equal(result.id,item.id);
  console.log(result.id,result.novel,result.screened,result.tested.length,result.success);
  records.push(result);
 }
 assert.equal(records.length,37);
 const sum=fn=>records.reduce((s,r)=>s+fn(r),0);
 console.log(JSON.stringify({houses:records.length,novel:sum(r=>r.novel),
  screened:sum(r=>r.screened),tested:sum(r=>r.tested.length),
  withOptions:sum(r=>+(r.screened>0)),accepted:sum(r=>r.tested.filter(t=>t.result.ok).length),
  successes:records.filter(r=>r.success).map(r=>r.id),
  incomplete:sum(r=>+(!r.success&&r.screened>r.tested.length))}));
}
