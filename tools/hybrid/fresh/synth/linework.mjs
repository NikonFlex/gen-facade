import {layers,labels} from './strokes.mjs';
import {requireRule as check} from './rules.mjs';
export {labels};
const eps=1e-8, asc=(a,b)=>a-b;
const snap=x=>Math.round(x/eps)*eps;
const length=([x,y,u,v])=>Math.hypot(u-x,v-y);
export function union(lines){
 const groups=new Map(),out=[];
 for(let [a,b,c,d] of lines){
  if(Math.hypot(c-a,d-b)<eps)continue;
  const swap=Math.abs(d-b)>Math.abs(c-a);
  if(swap)[a,b,c,d]=[b,a,d,c];
  const m=(d-b)/(c-a),k=b-m*a,key=[swap,snap(m),snap(k)].join('/');
  if(!groups.has(key))groups.set(key,{swap,m,k,parts:[]});
  groups.get(key).parts.push([Math.min(a,c),Math.max(a,c)]);
 }
 for(const {swap,m,k,parts} of groups.values()){
  const emit=(a,b)=>out.push(swap?[m*a+k,a,m*b+k,b]:[a,m*a+k,b,m*b+k]);
  let [a,b]=parts.sort((p,q)=>p[0]-q[0])[0];
  for(const [x,y] of parts){
   if(x>b+eps){emit(a,b);a=x}
   b=Math.max(b,y);
  }
  emit(a,b);
 }
 return out;
}
// Sweep rows with a square 20 mm pen. Bits preserve provenance at overlaps.
function boxes(groups,size,phase){
 const cells=new Map(),origin=size*phase,r=.01;
 const bin=x=>Math.floor((x-origin)/size+1e-9);
 const names=Object.keys(groups);
 names.forEach((name,i)=>{
  for(let [x,y,u,v] of groups[name]){
   if(y>v)[x,y,u,v]=[u,v,x,y];
   for(let j=bin(y-r);j<=bin(v+r);j++){
    const low=j*size+origin-y;
    const a=v===y?x:x+(u-x)*Math.max(0,low-r)/(v-y);
    const b=v===y?u:x+(u-x)*Math.min(1,(low+size+r)/(v-y));
    for(let k=bin(Math.min(a,b)-r);k<=bin(Math.max(a,b)+r);k++){
     const id=j*100000+k;
     cells.set(id,(cells.get(id)??0)|(1<<i));
    }
   }
  }
 });
 const delta=Object.fromEntries(names.map(k=>[k,0]));
 for(const mask of cells.values())if(!(mask&(mask-1)))delta[names[Math.log2(mask)]]++;
 return {size,phase,total:cells.size,delta};
}
const intervals=xs=>xs.slice(1).map((x,i)=>x-xs[i]);
function peaksOf(a,start,step){
 const peaks=[],threshold=Math.max(...a)*.1;
 for(let i=1;i<a.length-1;i++){
  if(a[i]<=eps||a[i]<threshold||a[i]<=a[i-1]+eps)continue;
  let j=i;
  while(j+1<a.length&&Math.abs(a[j+1]-a[i])<eps)j++;
  if(a[j+1]<a[i]-eps)peaks.push((start+(i+j+1)/2)*step);
  i=j;
 }
 return peaks;
}
function profile(lines,axis){
 const step=.05,bin=x=>Math.floor(x/step+1e-9);
 let start=0,end=0;
 for(const p of lines)for(const x of [p[axis],p[axis+2]]){start=Math.min(start,bin(x));end=Math.max(end,bin(x))}
 start-=7;
 const raw=Array(end-start+8).fill(0);
 for(const p of lines){
  const a=Math.min(p[axis],p[axis+2]),b=Math.max(p[axis],p[axis+2]),l=length(p);
  for(let j=bin(a);j<=bin(b);j++)raw[j-start]+=b-a<eps?l:Math.max(0,Math.min(b,(j+1)*step)-Math.max(a,j*step))*l/(b-a);
 }
 const kernel=Array.from({length:11},(_,i)=>Math.exp(-((i-5)**2)/4.5));
 const smooth=raw.map((_,i)=>kernel.reduce((s,w,j)=>s+w*(raw[i+j-5]??0),0));
 const peaks=peaksOf(smooth,start,step),gaps=intervals(peaks);
 const mean=gaps.reduce((s,x)=>s+x,0)/gaps.length;
 const cv=gaps.length<2?null:Math.sqrt(gaps.reduce((s,x)=>s+(x-mean)**2,0)/gaps.length)/mean;
 return {origin:start*step,step,raw,smooth,peaks,gaps,cv};
}
const axes=arr=>[...new Set(arr.map(snap))].sort(asc);
export function match(peaks,targets){
 const refs=axes(targets);
 let hits=0,i=0;
 for(const p of peaks){
  while(refs[i]<p-.1-eps)i++;
  if(refs[i]<=p+.1+eps){hits++;i++}
 }
 return {hits,total:refs.length,extra:peaks.length-hits,refs,intervals:intervals(refs)};
}
export function analyse(groups){
 const lines=union(Object.values(groups).flat());
 let horizontal=0,vertical=0,sloping=0;
 for(const p of lines){
  if(Math.abs(p[0]-p[2])<eps)vertical+=length(p);
  else if(Math.abs(p[1]-p[3])<eps)horizontal+=length(p);
  else sloping+=length(p);
 }
 const counts=[.1,.2,.4].flatMap(size=>[0,.5].map(phase=>boxes(groups,size,phase)));
 return {horizontal,vertical,sloping,horizontalShare:horizontal+vertical?horizontal/(horizontal+vertical):null,
  boxes:counts,x:profile(lines,0),y:profile(lines,1)};
}
export function study(h,settings){
 const {wall,hide=[]}=settings;
 check(Number.isInteger(wall)&&h.walls[wall]&&Array.isArray(hide)&&hide.every(k=>typeof k==='string'&&Object.hasOwn(labels,k)),'Линии · проверьте стену и слои');
 const w=h.walls[wall],windows=w.openings.filter(o=>o.kind==='window');
 const r=analyse(layers(h,w,hide));
 r.x.centres=match(r.x.peaks,windows.map(o=>o.u));
 r.x.edges=match(r.x.peaks,windows.flatMap(o=>[o.u-o.width/2,o.u+o.width/2]));
 r.y.edges=match(r.y.peaks,windows.flatMap(o=>[o.b,o.t]));
 const seams=layers(h,w,['hatch']).bands.filter(p=>Math.abs(p[1]-p[3])<eps);
 r.y.bands=match(r.y.peaks,seams.map(p=>p[1]));
 const floors=w.floors??h.c.floors;
 r.repeat=floors<2?null:match(r.y.peaks,r.y.peaks.map(y=>y+h.c.level)).hits;
 return {...r,wall,hide};
}
export function lineImage(h){
 const {wall,hide,x,y}=h.metrics.lines,w=h.walls[wall];
 const colors=['#142b3c','#71594a','#226b87','#226b87','#267967','#a45431','#875e33','#913650','#9dadae'];
 const paths=Object.entries(layers(h,w,hide)).map(([k,lines],i)=>{
  const path=lines.map(p=>'M'+p.map(v=>+v.toFixed(5)).join(' ')).join('');
  return '<path data-layer="'+k+'" stroke="'+colors[i]+'" d="'+path+'"/>';
 }).reverse().join('');
 const a=Math.min(-.4,x.origin),b=Math.min(...w.ground,y.origin)-.15;
 const u=Math.max(w.length,x.origin+x.step*x.raw.length)+.2,v=Math.max(...w.top.map(t=>t[1]),y.origin+y.step*y.raw.length)+.2;
 const curve=(p,horizontal)=>{
  const max=Math.max(...p.smooth,eps);
  const pts=p.smooth.map((value,i)=>{
   const pos=p.origin+(i+.5)*p.step,t=value/max;
   return horizontal?[pos,b-t]:[u+t,pos];
  });
  return '<polyline stroke="#b64d24" points="'+pts.join(' ')+'"/>';
 };
 const ticks=x.centres.refs.map(c=>'<path stroke="#267967" stroke-width=".065" d="M'+c+' '+b+'v-.18"/>').join('');
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+[a,-v,u-a+1.25,v-b+1.25].join(' ')+'"><g fill="none" stroke-width=".02" transform="scale(1 -1)">'+paths+curve(x,true)+curve(y,false)+ticks+'</g></svg>';
}
