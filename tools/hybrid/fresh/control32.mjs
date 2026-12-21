import {generate,Constraint} from './synth/core.mjs';
import {blocked} from './synth/wings.mjs';
import {check31} from './synth/check31.mjs';
import {houseGrammar} from './windowRows32.mjs';

export const rowsOf=h=>houseGrammar(h,.5,true).rows;
export const openings=h=>h.walls.map(w=>w.openings);
export function prepare(input){
 const items=input.decor?.items?.filter(i=>i===122||i===123)??[];
 return {...structuredClone(input),rhythm:'regular',decor:items.length?{items}:null};
}
const find=(rows,q,f=q.floor)=>rows.find(r=>r.wall===q.wall&&r.floor===f);
const upperRow=(rows,q)=>find(rows,q,q.floor+1);

export function choose(h,k){
 const rows=rowsOf(h);
 let longest=0,q=null;
 for(const {wall,floor,boxes,gaps} of rows){
  if(k==='axis'){
   const top=upperRow(rows,{wall,floor})?.boxes;
   if(!boxes.length||!top?.length)continue;
   const distance=i=>Math.abs(top[i].axis-boxes[0].axis);
   let upper=0;
   for(let i=1;i<top.length;i++)if(distance(i)<distance(upper))upper=i;
   return {wall,floor,k,start:0,upper};
  }
  let start=0;
  for(let i=0;i<boxes.length;i++){
   if(gaps[i-1]===null)start=i;
   if(i-start+1>longest){
    longest=i-start+1;
    q={wall,floor,start,k};
   }
  }
 }
 return longest>=k?q:null;
}

function satisfied(h,q,rows){
 const r=find(rows,q);
 if(q.k!=='axis')return r.groups.some(g=>g.start===q.start&&g.size===q.k);
 const top=upperRow(rows,q);
 return Math.abs(r.boxes[q.start].axis-top.boxes[q.upper].axis)<=h.r.axisTolerance+1e-8;
}

export function domain(h,w,b){
 const o=w.openings[b.voidId],half=o.width/2;
 let lo=w.margins[0]+half,hi=w.length-w.margins[1]-half;
 function exclude(l,r){
  if(o.u<=(l+r)/2)hi=Math.min(hi,l-half);
  else lo=Math.max(lo,r+half);
 }
 const span=blocked(w,o.b,h.r.corner,h.r.roofGap);
 if(span)exclude(...span);
 for(const d of w.openings){
  if(d.kind==='window')continue;
  const entry=d.kind==='entry'&&o.b<h.c.level;
  const beside=o.b<d.t+h.r.pier&&d.b<o.t+h.r.pier;
  if(!entry&&!beside)continue;
  const gap=Math.max(entry?h.c.entryGap:0,beside?h.r.pier:0);
  exclude(d.u-d.width/2-gap,d.u+d.width/2+gap);
 }
 return {id:b.voidId,x:o.u,lo,hi,children:[]};
}

// Each edge is an interval for child centre minus parent centre.
function chain(h,row,start,k){
 const nodes=row.boxes.map(b=>domain(h,h.walls[row.wall],b));
 for(let i=0;i<nodes.length-1;i++){
  const a=row.boxes[i].width,b=row.boxes[i+1].width;
  const half=(a+b)/2,threshold=Math.min(a,b)/2;
  // The separation constraint keeps order even across a break.
  // Only actual neighbours may acquire a group constraint.
  let min=half+h.r.pier,max=Infinity;
  if(k&&row.gaps[i]!==null){
   if(i>=start&&i<start+k-1)max=half+threshold;
   if(i===start-1||i===start+k-1)min=Math.max(min,half+threshold+.001);
  }
  if(i<start)nodes[i+1].children.push({node:nodes[i],min:-max,max:-min});
  else nodes[i].children.push({node:nodes[i+1],min,max});
 }
 return nodes[start];
}

