import {basis} from './decks.mjs';
import {stairSpec} from './approach.mjs';
import {requireRule} from './rules.mjs';
const eps=1e-8;
const check=(ok,message)=>requireRule(ok,'Участок · '+message);
const record=v=>v&&typeof v==='object'&&!Array.isArray(v);
const compass=['N','NE','E','SE','S','SW','W','NW'];
const outward={front:[0,-1],right:[1,0],rear:[0,1],left:[-1,0]};
const product=([x,y],[a,b])=>x*a+y*b;
const mod=d=>((d%360)+360)%360;
function orientation(front,[x,y]){
 if(front===null)return {azimuth:null,sector:'unknown'};
 const azimuth=mod(front-Math.atan2(x,-y)*180/Math.PI);
 return {azimuth,sector:compass[Math.floor((azimuth+22.5+eps)/45)%8]};
}
// Split the wall's projection at footprint vertices. In each open interval
// the first boundary met from a street is constant for a simple polygon.
function faces(w,n,pts){
 if(product(basis(w).normal,n)<=eps)return false;
 const axis=[-n[1],n[0]];
 const project=p=>[product(axis,p),product(n,p)];
 const a=project(w.start),b=project(w.end),points=pts.map(project);
 const lo=Math.min(a[0],b[0]),hi=Math.max(a[0],b[0]);
 const splits=[lo,hi,...points.map(p=>p[0]).filter(x=>x>lo&&x<hi)].sort((u,v)=>u-v);
 for(let i=1;i<splits.length;i++){
  if(splits[i]-splits[i-1]<eps)continue;
  const x=(splits[i]+splits[i-1])/2;
  const height=(p,q)=>p[1]+(x-p[0])*(q[1]-p[1])/(q[0]-p[0]);
  const y=height(a,b);
  if(!points.some((p,j)=>{
   const q=points[(j+1)%points.length];
   return (p[0]>x)!==(q[0]>x)&&height(p,q)>y+eps;
  }))return true;
 }
 return false;
}
export function plotSettings(h){
 const p=h.c.plot;
 check(record(p)&&Object.keys(p).every(k=>['bounds','front','streets','density'].includes(k)),'параметры');
 const {front,bounds,streets,density={}}=p;
 check(front===null||Number.isFinite(front)&&front>=0&&front<360,'азимут входа');
 check(!h.c.sunStudy||front===h.c.sunStudy.front,'согласуйте север с расчётом тени');
 check(Array.isArray(bounds)&&bounds.length===4&&bounds.every(x=>Number.isFinite(x)&&Math.abs(x)<=1000),'границы');
 const [x,y,u,v]=bounds;
 const inside=([a,b])=>a>=x-eps&&a<=u+eps&&b>=y-eps&&b<=v+eps;
 check(h.storeys[0].pts.every(inside)&&h.decks.every(d=>d.pts.every(inside))&&y<=-stairSpec(h).foot+eps,'дом или площадка за границей');
 check(!h.c.site||Math.abs(y+h.c.site.depth)<eps,'калитка вне передней границы');
 check(record(streets)&&Array.isArray(streets.front)&&streets.front.includes(0),'нужна входная улица');
 check(record(density)&&Object.entries(density).every(([k,f])=>front!==null&&compass.includes(k)&&Number.isFinite(f)&&f>0&&f<=4),'множители плотности');
 check(h.c.fixed!==null||h.c.composition!=='legacy'||(!Object.keys(density).length&&Object.keys(streets).length===1&&streets.front.length===1),'исходная сетка не учитывает дополнительные улицы и плотность');
 const walls=h.walls.map(w=>({...orientation(front,basis(w).normal),streets:[]}));
 for(const [key,indices] of Object.entries(streets)){
  check(Object.hasOwn(outward,key)&&Array.isArray(indices)&&indices.length&&new Set(indices).size===indices.length,'список уличных стен');
  for(const index of indices){
   const w=h.walls[index];
   check(Number.isInteger(index)&&w&&h.storeys.some(s=>s.floor<=(w.floors??h.c.floors)&&faces(w,outward[key],s.pts)),'стена не обращена к улице');
   walls[index].streets.push(key);
  }
 }
 return walls;
}
function median(values){
 if(!values.length)return null;
 values.sort((a,b)=>a-b);
 return (values[Math.floor(values.length/2)]+values[Math.floor((values.length-1)/2)])/2;
}
function stats(h,ids){
 const areas=[];
 let run=0,wallArea=0,windowArea=0,glassArea=0,openArea=0;
 for(const i of ids){
  const w=h.walls[i],r=h.metrics.walls[i],j=w.join;
  run+=w.length*r.levels.length-(j?j.floors*(j.to-j.from):0);
  wallArea+=r.wallArea;windowArea+=r.windowArea;glassArea+=r.glassArea;openArea+=r.openArea;
  for(const o of w.openings)if(o.kind==='window')areas.push(o.width*(o.t-o.b));
 }
 const ratio=v=>wallArea?v/wallArea:null;
 return {ids,run,wallArea,windowArea,glassArea,openArea,windows:areas.length,present:ids.length?areas.length>0:null,
  perMetre:run?areas.length/run:null,medianArea:median(areas),openShare:ratio(openArea),windowShare:ratio(windowArea),glassShare:ratio(glassArea)};
}
export function plotReport(h){
 const p=h.c.plot,dirs=h.brief.orientation;
 const group=predicate=>stats(h,h.walls.filter(w=>predicate(dirs[w.index])).map(w=>w.index));
 const sectors=Object.fromEntries((p.front===null?['unknown']:compass).map(k=>[k,group(d=>d.sector===k)]));
 return {sectors,walls:dirs.map((d,i)=>({...d,...stats(h,[i]),role:h.brief.roles[i]})),
  streets:Object.fromEntries(Object.entries(p.streets).map(([k,ids])=>[k,stats(h,ids)])),
  public:group(d=>d.streets.length),other:group(d=>!d.streets.length),
  decks:h.decks.map(d=>({deck:d.id,...orientation(p.front,d.normal),
   other:d.across===undefined?null:orientation(p.front,basis(h.walls[d.across]).normal)}))};
}
export function groundBounds(h){
 const {left,right,depth}=h.extent;
 const [x,y,a,b]=plotBounds(h)??[left,0,right,depth];
 return [Math.min(left-6,x-.4),Math.min(-8,-(h.c.site?.depth??0)-1,y-.4),Math.max(right+6,a+.4),Math.max(depth+5,b+.4)];
}
export function plotEdges(p){
 const [x,y,u,v]=p.bounds;
 return {front:[[x,y],[u,y]],right:[[u,y],[u,0],[u,v]],rear:[[u,v],[x,v]],left:[[x,v],[x,0],[x,y]]};
}
function plotBounds(h){
 if(!h.c.plot)return null;
 const b=[...h.c.plot.bounds];
 for(const v of h.metrics.neighbours?.volumes??[]){
  v.bounds.forEach((x,i)=>b[i]=i<2?Math.min(b[i],x):Math.max(b[i],x));
 }
 return b;
}
export function plotImage(h){
 const p=h.c.plot,r=h.metrics.plot,[x,y,u,v]=plotBounds(h);
 const size=Math.max(u-x,v-y)/32,margin=2*size;
 const points=pts=>pts.map(([a,b])=>[a,-b]).join(' ');
 let body='<polygon points="'+points(h.storeys[0].pts)+'" fill="#e1ede6" stroke="#284b47" stroke-width=".08"/>';
 for(const [i,n] of (h.metrics.neighbours?.volumes??[]).entries()){
  const [a,b,c,d]=n.bounds;
  body+='<rect data-neighbour="'+i+'" x="'+a+'" y="'+(-d)+'" width="'+(c-a)+'" height="'+(d-b)+'" fill="#a2afb9"/>';
  body+='<text x="'+(a+c)/2+'" y="'+(-(b+d)/2)+'" font-size="'+size+'" text-anchor="middle" fill="#183f3b">'+(i+1)+'</text>';
 }
 for(const d of h.decks)body+='<polygon points="'+points(d.pts)+'" fill="#ddb58c"/>';
 for(const [key,line] of Object.entries(plotEdges(p))){
  const street=p.streets[key];
  body+='<polyline '+(street?'data-street="'+key+'" ':'')+'points="'+points(line)+'" fill="none" stroke="'+
   (street?'#ac512c':'#86988a')+'" stroke-width="'+size*(street ? .55 : .12)+'"/>';
 }
 for(const w of h.walls){
  const d=r.walls[w.index],{point}=basis(w);
  const [a,b]=point(w.length/2,size*1.1);
  const label=(w.index+1)+(d.azimuth===null?'':'·'+d.sector);
  body+='<text x="'+a+'" y="'+(-b)+'" fill="'+(d.streets.length?'#943816':'#174d49')+'" text-anchor="middle" dominant-baseline="central" font-size="'+size*1.1+'">'+label+'</text>';
  for(const o of w.openings)if(o.kind==='window'&&o.b<h.c.level){
   body+='<polyline points="'+points([point(o.u-o.width/2,0),point(o.u+o.width/2,0)])+'" stroke="#338da0" stroke-width=".18"/>';
  }
 }
 if(p.front!==null)body+='<g id="north" transform="translate('+(p.bounds[0]+size*2)+' '+(-p.bounds[3]+size*2)+') scale('+size+')">'+
  '<circle r="1.5" fill="#fff"/><path transform="rotate('+(180-p.front)+')" d="M0 -1.35 L.47 .7 L0 .3 L-.47 .7Z" fill="#183f3b"/>'+
  '<text y="2.35" font-size="1" text-anchor="middle">N</text></g>';
 return '<svg xmlns="http://www.w3.org/2000/svg" font-family="sans-serif" viewBox="'+[x-margin,-v-margin,u-x+2*margin,v-y+2*margin].join(' ')+'">'+body+'</svg>';
}
