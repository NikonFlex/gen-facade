import {isDeepStrictEqual} from 'node:util';
import {mirrorIoU,orderLoss} from '../fresh/synth/composition.mjs';
import {peakOf} from '../fresh/synth/pediment.mjs';
import {recommendations} from '../gf85/quality.mjs';

const eps=1e-7;
const win=o=>o.kind==='window';
const floor=(o,level)=>1+Math.floor((o.b+eps)/level);
const height=o=>o.t-o.b;
const spread=xs=>Math.max(...xs)-Math.min(...xs);
const ids=xs=>xs.flatMap((o,i)=>win(o)?[i]:[]);
const near=(x,y,tol=eps)=>Math.abs(x-y)<=tol+eps;
const sameFormat=(a,b)=>near(a.width,b.width)&&near(height(a),height(b))&&a.panes===b.panes;

// Growing the set to a fixed point also binds a partner on another storey.
export function groups(xs,level,tolerance){
 const pending=new Set(ids(xs)),out=[];
 for(const start of pending){
  const found=new Set([start]);
  pending.delete(start);
  for(const i of found)for(const j of pending){
   const a=xs[i],b=xs[j];
   if(near(a.u,b.u,tolerance)||floor(a,level)===floor(b,level)&&sameFormat(a,b)){
    found.add(j);
    pending.delete(j);
   }
  }
  out.push([...found].sort((a,b)=>a-b));
 }
 return out;
}

export function compareWall(before,after,wall,{level,floors,tolerance}){
 const issues=[];
 if(before.length!==after.length||before.some((o,i)=>{
  const p=after[i];
  return !win(o)?!isDeepStrictEqual(o,p):!win(p)||floor(o,level)!==floor(p,level)||
    o.panes!==p.panes||![p.u,p.b,p.t,p.width].every(Number.isFinite)||p.width<=0||height(p)<=0;
 }))return [{rule:'состав проёмов'}];
 const keys=ids(before);
 if(!keys.length)return [];
 const axes=[['центр',wall.length/2],['вход',before.find(o=>o.kind==='entry')?.u],
  ['фронтон',peakOf(wall)]].filter(([,v])=>Number.isFinite(v));
 function worse(rule,old,value,context={}){
  if(value>old+eps)issues.push({rule,before:old,after:value,...context});
 }
 function mirrors(js,context){
  const a=js.map(j=>before[j]),b=js.map(j=>after[j]);
  for(const [axis,u] of axes){
   const old=mirrorIoU(a,u),value=mirrorIoU(b,u);
   if(value<old-eps)issues.push({rule:'симметрия',axis,before:old,after:value,...context});
  }
 }
 mirrors(keys,{});
 const [lo,hi]=recommendations[2][2];
 function deviation(xs){
  const ratio=keys.reduce((s,j)=>s+height(xs[j])*xs[j].width,0)/(wall.length*floors*level);
  return Math.max(0,lo-ratio,ratio-hi);
 }
 worse('остекление',deviation(before),deviation(after));
 for(const [f,js] of Object.entries(Object.groupBy(keys,j=>floor(before[j],level)))){
  js.sort((i,j)=>before[i].u-before[j].u);
  const scope={floor:+f};
  mirrors(js,scope);
  function rhythm(xs){
   const steps=[],gaps=[];
   for(let k=1;k<js.length;k++){
    const a=xs[js[k-1]],b=xs[js[k]];
    steps.push(b.u-a.u);
    gaps.push(b.u-a.u-(a.width+b.width)/2);
   }
   if(steps.some(x=>x<=0))return [Infinity,Infinity];
   return [spread(steps)*steps.length/(xs[js.at(-1)].u-xs[js[0]].u),spread(gaps)];
  }
  if(js.length>=3){
   const old=rhythm(before),value=rhythm(after);
   worse('шаг осей',old[0],value[0],scope);
   worse('простенки',old[1],value[1],scope);
  }
  for(const i of js){
   const a=before[i],b=after[i];
   for(const [axis,u] of axes){
    if(near(a.u,u,tolerance))worse('центровка',Math.abs(a.u-u),Math.abs(b.u-u),{...scope,axis,opening:i+1});
   }
   for(const j of keys.filter(j=>j>i)){
    const c=before[j],d=after[j];
    const pair={...scope,openings:[i+1,j+1]};
    if(floor(a,level)!==floor(c,level)){
     if(!near(a.u,c.u,tolerance))continue;
     worse('вертикаль',Math.abs(a.u-c.u),Math.abs(b.u-d.u),pair);
    }else{
     if((a.u-c.u)*(b.u-d.u)<=0)issues.push({rule:'порядок окон',...pair});
     for(const [axis,u] of axes){
      const offset=Math.abs((a.u+c.u)/2-u);
      if(offset<=tolerance+eps&&sameFormat(a,c))
       worse('зеркальная пара',offset,Math.abs((b.u+d.u)/2-u),{...pair,axis});
     }
     worse('верх',Math.abs(a.t-c.t),Math.abs(b.t-d.t),pair);
     worse('низ',Math.abs(a.b-c.b),Math.abs(b.b-d.b),pair);
    }
    if(near(a.width,c.width))worse('ширина',0,Math.abs(b.width-d.width),pair);
    if(near(height(a),height(c)))worse('высота',0,Math.abs(height(b)-height(d)),pair);
   }
  }
 }
 return issues;
}

export function compareHouse(h,fixed){
 if(fixed.length!==h.walls.length)throw Error('Неверное число стен');
 const issues=h.walls.flatMap((w,i)=>compareWall(w.openings,fixed[i],w,{
  level:h.c.level,floors:h.c.floors,tolerance:h.r.axisTolerance
 }).map(v=>({wall:i+1,...v})));
 if(!issues.length){
  const before=orderLoss(h),after=orderLoss({...h,walls:h.walls.map((w,i)=>({...w,openings:fixed[i]}))});
  if(after>before+eps)issues.push({rule:'композиция главного фасада',wall:1,before,after});
 }
 return issues;
}