function project(n,delta){
 n.left=Math.max(n.lo,n.x-delta);
 n.right=Math.min(n.hi,n.x+delta);
 for(const {node,min,max} of n.children){
  if(min>max+1e-10||!project(node,delta))return false;
  n.left=Math.max(n.left,node.left-max);
  n.right=Math.min(n.right,node.right-min);
 }
 return n.left<=n.right+1e-10;
}

function restore(n,open,lo=-Infinity,hi=Infinity){
 const x=Math.max(lo,n.left,Math.min(hi,n.right,n.x));
 open[n.id].u=x;
 for(const {node,min,max} of n.children)restore(node,open,x+min,x+max);
}

export function excluded(h){
 return h.c.fixed||h.c.keep?.length||h.c.rooms?.length||openings(h).flat().some(o=>o.doubleHeight);
}
const na=reason=>({status:'na',reason});
export function planMove(h,q){
 if(!q)return na('Нет подходящего участка или второго ряда');
 if(excluded(h))
  return na('Закрепления, зоны комнат и второй свет исключены');
 const rows=rowsOf(h),row=find(rows,q),axis=q.k==='axis';
 const top=axis&&upperRow(rows,q);
 if(!Number.isInteger(q.start)||!row?.boxes[q.start])return na('Нет такого окна');
 if(axis){
  if(!Number.isInteger(q.upper)||!top?.boxes[q.upper])return na('Нет верхнего окна');
 }else if(![1,2,3].includes(q.k)||row.boxes.length<q.start+q.k||
  row.gaps.slice(q.start,q.start+q.k-1).includes(null))return na('Недостаточно окон на непрерывном участке');
 if(satisfied(h,q,rows))return {status:'already'};
 const root=chain(h,row,q.start,axis?0:q.k);
 if(axis)root.children.push({node:chain(h,top,q.upper,0),min:-h.r.axisTolerance,max:h.r.axisTolerance});
 let lo=0,hi=h.walls[q.wall].length;
 if(!project(root,hi))return {status:'conflict',reason:'Несовместимы интервалы центров и простенков'};
 while(hi-lo>1e-7){
  const mid=(lo+hi)/2;
  if(project(root,mid))hi=mid;
  else lo=mid;
 }
 project(root,hi);
 const fixed=structuredClone(openings(h));
 restore(root,fixed[q.wall]);
 const delta=fixed[q.wall].map((o,i)=>Math.abs(o.u-h.walls[q.wall].openings[i].u));
 return {status:'moved',fixed,shift:Math.max(...delta),count:delta.filter(x=>x>1e-8).length};
}

export function control(lib,input,h,q){
 return rebuild(lib,input,h,q,planMove(h,q),satisfied);
}

export function rebuild(lib,input,h,q,result,verify){
 if(result.status!=='moved')return {...result,h,input};
 const {fixed,...stats}=result,next={...input,fixed};
 let after;
 try{after=generate(lib,next)}
 catch(e){
  if(e instanceof Constraint)return {h,input,status:'rejected',reason:e.message};
  throw e;
 }
 if(check31(after).signature!==check31(h).signature)throw Error('Изменён объём');
 if(JSON.stringify(openings(after))!==JSON.stringify(fixed))throw Error('Подмена проёмов');
 for(const w of h.walls)for(const [i,o] of w.openings.entries()){
  const moved=after.walls[w.index].openings[i],floor=Math.floor(o.b/h.c.level);
  const target=w.index===q.wall&&o.kind==='window'&&
   (q.k==='wall'||floor===q.floor||q.k==='axis'&&floor===q.floor+1);
  if(JSON.stringify(target?{...moved,u:o.u}:moved)!==JSON.stringify(o))
   throw Error('Изменены защищённые параметры проёма');
 }
 const rows=rowsOf(after);
 for(const r of rowsOf(h)){
  const order=row=>row.boxes.map(b=>b.voidId).join(',');
  if(order(r)!==order(find(rows,r)))throw Error('Нарушен порядок окон');
 }
 if(!verify(after,q,rows))throw Error('Запрос не выполнен');
 return {...stats,h:after,input:next};
}
