import {domain,excluded,openings,rebuild,rowsOf} from './control32.mjs';
import {minimax} from './octagon32.mjs';

const exact=1e-6;
const wallRows=(h,wall)=>rowsOf(h).filter(r=>r.wall===wall);
const pivot=w=>w.openings.find(o=>o.kind==='entry')?.u??w.length/2;

export function measureWall(h,wall,tolerance=h.r.axisTolerance){
 const rows=wallRows(h,wall),centre=pivot(h.walls[wall]);
 const [a=[],b=[]]=rows.map(r=>r.boxes);
 const pairs=[];
 let i=0,j=0;
 while(i<a.length&&j<b.length){
  const gap=a[i].axis-b[j].axis;
  if(Math.abs(gap)<=tolerance+1e-8){
   pairs.push([a[i].voidId,b[j].voidId]);
   i++;j++;
  }else if(gap<0)i++;
  else j++;
 }
 const errors=rows.flatMap(({boxes})=>boxes.map((v,i)=>Math.abs((v.axis+boxes.at(-1-i).axis)/2-centre)));
 const groups=JSON.stringify(rows.map(r=>[r.sizes,r.gaps.map(g=>g===null)]));
 return {centre,groups,pairs,matched:pairs.length,total:Math.min(a.length,b.length),
  windows:a.length+b.length,mirrorError:errors.length?Math.max(...errors):null};
}

export function preserved(before,after){
 return before.groups===after.groups&&before.pairs.every(([i,j])=>after.pairs.some(([a,b])=>a===i&&b===j));
}

// Every injection is monotone. Old partners are mandatory in both directions.
function* assignments(rows,partners){
 const [a,b=[]]=rows;
 const swap=a.length>b.length,small=swap?b:a,large=swap?a:b;
 function* visit(start,pairs){
  const k=pairs.length;
  if(k===small.length){yield pairs;return}
  const i=small[k];
  for(let n=start;n<=large.length-small.length+k;n++){
   const j=large[n];
   if((partners.has(i)&&partners.get(i)!==j)||(partners.has(j)&&partners.get(j)!==i))continue;
   yield* visit(n+1,[...pairs,[i,j,-1,0,0]]);
  }
 }
 yield* visit(0,[]);
}

function model(h,wall,rows,mirror){
 const w=h.walls[wall],edges=[],nodes=[];
 const indices=rows.map(({boxes,gaps})=>{
  const ids=boxes.map(b=>nodes.push(domain(h,w,b))-1);
  for(let i=0;i<gaps.length;i++){
   const a=boxes[i].width,b=boxes[i+1].width,half=(a+b)/2,cut=Math.min(a,b)/2;
   let min=h.r.pier,max=null;
   if(gaps[i]!==null){
    if(gaps[i]<=cut+1e-9*Math.min(a,b))max=half+cut;
    else min=Math.max(min,Math.min(gaps[i],cut+.001));
   }
   edges.push([ids[i+1],ids[i],-1,half+min,max]);
  }
  if(mirror)for(let i=0;i<ids.length/2;i++)
   edges.push([ids[i],ids.at(-1-i),1,2*pivot(w),2*pivot(w)]);
  return ids;
 });
 return {indices,nodes,x:nodes.map(n=>n.x),lo:nodes.map(n=>n.lo),hi:nodes.map(n=>n.hi),edges};
}

const na=reason=>({status:'na',reason});
function complete(m,mirror){
 return m.matched===m.total&&(!mirror||m.mirrorError<=exact);
}

export function planFacade(h,{wall,mirror=true,limit=.5}){
 if(excluded(h))return na('Есть закрепления, комнатные зоны или второй свет');
 if(!h.walls[wall]||!Number.isFinite(limit)||limit<0)return na('Проверьте стену и предел сдвига');
 const rows=wallRows(h,wall);
 if(rows.length>2)return na('Поддерживается до двух этажей');
 const before=measureWall(h,wall);
 if(!before.windows||(!mirror&&!before.total))return na('Нет окон для сопоставления');
 if(complete(measureWall(h,wall,exact),mirror))return {status:'already'};
 const problem=model(h,wall,rows,mirror),partners=new Map();
 for(const [a,b] of before.pairs){
  const i=problem.nodes.findIndex(n=>n.id===a),j=problem.nodes.findIndex(n=>n.id===b);
  partners.set(i,j);partners.set(j,i);
 }
 let best=null;
 for(const matching of assignments(problem.indices,partners)){
  const result=minimax({...problem,edges:problem.edges.concat(matching)});
  if(result&&(!best||result.shift<best.shift-1e-7))best=result;
 }
 if(!best){
  const door=h.walls[wall].openings.find(o=>o.kind==='entry');
  const lower=rows.find(r=>r.floor===0)?.boxes??[];
  const asymmetric=door&&lower.filter(b=>b.axis<door.u).length*2!==lower.length;
  const reason=mirror&&asymmetric?'Слева и справа от входа разное число окон':
   'Совместить оси с сохранением групп и отступов не удалось';
  return {status:'conflict',reason};
 }
 if(best.shift>limit+1e-8)return {status:'limit',required:best.shift,
  reason:'Минимальный сдвиг превышает предел ('+best.shift.toFixed(3).replace('.',',')+' м)'};
 const fixed=structuredClone(openings(h));
 let count=0;
 for(const [i,n] of problem.nodes.entries()){
  fixed[wall][n.id].u=best.values[i];
  if(Math.abs(best.values[i]-n.x)>1e-8)count++;
 }
 return {status:'moved',shift:best.shift,fixed,count};
}

export function facade(lib,input,h,q){
 return rebuild(lib,input,h,{...q,k:'wall'},planFacade(h,q),after=>{
  const measured=measureWall(after,q.wall,exact);
  return complete(measured,q.mirror??true)&&preserved(measureWall(h,q.wall),measured);
 });
}
