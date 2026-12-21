import {blocked} from './wings.mjs';
import {basis} from './decks.mjs';
const eps=1e-8;
const near=(x,y)=>Math.abs(x-y)<=eps;
function roofEdge(w,u){
 const i=w.top.findIndex(p=>p[0]>=u);
 if(i===0)return w.top[0][1];
 if(i<0)return w.top.at(-1)[1];
 const [a,y]=w.top[i-1],[b,z]=w.top[i];
 return y+(z-y)*(u-a)/(b-a);
}
// Traverse the exposed perimeter. Each wing replaces a segment of its host.
function contour(h,floor){
 const rows=[];
 function push(w,from=0,to=w.length,face='main'){
  rows.push({wall:w.index,block:w.block??0,face,floor,from,to});
 }
 for(const w of h.walls){
  if(w.block||w.floor&&w.floor!==floor)continue;
  const j=w.join;
  if(!j||floor>j.floors){push(w);continue}
  push(w,0,j.from);
  h.blocks[j.id-1].walls.forEach((i,k)=>push(h.walls[i],0,h.walls[i].length,k===1?'end':'flank'));
  push(w,j.to,w.length);
 }
 rows.forEach((a,i)=>{
  const b=rows[(i+1)%rows.length],v=h.walls[a.wall],w=h.walls[b.wall];
  const {axis:[x,y],point}=basis(v),{axis:[u,z]}=basis(w);
  const angle=180-Math.atan2(x*z-y*u,x*u+y*z)*180/Math.PI;
  const eavesDelta=Math.abs(roofEdge(v,a.to)-roofEdge(w,b.from));
  const corner={point:point(a.to,0),angle,kind:angle>180?'concave':'convex',joint:a.block!==b.block,eavesDelta};
  a.right=corner;b.left=corner;
 });
 return rows;
}
function zoneAt(zones,u){
 return zones.find(z=>u>=z.from-eps&&u<=z.to+eps);
}
function interval(zones,a,b){
 const within=zones.filter(z=>z.to>a.u&&z.from<b.u);
 const marks=within.flatMap(z=>[z.from,z.to]).filter(x=>x>a.u&&x<b.u);
 const boundaries=marks.filter((x,i)=>!i||!near(x,marks[i-1]));
 const complete=zoneAt(within,a.u)&&zoneAt(within,b.u)&&within.every((z,i)=>!i||near(within[i-1].to,z.from));
 let kind='unknown';
 if(complete){
  if(within.length===1)kind='inside';
  else if(within.every(z=>z.id))kind=within.every(z=>z.id===within[0].id)?'zone':'room';
 }
 const step=b.u-a.u;
 return {a:a.u,b:b.u,step,pier:step-(a.width+b.width)/2,kind,boundaries};
}
function describe(h,r){
 const w=h.walls[r.wall],level=h.c.level,base=(r.floor-1)*level;
 const zones=h.c.rooms.filter(z=>z.floor===r.floor&&z.wall===r.wall).sort((a,b)=>a.from-b.from);
 const row=w.openings.filter(o=>o.u>=r.from&&o.u<=r.to&&Math.floor(o.b/level)===r.floor-1).sort((a,b)=>a.u-b.u);
 const wins=row.filter(o=>o.kind==='window');
 r.windows=wins.map(o=>{
  const left=o.u-o.width/2-r.from,right=r.to-o.u-o.width/2,edge=Math.min(left,right);
  return {u:o.u,width:o.width,height:o.t-o.b,left,right,edge,relative:edge/o.width,
   nearest:['left','right'].filter(k=>near(k==='left'?left:right,edge))};
 });
 const steps=[],breaks=[];
 for(let i=1;i<row.length;i++){
  const a=row[i-1],b=row[i];
  if(a.kind!=='window'||b.kind!=='window'){
   breaks.push({a:a.u,b:b.u,reason:'door'});continue;
  }
  const sill=Math.min(a.b,b.b),cut=blocked(w,sill,0,h.r.roofGap);
  if(cut&&cut[1]>a.u+eps&&cut[0]<b.u-eps){
   breaks.push({a:a.u,b:b.u,reason:'roof',sill:sill-base,cut});continue;
  }
  steps.push(interval(zones,a,b));
 }
 steps.forEach((s,i)=>{
  const l=steps[i-1],r=steps[i+1];
  s.before=l?.b===s.a?l.step:null;
  s.after=r?.a===s.b?r.step:null;
  s.excess=s.before===null||s.after===null?null:s.step-(s.before+s.after)/2;
 });
 r.left.stepAfter=steps.length&&row[0].u===steps[0].a?steps[0].step:null;
 r.right.stepBefore=steps.length&&row.at(-1).u===steps.at(-1).b?steps.at(-1).step:null;
 r.steps=steps;r.breaks=breaks;
 return r;
}
export function boundaries(h){
 return h.storeys.map(({floor})=>{
  const rows=contour(h,floor).map(r=>describe(h,r));
  for(const {right:c} of rows){
   c.stepDelta=c.stepBefore===null||c.stepAfter===null?null:c.stepAfter-c.stepBefore;
  }
  return rows;
 });
}
export function boundaryImage(h,row){
 const w=h.walls[row.wall],{floor,from,to}=row,H=h.c.level,base=(floor-1)*H;
 const zones=h.c.rooms.filter(z=>z.wall===w.index&&z.floor===floor);
 const line=(u,y,v,t,color)=>'<path d="M'+u+' '+y+'L'+v+' '+t+'" stroke="'+color+'" stroke-width=".025"/>';
 let body='<rect x="'+from+'" width="'+(to-from)+'" height="'+H+'" fill="#efe9e0"/>';
 for(const z of zones)for(const u of [z.from,z.to])if(u>from+eps&&u<to-eps)body+=line(u,0,u,H,'#cc5e29');
 if(w.join&&w.join.floors===floor-1){
  const pts=w.join.top.map(([u,t])=>u+','+(H+base-t));
  body+='<polygon points="'+[w.join.from+','+H,...pts,w.join.to+','+H].join(' ')+'" fill="#88766c"/>';
 }
 for(const o of w.openings){
  if(o.u<from||o.u>to||Math.floor(o.b/H)!==floor-1)continue;
  body+='<rect x="'+(o.u-o.width/2)+'" y="'+(H+base-o.t)+'" width="'+o.width+'" height="'+(o.t-o.b)+
   '" fill="'+(o.kind==='window'?'#a1c6d3':'#796a61')+'"/>';
 }
 for(const s of row.steps){
  const ink={room:'#b63d0a',unknown:'#777777',zone:'#715293',inside:'#0a675d'}[s.kind];
  body+='<g data-step="'+s.kind+'">'+line(s.a,-.15,s.b,-.15,ink)+line(s.a,-.26,s.a,0,ink)+line(s.b,-.26,s.b,0,ink)+
   '<text x="'+((s.a+s.b)/2)+'" y="-.29" font-size=".26" text-anchor="middle" fill="'+ink+'">'+s.step.toFixed(2)+'</text></g>';
 }
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+[from-.05,-.65,to-from+.1,H+.7].join(' ')+'">'+body+'</svg>';
}
