import {projected} from './veranda.mjs';
import {wallBase} from './wings.mjs';
import {requireRule as check} from './rules.mjs';
export const labels={outline:'Стена',base:'Цоколь',openings:'Проёмы',frames:'Рамы',bars:'Переплёты',trim:'Обрамления',decks:'Площадки',bands:'Зоны',hatch:'Фактура'};
const eps=1e-9;
const edges=pts=>pts.map((p,i)=>[...p,...pts[(i+1)%pts.length]]);
const rect=(x,y,w,h)=>[[x,y],[x+w,y],[x+w,y+h],[x,y+h]];
const hole=o=>rect(o.u-o.width/2,o.b,o.width,o.t-o.b);
function inside(x,y,polygon){
 let ok=false;
 for(const [a,b,c,d] of polygon)if((b>y)!==(d>y)&&x<a+(c-a)*(y-b)/(d-b))ok=!ok;
 return ok;
}
// Split at every boundary before deciding membership, including concave host walls.
function edgePoint(x,y,shape){
 return shape.some(([a,b,c,d])=>Math.abs((c-a)*(y-b)-(d-b)*(x-a))<eps&&
  (x-a)*(x-c)+(y-b)*(y-d)<=eps);
}
function clip([x,y,u,v],outline,holes=[],seam=false){
 const dx=u-x,dy=v-y,cuts=[0,1],result=[];
 for(const shape of [outline,...holes])for(const [a,b,c,d] of shape){
  const k=dx*(d-b)-dy*(c-a);
  if(Math.abs(k)<1e-13)continue;
  const t=((a-x)*(d-b)-(b-y)*(c-a))/k,s=((a-x)*dy-(b-y)*dx)/k;
  if(t>0&&t<1&&s>=-eps&&s<=1+eps)cuts.push(t);
 }
 cuts.sort((a,b)=>a-b);
 for(let i=1;i<cuts.length;i++){
  const a=cuts[i-1],b=cuts[i],m=(a+b)/2,X=x+dx*m,Y=y+dy*m;
  if(b-a<eps||!inside(X,Y,outline)||seam&&edgePoint(X,Y,outline))continue;
  if(holes.some(p=>inside(X,Y,p)&&(!seam||!edgePoint(X,Y,p))))continue;
  result.push([x+dx*a,y+dy*a,x+dx*b,y+dy*b]);
 }
 return result;
}
// Only the absolute path commands used by the local D39–40 library.
function tile({svg,size:[w,h]}){
 const path=svg.match(/<path\b[^>]*\bd="([^"]+)"/)?.[1];
 check(path&&!/[^MLHVQ0-9.,\s-]/.test(path),'Линии · неизвестная фактура');
 const scale=svg.includes('viewBox=')?.001:.01;
 const tokens=path.match(/[MLHVQ]|-?[\d.]+/g),segments=[];
 let i=0,x=0,y=0;
 const read=()=>Number(tokens[i++])*scale;
 function line(a,b){segments.push([x,y,a,b]);x=a;y=b}
 while(i<tokens.length){
  const cmd=tokens[i++];
  if(cmd==='M'){x=read();y=read()}
  else if(cmd==='L')line(read(),read());
  else if(cmd==='H')line(read(),y);
  else if(cmd==='V')line(x,read());
  else{
   check(cmd==='Q','Линии · команда фактуры');
   const a=x,b=y,c=read(),d=read(),e=read(),f=read();
   for(let j=1;j<=12;j++){
    const t=j/12,s=1-t;
    line(a*s*s+2*c*t*s+e*t*t,b*s*s+2*d*t*s+f*t*t);
   }
  }
 }
 for(const m of svg.matchAll(/<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"/g)){
  segments.push(...edges(Array.from({length:12},(_,i)=>[(+m[1]+m[3]*Math.cos(i*Math.PI/6))*scale,(+m[2]+m[3]*Math.sin(i*Math.PI/6))*scale])));
 }
 return segments.flatMap(p=>clip(p,edges(rect(0,0,w,h))));
}
function texture(out,h,w,m,points,holes){
 if(!m?.svg||!h.c.texture)return;
 const [dx,dy]=m.size,lines=tile(m),shape=edges(points);
 const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);
 const left=Math.floor((Math.min(...xs)+w.offset)/dx),right=Math.ceil((Math.max(...xs)+w.offset)/dx);
 const top=Math.floor((h.eaves-Math.max(...ys))/dy),bottom=Math.ceil((h.eaves-Math.min(...ys))/dy);
 check((right-left)*(bottom-top)*lines.length<500000,'Линии · слишком плотный рисунок');
 for(let i=left;i<right;i++)for(let j=top;j<bottom;j++){
  const x=i*dx-w.offset,y=h.eaves-j*dy;
  for(const [a,b,c,d] of lines)out.push(...clip([x+a,y-b,x+c,y-d],shape,holes));
 }
}
function platforms(h,w){
 return projected(h,w).flatMap(p=>{
  const [x,y]=p.local??p.center,[a,b]=p.size,f=p.feet?.map(q=>q[1]),l=x-a/2,r=x+a/2;
  return edges(f?[[l,y+b/2],[l,Math.min(f[0],f[1])],[r,Math.min(f[2],f[3])],[r,y+b/2]]:rect(l,y-b/2,a,b));
 });
}
export function layers(h,w,hide=[]){
 const groups=Object.fromEntries(Object.keys(labels).map(k=>[k,[]]));
 const surface=[...wallBase(w,false),...w.top.slice().reverse()];
 groups.outline=edges(surface);
 const runs=w.join?[[0,w.join.from],[w.join.to,w.length]]:[[0,w.length]];
 const ground=x=>w.ground[0]+(w.ground[1]-w.ground[0])*x/w.length;
 groups.base=runs.flatMap(([a,b])=>edges([[a,0],[a,ground(a)],[b,ground(b)],[b,0]]));
 groups.decks=platforms(h,w);
 const items=h.metrics.details[w.index].items;
 for(const d of items){
  groups.openings.push(...edges(hole(d.inner)));
  for(const p of d.parts){
   const key=p.layer==='frame'?'frames':['transom','mullion'].includes(p.layer)?'bars':'trim';
   groups[key].push(...edges(rect(p.x,p.y,p.width,p.height)));
  }
 }
 const zones=h.metrics.finishes?.walls[w.index].zones??[],holes=items.flatMap(d=>{
  if(d.parts.some(p=>p.layer==='jamb'))return [edges(hole(d.outer))];
  const sill=d.parts.find(p=>p.layer==='sill');
  return [edges(hole(d.inner)),...(sill?[edges(rect(sill.x,sill.y,sill.width,sill.height))]:[])];
 });
 const masks=zones.map(z=>edges(z.points));
 for(const mask of masks)for(const p of mask)groups.bands.push(...clip(p,edges(surface),holes,true));
 if(!hide.includes('hatch')){
  texture(groups.hatch,h,w,h.material,surface,[...holes,...masks]);
  for(const z of zones)texture(groups.hatch,h,w,h.coatings[z.material],z.points,holes);
 }
 for(const k of hide)groups[k]=[];
 return groups;
}
