import {isDeepStrictEqual} from 'node:util';
import {generate} from '../fresh/synth/core.mjs';
import {orderLoss} from '../fresh/synth/composition.mjs';
import {findRoom,roundMeters} from '../gf5/geometry.mjs';
import {lib,preview,proposals} from '../gf88/scan.mjs';
import {coordinates} from '../gf89/detail.mjs';
import {candidates} from '../gf810/search.mjs';
import {screen} from '../gf810/menu.mjs';

const eps=1e-7;
const format=o=>[o.width,roundMeters(o.t-o.b)].join('/');
const win=o=>o.kind==='window';
export function otherRooms(base,p){
 const {rooms,level,fixed}=base.input;
 const ids=new Set();
 fixed.forEach((xs,i)=>xs.forEach((o,j)=>{
  if(!win(o)||isDeepStrictEqual(o,p.input.fixed[i][j]))return;
  const r=findRoom(rooms,level,i,o);
  if(r.use!=='living')ids.add(r.id);
 }));
 return [...ids].sort();
}

// A changed catalogue type follows the same top line across walls. A higher
// neighbour must follow if leaving it alone would increase the original gap.
export function linked(base,proposal,widen){
 const p=structuredClone(proposal),{fixed,level}=base.input;
 const all=fixed.flatMap((xs,i)=>xs.flatMap((o,j)=>win(o)?[{o,i,v:p.input.fixed[i][j]}]:[]));
 const up=Math.max(...all.map(({o,v})=>roundMeters(v.t-o.t)));
 const dw=Math.max(...all.map(({o,v})=>roundMeters(v.width-o.width)));
 const active=new Set(all.filter(({o,v})=>v.t>o.t+eps||v.width>o.width+eps));
 for(const {o,i} of active)for(const e of all){
  if(format(o)===format(e.o)||i===e.i&&Math.floor(o.b/level)===Math.floor(e.o.b/level)&&
   (e.o.t<=o.t+eps||Math.abs(e.o.t-o.t)<up/2-eps||widen))active.add(e);
 }
 for(const {v,o} of active){
  v.t=roundMeters(o.t+up);
  if(widen)v.width=roundMeters(o.width+dw);
 }
 return p;
}

export function reviewable(issues,oldOrder,newOrder){
 return issues.length>0&&newOrder<=oldOrder+eps&&issues.every(x=>
  x.rule==='симметрия'&&x.before<1-eps&&x.before>x.after&&x.after>eps);
}

export function menu(item){
 const {project:base,widths}=item;
 const h=generate(lib,structuredClone(base.input));
 const options=new Map(),seen=new Set(),rejected={};
 function offer(code,p,dw,up){
  const key=JSON.stringify(p.input.fixed);
  if(seen.has(key))return;
  seen.add(key);
  const issues=screen(h,p);
  if(issues.length){
   const onlyMirror=issues.every(v=>v.rule==='симметрия');
   const after=onlyMirror?{...h,walls:h.walls.map((w,i)=>({...w,openings:p.input.fixed[i]}))}:null;
   if(!after||!reviewable(issues,orderLoss(h),orderLoss(after))){
    for(const rule of new Set(issues.map(x=>x.rule)))rejected[rule]=(rejected[rule]??0)+1;
    return;
   }
  }
  const outside=otherRooms(base,p);
  const modes=[];
  if(!issues.length){
   if(code<100)modes.push('prior');
   if(!outside.length)modes.push('living');
   modes.push('linked');
  }
  modes.push('review');
  const x={...preview(base,p,widths,code),coords:coordinates(p)};
  if(code>=100)Object.assign(x,{dw:roundMeters(100*dw),up:roundMeters(100*up)});
  options.set(code,{code,x,project:p,outside,modes,issues});
 }
 const prior=proposals(base,widths);
 for(const [code,p] of prior)offer(code,p);
 let index=100;
 for(const {project,dw,up} of candidates(base,h.r.axisTolerance)){
  offer(index++,project,dw,up);
  if(up)offer(index++,linked(base,project,false),dw,up);
  if(dw)offer(index++,linked(base,project,true),dw,up);
 }
 return {options,rejected};
}
