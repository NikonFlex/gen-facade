import {Constraint,requireRule} from './rules.mjs';
const eps=1e-8;
const check=(v,msg)=>requireRule(v,'Сетка · '+msg);
const bound=(x,lo,hi)=>Math.max(lo,Math.min(x,hi));
// Eliminate the origin: for every i<j, both projected axis intervals must overlap.
export function fitGrid(cells,from,to,pier){
 const n=cells.length;
 check(n>0&&cells.every(c=>c.hi>=c.lo-eps),'пустой интервал');
 let min=0,max=Infinity;
 for(let j=1;j<n;j++){
  const b=cells[j];
  min=Math.max(min,(b.width+cells[j-1].width)/2+pier);
  for(let i=0;i<j;i++){
   const a=cells[i];
   min=Math.max(min,(b.lo-a.hi)/(j-i));
   max=Math.min(max,(b.hi-a.lo)/(j-i));
  }
 }
 check(min<=max+eps,'нет единого шага в заданных интервалах');
 const pitch=n>1?bound((to-from)/n,min,max):0;
 const lo=Math.max(...cells.map((c,i)=>c.lo-i*pitch)),hi=Math.min(...cells.map((c,i)=>c.hi-i*pitch));
 check(lo<=hi+eps,'нет допустимого начала');
 const origin=bound((from+to-(n-1)*pitch)/2,lo,hi);
 return {axes:cells.map((_,i)=>origin+i*pitch),pitch:n>1?pitch:null,range:n>1?[min,max]:null,
  origin,trivial:n<=2,locked:(n===1||max-min<eps)&&hi-lo<eps};
}
// Two separate comparisons: maximum cardinality under tolerance and minimum
// absolute displacement matching every axis of the smaller set in sorted order.
export function matchPositions(a,b,tolerance){
 let i=0,j=0,matched=0;
 while(i<a.length&&j<b.length){
  if(Math.abs(a[i]-b[j])<=tolerance+eps){matched++;i++;j++}
  else if(a[i]<b[j])i++;
  else j++;
 }
 const [short,long]=a.length<=b.length?[a,b]:[b,a];
 const dp=Array(short.length+1).fill(Infinity);
 dp[0]=0;
 for(const x of long)for(let k=short.length;k>0;k--)dp[k]=Math.min(dp[k],dp[k-1]+Math.abs(short[k-1]-x));
 return {matched,unpaired:a.length-matched,missing:b.length-matched,mae:short.length?dp.at(-1)/short.length:null};
}
function rowAt(w,floor,level){
 return w.openings.filter(o=>o.kind==='window'&&Math.floor(o.b/level)===floor-1).sort((a,b)=>a.u-b.u);
}
export function spacing(ctx,segments,validate,assess){
 const {h}=ctx,{c}=h;
 const p=c.spacing;
 check(p&&typeof p==='object'&&Object.keys(p).every(k=>['wall','floor','mode','reference'].includes(k)),'поля');
 const {wall,floor,mode='compare',reference=null}=p,w=h.walls[wall];
 check(Number.isInteger(wall)&&w&&Number.isInteger(floor)&&floor>0&&floor<=(w.floors??c.floors),'стена или этаж');
 check(['compare','wall','rooms'].includes(mode),'режим');
 check(reference===null||Array.isArray(reference)&&reference.length<=100&&reference.every((x,i)=>Number.isFinite(x)&&x>0&&x<w.length&&(!i||x>reference[i-1])),'контрольные оси');
 const original=w.openings,windows=rowAt(w,floor,c.level),start=windows.map(o=>o.u);
 const locked=c.fixed!==null||ctx.kept.has(wall);
 check(c.composition!=='legacy'||locked,'исходная раскладка не поддерживает подбор');
 check(!ctx.sight||ctx.sight.goal==='observe'||mode==='compare'||locked,'задан второй подбор сквозных осей');
 const zones=ctx.zones.get(wall+'/'+floor)??[];
 const {bands}=segments(ctx,w,floor-1);
 const compare=axes=>{
  const measure=values=>matchPositions(axes,values,h.r.axisTolerance);
  const adjacent=f=>f<1||f>(w.floors??c.floors)?null:measure(rowAt(w,f,c.level).map(o=>o.u));
  return {axes,shift:measure(start),below:adjacent(floor-1),above:adjacent(floor+1),reference:reference===null?null:measure(reference)};
 };
 const selected=locked?'locked':mode;
 const report={index:wall,floor,mode,selected,original:compare(start)};
 let chosen=original;
 for(const kind of ['wall','rooms']){
  let phase='intervals';
  try{
   check(windows.length,'нет окон');
   const groups=new Map();
   for(const o of windows){
    const zone=zones.find(z=>o.u>=z.from&&o.u<=z.to);
    check(zone,'нужна разметка всех окон ряда');
    const band=bands.find(b=>o.u>=b.lo-eps&&o.u<=b.hi+eps);
    check(band,'окно вне интервалов поиска');
    const key=kind==='rooms'?zone:w;
    if(!groups.has(key))groups.set(key,[]);
    groups.get(key).push({lo:band.lo+o.width/2,hi:band.hi-o.width/2,width:o.width});
   }
   const grids=[...groups].map(([z,cells])=>fitGrid(cells,z.from??0,z.to??w.length,h.r.pier));
   const axes=grids.flatMap(g=>g.axes);
   phase='validation';
   w.openings=structuredClone(original);
   rowAt(w,floor,c.level).forEach((o,i)=>{o.u=axes[i]});
   validate(h,w);
   const detail=assess();
   report[kind]={...compare(axes),grids,...detail};
   if(kind===selected)chosen=w.openings;
  }catch(e){
   if(!(e instanceof Constraint))throw e;
   report[kind]={phase,rejection:e.message};
  }finally{w.openings=original}
 }
 if(!locked&&mode!=='compare')requireRule(!report[mode].rejection,'Сетка · '+report[mode].rejection);
 w.openings=chosen;
 return report;
}
