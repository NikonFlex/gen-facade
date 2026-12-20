import {planSvg} from './sightlines.mjs';
import {basis,footprint,unionArea} from './decks.mjs';
import {signedArea} from './wings.mjs';
import {requireRule} from './rules.mjs';
const eps=1e-8;
export function recessPlan(c){
 const z=c.recess;
 const check=(v,msg)=>requireRule(v,'Углубление · '+msg);
 check(c.plan==='court'&&c.points===null,'выберите двор без пользовательского контура');
 check(z&&typeof z==='object'&&Object.keys(z).every(k=>['left','right','backLeft','backRight','depth'].includes(k)),'поля');
 const {left,right,backLeft=left,backRight=right,depth}=z;
 const w=c.width,d=c.depth;
 check([left,right,depth,backLeft,backRight].every(Number.isFinite)&&depth>=.5&&depth<=d-.5,'глубина и координаты');
 for(const [a,b] of [[left,right],[backLeft,backRight]])
  check(a>=.5&&b<=w-.5&&b-a>=.5,'ширина или край');
 const y=1-depth/d;
 return [[0,0],[1,0],[1,1],[right/w,1],[backRight/w,y],[backLeft/w,y],[left/w,1],[0,1]];
}
const cross=([x,y],[a,b],[u,v])=>(a-x)*(v-y)-(b-y)*(u-x);
// Keep collinear supports, then restore contour order, including wrap-around.
function supports(pts){
 const sorted=pts.map((_,i)=>i).sort((a,b)=>pts[a][0]-pts[b][0]||pts[a][1]-pts[b][1]);
 function chain(indices){
  const out=[];
  for(const i of indices){
   while(out.length>=2&&cross(pts[out.at(-2)],pts[out.at(-1)],pts[i]) < -eps)out.pop();
   out.push(i);
  }
  return out;
 }
 return [...new Set([...chain(sorted),...chain(sorted.reverse())])].sort((a,b)=>a-b);
}
function entrances(h,floor,rows){
 const doors=[];
 for(const r of rows){
  const w=h.walls[r.wall];
  for(const o of w.openings){
   if(o.kind==='window'||Math.floor(o.b/h.c.level)+1!==floor||o.u<r.from||o.u>r.to)continue;
   const d=h.metrics.decks.find(d=>d.floor===floor&&[d,d.other].some(p=>p?.wall===w.index&&Math.abs(p.door.u-o.u)<eps));
   doors.push({wall:w.index,kind:o.kind,u:o.u,point:basis(w).point(o.u,0),deck:d.id});
  }
 }
 return doors;
}
function cavity(h,floor,rows,covers){
 const pts=[rows[0].left.point,...rows.map(r=>r.right.point)];
 const a=pts[0],b=pts.at(-1),mouth=Math.hypot(a[0]-b[0],a[1]-b[1]);
 const depth=Math.max(...pts.map(p=>cross(a,b,p)/mouth));
 const area=-signedArea(pts);
 requireRule(area>0&&depth>0,'Углубление · нарушен обход');
 const covered=Math.min(area,Math.max(0,unionArea(pts,covers)));
 const turns=rows.slice(1).map(r=>r.left.kind);
 const kind=rows.length===2?'corner':rows.length===3&&turns.every(t=>t==='concave')?'recess':'complex';
 const doors=entrances(h,floor,rows);
 const crossings=doors.flatMap((p,i)=>doors.slice(i+1).filter(q=>p.deck===q.deck).map(q=>({deck:p.deck,from:p.point,to:q.point})));
 return {pts,kind,walls:rows.map(r=>r.wall),mouth,depth,area,covered,share:covered/area,doors,crossings};
}
export function projectedCovers(h,floor){
 return h.decks.flatMap(d=>{
  if(d.floor>floor)return [d];
  if(d.floor!==floor||!d.cover)return [];
  return [{...footprint(h.walls[d.wall],d.u,d.span,d.projection*h.c.coverRatio),floor}];
 });
}
export function recesses(h){
 return h.storeys.map(({floor,pts,area})=>{
  const rows=h.metrics.boundaries[floor-1],indices=supports(pts);
  const hullArea=signedArea(indices.map(i=>pts[i]));
  const covers=projectedCovers(h,floor),items=[];
  for(const [i,start] of indices.entries()){
   const end=indices[i+1]??indices[0]+pts.length;
   if(end-start<2)continue;
   const chain=Array.from({length:end-start},(_,i)=>rows[(i+start)%pts.length]);
   items.push(cavity(h,floor,chain,covers));
  }
  requireRule(Math.abs(hullArea-area-items.reduce((s,p)=>s+p.area,0))<1e-6,'Углубление · баланс площади');
  return {floor,hullArea,items};
 });
}
export function recessImage(h,floor){
 const r=h.metrics.recesses[floor-1];
 requireRule(Number.isInteger(floor)&&r,'Углубление · этаж');
 const clip='pocket-'+floor;
 const poly=(pts,fill,attr='')=>'<polygon points="'+pts.join(' ')+'" fill="'+fill+'" '+attr+'/>';
 const line=(a,b,color,width,dash='')=>'<line x1="'+a[0]+'" y1="'+a[1]+'" x2="'+b[0]+'" y2="'+b[1]+'" stroke="'+color+'" stroke-width="'+width+'" stroke-dasharray="'+(dash||'none')+'"/>';
 const edges=r.items.map(q=>poly(q.pts,'#f3d9ac')).join('');
 let s='<defs><clipPath id="'+clip+'">'+edges+'</clipPath></defs>'+edges;
 s+=poly(h.storeys[floor-1].pts,'#e1ede6','stroke="#284b47" stroke-width=".08"');
 s+='<g clip-path="url(#'+clip+')">'+projectedCovers(h,floor).map(c=>poly(c.pts,'#83bdcc')).join('')+'</g>';
 for(const [i,p] of r.items.entries()){
  const a=p.pts[0],b=p.pts.at(-1),x=(a[0]+b[0])/2,y=(a[1]+b[1])/2;
  s+=line(a,b,'#af5a24',.07,'.2 .11');
  for(const path of p.crossings)s+=line(path.from,path.to,'#1756ab',.08,'.13 .08');
  for(const d of p.doors)s+='<circle cx="'+d.point[0]+'" cy="'+d.point[1]+'" r=".13" fill="#1756ab"/>';
  s+='<g transform="translate('+x+' '+y+') scale(1 -1)"><circle r=".24" fill="#874622"/><text y=".11" fill="white" text-anchor="middle" font-size=".32">'+(i+1)+'</text></g>';
 }
 return planSvg(h.extent,s);
}
