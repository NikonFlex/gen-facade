import {minimax} from '../octagon32.mjs';
import {minimumWidth} from '../synth/details.mjs';
import library from '../synth/library.json' with {type:'json'};
import {rules} from './facade.mjs';

const eps=1e-6,maxShift=.5;
const left=o=>o.u-o.width/2,right=o=>o.u+o.width/2;
const window=o=>o.kind==='window';
const floor=(h,o)=>1+Math.floor(o.b/h.c.level);

function room(h,w,zones,o){
 const found=zones.filter(z=>z.wall===w.index&&z.floor===floor(h,o)&&
  left(o)>=z.from-eps&&right(o)<=z.to+eps);
 if(found.length!==1)throw Error('Для настройки нужна однозначная комната окна');
 return found[0];
}

function nodes(h,w,zones){
 return w.openings.map(o=>{
  if(!window(o))return {o,floor:floor(h,o),ideal:o.width,min:o.width};
  const z=room(h,w,zones,o),height=o.t-o.b;
  const {min,max}=rules.window_vertical_ru,edge=rules.window_corner_distance.min;
  const least=Math.max(library.layout.minWidth,minimumWidth(h,o.panes),height/max);
  const ideal=Math.max(least,Math.min(o.width,height/min));
  const lo=Math.max(edge,w.margins[0],z.from+h.r.pier/2);
  const hi=Math.min(w.length-edge,w.length-w.margins[1],z.to-h.r.pier/2);
  return {o,lo,hi,ideal,min:least,floor:floor(h,o)};
 });
}

function constraints(h,items){
 const edges=[];
 for(const [j,b] of items.entries())for(let i=0;i<j;i++){
  const a=items[i];
  if(a.floor!==b.floor&&window(a.o)&&window(b.o)&&Math.abs(a.o.u-b.o.u)<=h.r.axisTolerance){
   edges.push([j,i,-1,0,0]);
  }
 }
 const ids=items.map((_,i)=>i);
 const groups=Map.groupBy(ids,i=>items[i].floor);
 const neighbours=[];
 for(const group of groups.values()){
  group.sort((i,j)=>items[i].o.u-items[j].o.u);
  group.slice(1).forEach((j,k)=>{
   const i=group[k],a=items[i].o,b=items[j].o;
   if(!window(a)&&!window(b))return;
   const entry=a.kind==='entry'||b.kind==='entry';
   const gap=Math.max(h.r.pier,rules.pier_min.min,entry?h.c.entryGap:0);
   neighbours.push({i,j,gap});
  });
 }
 return {edges,neighbours};
}

// Unknowns are displacements. Equal shifts keep the exact signed offset between paired axes.
function solve(items,constraints,widths){
 const lo=[],hi=[],edges=constraints.edges.slice();
 for(const [i,{o,lo:a,hi:b}] of items.entries()){
  lo.push(window(o)?Math.max(-maxShift,a+widths[i]/2-o.u):0);
  hi.push(window(o)?Math.min(maxShift,b-widths[i]/2-o.u):0);
 }
 for(const {i,j,gap} of constraints.neighbours){
  const step=gap+(widths[i]+widths[j])/2;
  edges.push([j,i,-1,step-(items[j].o.u-items[i].o.u),null]);
 }
 const solution=minimax({x:items.map(()=>0),lo,hi,edges});
 if(!solution)return null;
 return items.map(({o},i)=>{
  if(!window(o))return o;
  const d=solution.values[i];
  return {...o,width:widths[i],u:o.u+(Math.abs(d)>1e-9?d:0)};
 });
}

function pressure(items,neighbours){
 const tight=items.map(({o,lo,hi,ideal})=>window(o)&&
  (o.u-ideal/2<lo-eps||o.u+ideal/2>hi+eps));
 for(const {i,j,gap} of neighbours){
  const a=items[i],b=items[j];
  if(b.o.u-a.o.u-(a.ideal+b.ideal)/2<gap-eps)tight[i]=tight[j]=true;
 }
 return tight;
}

function squeeze(items,model,tight){
 // Reduce only conflicting widths, stopping at the first feasible common reduction.
 const trial=amount=>solve(items,model,items.map(({ideal,min},i)=>
  tight[i]?Math.max(min,ideal-amount):ideal));
 let lo=0,hi=Math.max(...items.map(a=>a.ideal-a.min)),best=trial(hi);
 if(!best)return null;
 while(hi-lo>1e-6){
  const mid=(lo+hi)/2,row=trial(mid);
  if(row){hi=mid;best=row}
  else lo=mid;
 }
 return best;
}

function repairs(h,w,zones){
 if(!w.openings.some(window))return [];
 const items=nodes(h,w,zones),model=constraints(h,items);
 const tight=pressure(items,model.neighbours);
 if(!tight.some(Boolean)&&!items.some(a=>Math.abs(a.o.width-a.ideal)>eps))return [];
 const moved=solve(items,model,items.map(a=>a.o.width));
 const sized=solve(items,model,items.map(a=>a.ideal));
 const less=sized??squeeze(items,model,tight);
 return [moved,sized,less];
}

export function variants(h,plan){
 const original=h.walls.map(w=>w.openings),out=[],seen=new Set();
 function offer(name,rows){
  const key=JSON.stringify(rows);
  if(out.length>=12||seen.has(key))return;
  seen.add(key);
  out.push({name,fixed:structuredClone(rows)});
 }
 offer('lock',original);
 const choices=h.walls.map(w=>repairs(h,w,plan.zones));
 const modes=['shift','aspect','fit'];
 for(const [k,name] of modes.entries()){
  const all=choices.map((list,i)=>list[k]??original[i]);
  offer(name,all);
  for(const [i,list] of choices.entries()){
   if(list[k])offer(name+'-'+i,original.with(i,list[k]));
  }
 }
 return out;
}
