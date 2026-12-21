import {roofGroups} from './roofForms.mjs';
import {Constraint,requireRule as check} from './rules.mjs';
const eps=1e-9,rad=Math.PI/180;
const asc=(a,b)=>a-b;
export function gablePlanes(c,h){
 const {width:w,ridgeAt,rise:r,fold=0,breakRun:f}=c;
 const ridge=w*ridgeAt;
 if(!fold)return [[r/ridge,0,h],[-r/(w-ridge),0,h+r/(1-ridgeAt)]];
 const sides=(run,sign,start)=>{
  const lower=sign*r*(f+fold*(1-f))/(f*run),upper=sign*r*(1-fold)/run;
  return [[lower,0,h-lower*start],[upper,0,h+r-upper*ridge]];
 };
 return [...sides(ridge,1,0),...sides(w-ridge,-1,w)];
}
export function section(h){
 if(h.c.roof!=='gable')return null;
 const sides=[1,-1].map(sign=>{
  const slopes=h.planes.filter(([a])=>sign*a>0).map(([a])=>Math.atan(Math.abs(a))/rad).sort(asc);
  return {lower:slopes.at(-1),upper:slopes[0],change:slopes.at(-1)-slopes[0]};
 });
 const [left,right]=sides,level=x=>Math.min(...h.planes.map(([a,,b])=>a*x+b));
 return {sides,folded:sides.some(s=>s.change>eps),eavesDelta:level(h.c.width)-level(0),
  asymmetric:['lower','upper'].some(k=>Math.abs(left[k]-right[k])>eps)};
}
// Coordinates in plan: screen right and distance away from the viewer.
function rotate(b,id,az){
 const c=Math.cos(az),s=Math.sin(az);
 return {id,points:b.pts.map(([x,z])=>[x*c+z*s,z*c-x*s]),
  groups:roofGroups(b).map(planes=>planes.map(([a,b,k])=>[a*c+b*s,b*c-a*s,k]))};
}
function intervals(block,x){
 const {points,groups,id}=block,cuts=[];
 for(let i=0;i<points.length;i++){
  const [u,a]=points[i],[v,b]=points[(i+1)%points.length];
  if((x<u)!==(x<v))cuts.push(a+(x-u)*(b-a)/(v-u));
 }
 cuts.sort(asc);
 const runs=[];
 for(let j=0;j<cuts.length;j+=2)runs.push({id,start:cuts[j],end:cuts[j+1],groups});
 return runs;
}
// The projected roof is the lower envelope of affine functions of depth.
// Its maximum lies at an endpoint or a change of active plane.
function heights(run,x,c,s){
 const perGable=run.groups.map(planes=>heightOfGroup({...run,planes},x,c,s));
 return perGable[0].map((_,i)=>Math.max(...perGable.map(r=>r[i])));
}
function heightOfGroup({start,end,planes},x,c,s){
 const lines=planes.map(([a,b,k])=>[b*c+s,(a*x+k)*c]);
 const top=d=>Math.min(...lines.map(([m,k])=>m*d+k));
 const edge=top(start);
 let high=Math.max(edge,top(end));
 for(const [a,b] of lines)if(a>0)for(const [m,k] of lines)if(m<0){
  const t=(k-b)/(a-m);
  if(t>start&&t<end)high=Math.max(high,top(t));
 }
 return [start*s,edge,high];
}
function sweep(blocks,x,c,s,emit){
 const runs=blocks.flatMap(b=>intervals(b,x)).sort((a,b)=>a.start-b.start);
 let horizon=-Infinity;
 for(const run of runs){
  const [floor,edge,high]=heights(run,x,c,s);
  const low=Math.max(floor,horizon),rim=Math.max(low,edge);
  if(rim-low>eps)emit(run.id,'body',low,rim);
  if(high-rim>eps)emit(run.id,'roof',rim,high);
  horizon=Math.max(high,horizon);
 }
}
function checkRoofSettings(settings){
 check(settings&&typeof settings==='object'&&Object.keys(settings).every(k=>['azimuth','elevation','step','target'].includes(k)),'Проекция · неизвестная настройка');
 if(Object.hasOwn(settings,'target'))check(Number.isFinite(settings.target)&&settings.target>=0&&settings.target<=1,'Проекция · доля от 0 до 1');
 const {azimuth,elevation,step=.02}=settings;
 check([azimuth,elevation,step].every(Number.isFinite)&&Math.abs(azimuth)<=360&&elevation>=0&&elevation<=90&&
  step>=.005&&step<=.1,'Проекция · проверьте углы и шаг 0,005…0,1 м');
 return {azimuth,elevation,step};
}
export function projectRoof(h,settings,draw){
 const {azimuth,elevation,step}=checkRoofSettings(settings);
 const blocks=[h,...h.blocks].map((b,i)=>rotate(b,i,azimuth*rad));
 const totals=blocks.map(({id})=>({id,body:0,roof:0}));
 const xs=blocks.flatMap(b=>b.points.map(p=>p[0])).sort(asc);
 const c=Math.cos(elevation*rad),s=Math.sin(elevation*rad);
 for(let i=1;i<xs.length;i++){
  const span=xs[i]-xs[i-1];
  if(span<eps)continue;
  const n=Math.ceil(span/step),width=span/n;
  for(let j=0;j<n;j++){
   const x=xs[i-1]+width*j;
   sweep(blocks,x+width/2,c,s,(id,key,a,b)=>{
    totals[id][key]+=width*(b-a);
    if(draw)draw(id,key,x,width,a,b);
   });
  }
 }
 const sum=k=>totals.reduce((n,b)=>n+b[k],0),roof=sum('roof'),body=sum('body');
 return {azimuth,elevation,step,blocks:totals,roof,body,share:roof/(roof+body)};
}
export function roofImage(h){
 let low=Infinity,high=-Infinity,left=Infinity,right=-Infinity;
 const paths=new Map(),num=x=>+x.toFixed(7);
 projectRoof(h,h.c.roofView,(id,key,x,width,a,b)=>{
  low=Math.min(a,low);high=Math.max(high,b);left=Math.min(left,x);right=Math.max(right,x+width);
  const name=id+'-'+key;
  if(!paths.has(name))paths.set(name,{id,key,d:[]});
  paths.get(name).d.push('M'+num(x)+' '+num(-a)+'H'+num(x+width)+'V'+num(-b)+'H'+num(x)+'Z');
 });
 const body=[...paths.values()].map(({id,key,d})=>{
  const color=key==='roof'?(id?'#d88146':'#b85229'):(id?'#67a79c':'#25596a');
  return '<path data-block="'+id+'" data-face="'+key+'" fill="'+color+'" d="'+d.join('')+'"/>';
 }).join('');
 const box=[left-.1,-high-.1,right-left+.2,high-low+.2].join(' ');
 return '<svg xmlns="http://www.w3.org/2000/svg" shape-rendering="crispEdges" viewBox="'+box+'">'+body+'</svg>';
}
export function fitRoof(lib,c,build){
 checkRoofSettings(c.roofView);
 const target=c.roofView.target;
 check(Array.isArray(lib.roofRises)&&lib.roofRises.length<=100&&lib.roofRises.every(v=>
  Number.isFinite(v)&&v>=lib.limits.rise[0]&&v<=lib.limits.rise[1]),'Проекция · проверьте список высот');
 const rises=c.roof==='flat'?[c.rise]:new Set([c.rise,...lib.roofRises]);
 const candidates=[];
 let best=null,loss=Infinity;
 for(const rise of rises){
  try{
   const h=build({...c,rise,lineStudy:null,sunStudy:null});
   const share=h.metrics.roofView.share,error=Math.abs(share-target);
   candidates.push({rise,share,error});
   if(error<loss-1e-10){best=h;loss=error}
  }catch(e){
   if(!(e instanceof Constraint))throw e;
   candidates.push({rise,reason:e.message});
  }
 }
 check(best,'Проекция · нет допустимого подъёма. '+candidates[0].reason);
 const valid=candidates.filter(x=>!x.reason);
 const constant=valid.every(x=>Math.abs(x.share-valid[0].share)<1e-10);
 if(c.lineStudy!==null||c.sunStudy!==null)best=build({...c,rise:best.c.rise});
 best.metrics.roofView.search={target,error:loss,constant,candidates};
 return best;
}
