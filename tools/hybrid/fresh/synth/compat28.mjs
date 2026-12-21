import {Constraint,generate} from './core.mjs';
import {frame} from './details.mjs';

const targets=new Set([49,53,62,70,94,97,98,127,140]);
const applied=(h,id)=>h.decor.log.some(r=>r.id===id&&r.status==='applied');
const skipped=(h,id)=>h.decor.log.filter(r=>r.id===id&&r.status==='skip');

// Only follow conflicts reported by this build. A second blocker may be hidden
// behind the first (e.g. 91 and 95), or become active after removing it.
function conflicts(h,rows){
 const ids=new Set();
 for(const {reason} of rows){
  const part=h.decor.parts.find(p=>reason==='Пересечение с '+p.key);
  if(part)ids.add(part.id);
 }
 return [...ids];
}
function entry(h){
 const {fixed,keep}=h.c,openings=h.walls[0].openings;
 const door=openings.find(o=>o.kind==='entry');
 // door21.leaf checks the inset rectangle.
 const width=1.42+2*frame.edge;
 if(!door||door.width>=width)return null;
 const reason='Ширина входа '+door.width+' м, нужно '+width+' м с рамой';
 if(fixed||keep.some(k=>k.wall===0))return {reason:reason+' · проёмы закреплены'};
 const wall={wall:0,openings:openings.map(o=>o===door?{...o,width}:o)};
 return {reason,patch:{keep:[...keep,wall]}};
}
function support(h,id){
 if(id===62)return entry(h);
 if(id===127&&h.c.roof!=='flat')
  return {reason:'Крыша '+h.c.roof+', нужна плоская',patch:{roof:'flat'}};
 if(id===70&&h.c.canopy)return {reason:'Мешает навес над входом',patch:{canopy:false}};
 if(id!==49&&id!==53)return null;
 const windows=h.walls.flatMap(w=>w.openings.map((o,i)=>o.kind==='window'
  ?[h.metrics.details[w.index].items[i].cells.length,o.panes]:null).filter(Boolean));
 if(!windows.length||windows.some(([cells,panes])=>cells===panes))return null;
 return {reason:'Число ячеек не совпадает с числом створок · переплёт '+h.c.grid,patch:{grid:'clear'}};
}
function probe(lib,input,patch){
 try{return generate(lib,{...input,...patch})}
 catch(error){
  if(!(error instanceof Constraint))throw error;
  return {error:error.message};
 }
}
function alternatives(input,h,id,state){
 const {removed,patch}=state,d=input.decor;
 const rows=skipped(h,id),blockers=conflicts(h,rows);
 const free=blockers.filter(b=>d.items.includes(b)&&!d.required?.includes(b)&&!d.locks?.some(l=>l.id===b));
 if(free.length)return free.map(b=>{
  const next=[...removed,b],decor={...d,items:d.items.filter(item=>!next.includes(item))};
  return {patch:{...patch,decor},removed:next,reason:'Пересечение с '+b};
 });
 if(blockers.length)return [{reason:'Закреплена или обязательна деталь '+blockers.join(', ')}];
 if(rows[0]?.reason!=='Нет подходящего места или основания'||Object.keys(patch).length)return [];
 const change=support(h,id);
 return change?[{...change,removed}]:[];
}
function losses(h,next){
 const ids=new Set(h.decor.log.filter(r=>r.status==='applied').map(r=>r.id));
 return [...ids].filter(id=>!applied(next,id));
}
// Breadth first: one support change or one removed request costs one step.
function recommend(lib,input,h,id){
 const skips=skipped(h,id),row={id,skips,reason:skips[0].reason,patch:null,removed:[],lost:[]};
 const queue=[{patch:{},removed:[],reasons:[]}],seen=new Set();
 for(const state of queue){
  const current=state.reasons.length?probe(lib,input,state.patch):h;
  if(current.error){row.error=current.error;continue}
  if(applied(current,id)){
   return {id,skips,reason:state.reasons.join(' · '),patch:structuredClone(state.patch),
    removed:state.removed,lost:losses(h,current)};
  }
  for(const {reason,patch,removed} of alternatives(input,current,id,state)){
   const reasons=[...state.reasons,reason];
   if(!patch){row.reason=reasons.join(' · ');continue}
   const key=JSON.stringify(patch);
   if(seen.has(key))continue;
   seen.add(key);
   queue.push({patch,removed,reasons});
  }
 }
 return row;
}

export function recommend28(lib,input){
 const ids=input.decor?.items?.filter(id=>targets.has(id))??[];
 if(!ids.length)return [];
 const copy=structuredClone(input),h=generate(lib,copy);
 return ids.filter(id=>!applied(h,id)).map(id=>recommend(lib,copy,h,id));
}
