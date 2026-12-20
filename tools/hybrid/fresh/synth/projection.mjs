import {requireRule} from './rules.mjs';
import {signedArea} from './wings.mjs';
// D91 / gf#787, вопрос 62. Проекции выступов (крылья и эркер стандартного bay)
// на балконы. Только планиметрия и фактические высоты, без догадок об огибании.
const AREA_EPS=1e-8;
const TOUCH_EPS=1e-7;
const ADJACENT_GAP=.05;

const cross=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
const copy=pts=>pts.map(p=>[p[0],p[1]]);


const areaOf=pts=>Math.abs(signedArea(pts));
const ccw=pts=>signedArea(pts)<0?pts.slice().reverse():pts.slice();

// Keep the part of an ordered polygon where f(p) <= 0.
function clip(poly,f){
 const out=[];
 if(!poly.length)return out;
 for(let i=0;i<poly.length;i++){
  const a=poly[i],b=poly[(i+1)%poly.length],fa=f(a),fb=f(b);
  const ina=fa<=0,inb=fb<=0;
  if(ina)out.push(a);
  if(ina!==inb){
   const t=fa/(fa-fb);
   out.push([a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t]);
  }
 }
 return out;
}

// Both polygons are convex (wing rectangle, bay trapezoid, deck rectangle).
function intersectConvex(a,b){
 let out=ccw(a);
 const clipPoly=ccw(b);
 for(let i=0;i<clipPoly.length&&out.length;i++){
  const p=clipPoly[i],q=clipPoly[(i+1)%clipPoly.length];
  out=clip(out,pt=>-cross(p,q,pt));
  if(out.length<3)return [];
 }
 return out;
}

function overlapArea(a,b){
 const poly=intersectConvex(a,b);
 if(poly.length<3)return 0;
 const area=areaOf(poly);
 return area>AREA_EPS?area:0;
}

function pointSegment(p,a,b){
 const dx=b[0]-a[0],dy=b[1]-a[1],len=dx*dx+dy*dy;
 const t=len?Math.max(0,Math.min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/len)):0;
 return Math.hypot(p[0]-(a[0]+dx*t),p[1]-(a[1]+dy*t));
}
function onSegment(a,b,p){
 return Math.abs(cross(a,b,p))<=1e-9&&p[0]>=Math.min(a[0],b[0])-1e-9&&p[0]<=Math.max(a[0],b[0])+1e-9&&
  p[1]>=Math.min(a[1],b[1])-1e-9&&p[1]<=Math.max(a[1],b[1])+1e-9;
}
function segmentsIntersect(a,b,c,d){
 const o1=cross(a,b,c),o2=cross(a,b,d),o3=cross(c,d,a),o4=cross(c,d,b);
 if(((o1>0&&o2<0)||(o1<0&&o2>0))&&((o3>0&&o4<0)||(o3<0&&o4>0)))return true;
 return onSegment(a,b,c)||onSegment(a,b,d)||onSegment(c,d,a)||onSegment(c,d,b);
}
function polygonDistance(a,b){
 let best=Infinity;
 for(let i=0;i<a.length;i++){
  const a1=a[i],a2=a[(i+1)%a.length];
  for(let j=0;j<b.length;j++){
   const b1=b[j],b2=b[(j+1)%b.length];
   if(segmentsIntersect(a1,a2,b1,b2))return 0;
   best=Math.min(best,
    pointSegment(a1,b1,b2),pointSegment(a2,b1,b2),
    pointSegment(b1,a1,a2),pointSegment(b2,a1,a2));
  }
 }
 return best;
}

// Highest point of min(planes) over the footprint. The roof is concave in plan,
// so the maximum can sit on a hidden ridge or hip inside the polygon.
export function peakHeight(planes,poly){
 let max=-Infinity;
 for(let i=0;i<planes.length;i++){
  const [a,b,d]=planes[i];
  let cell=poly;
  for(let j=0;j<planes.length&&cell.length;j++){
   if(i===j)continue;
   const [e,f,g]=planes[j];
   cell=clip(cell,p=>a*p[0]+b*p[1]+d-(e*p[0]+f*p[1]+g));
  }
  for(const p of cell)max=Math.max(max,a*p[0]+b*p[1]+d);
 }
 return max;
}

export function bayPlan(c){
 const b=c.bay,check=(ok,m)=>requireRule(ok,'Выступ · '+m);
 check(c.plan==='bay'&&c.points===null&&c.recess===null,'нужен план с гранёным выступом');
 check(b&&typeof b==='object'&&Object.keys(b).every(k=>['left','right','faceLeft','faceRight','depth'].includes(k)),'поля');
 const {left,right,faceLeft=left,faceRight=right,depth}=b,w=c.width,y=1-depth/c.depth;
 check([left,right,faceLeft,faceRight,depth].every(Number.isFinite)&&depth>=.5&&depth<=c.depth-.5&&
  left>=.5&&right<=w-.5&&left<=faceLeft&&faceLeft+.5<=faceRight&&faceRight<=right,'положение основания, торца или глубина');
 return [[0,0],[1,0],[1,y],[right/w,y],[faceRight/w,1],[faceLeft/w,1],[left/w,y],[0,y]];
}

// Rear trapezoid between two collinear shoulders of a rectangular body.
function standardBay(h){
 const p=h?.pts;
 if(!Array.isArray(p)||p.length!==8)return null;
 const [a,b,c,d,e,f,g,k]=p,eq=(x,y)=>Math.abs(x-y)<TOUCH_EPS;
 if(!eq(a[1],b[1])||!eq(a[0],k[0])||!eq(b[0],c[0])||!eq(c[1],d[1])||
  !eq(d[1],g[1])||!eq(g[1],k[1])||!eq(e[1],f[1])||!(a[1]<c[1]&&c[1]<e[1])||
  !(a[0]<g[0]&&g[0]<=f[0]&&f[0]<e[0]&&e[0]<=d[0]&&d[0]<b[0]))return null;
 return {polygon:p.slice(3,7),walls:[3,4,5],host:[2,6]};
}

const sortedWalls=list=>[...new Set(list)].sort((a,b)=>a-b);
const integerFloors=count=>Array.from({length:Math.max(0,count|0)},(_,i)=>i+1);

export function projection(h){
 const c=h?.c??{},r=h?.r??{};
 const level=Number.isFinite(c.level)?c.level:0;
 const slab=Number.isFinite(r.slab)?r.slab:0;
 const rail=Number.isFinite(r.rail)?r.rail:0;
 const floorsTotal=Number.isInteger(c.floors)?c.floors:0;
 const protrusions=[];
 const add=(polygon,planes,fields)=>protrusions.push({
  ...fields,polygon:copy(polygon),area:areaOf(polygon),
  vertical:{bottom:0,top:peakHeight(planes,polygon)},nearest:null
 });
 const blocks=Array.isArray(h?.blocks)?h.blocks:[];
 for(const block of blocks){
  const polygon=block.pts;
  if(!Array.isArray(polygon)||polygon.length<3)continue;
  const floors=integerFloors(block.floors);
  const planes=Array.isArray(block.planes)&&block.planes.length?block.planes:[[0,0,floors.length*level]];
  add(polygon,planes,{
   id:'wing-'+block.id,kind:'wing',block:block.id,
   floors,walls:sortedWalls(block.walls??[]),host:[block.wall]
  });
 }
 const bay=standardBay(h);
 if(bay){
  const polygon=bay.polygon;
  const planes=Array.isArray(h?.planes)&&h.planes.length?h.planes:[[0,0,floorsTotal*level]];
  add(polygon,planes,{
   id:'bay',kind:'bay',block:null,
   floors:integerFloors(floorsTotal),walls:bay.walls,host:bay.host
  });
 }
 const balconies=[];
 const excluded=['veranda','terrace','porch'];
 for(const d of Array.isArray(h?.decks)?h.decks:[]){
  if(!(d.floor>1)||d.across!==undefined)continue;
  if(excluded.includes(d.kind)||excluded.includes(d.type))continue;
  if(!Array.isArray(d.pts)||d.pts.length<3)continue;
  const base=Number.isFinite(d.base)?d.base:(d.floor-1)*level;
  const polygon=copy(d.pts);
  balconies.push({
   id:d.id,deck:d.id,wall:d.wall,floor:d.floor,
   polygon,area:areaOf(polygon),
   vertical:{bottom:base,top:base+rail,slab:[base-slab,base]},
   nearest:null
  });
 }
 const pairs=[];
 const configurations={overlap:0,adjacent:0,'same-side':0,'different-sides':0};
 const relationships={sameSide:0,differentSides:0};
 for(const p of protrusions)for(const b of balconies){
  const area=overlapArea(p.polygon,b.polygon);
  const overlap=area>0;
  const distance=overlap?0:polygonDistance(p.polygon,b.polygon);
  const touch=distance<=TOUCH_EPS;
  const adjacent=distance<=ADJACENT_GAP+1e-12;
  const floors=p.floors.filter(f=>f===b.floor);
  const sides=sortedWalls([...p.walls,b.wall]);
  const sameSide=p.walls.includes(b.wall)||p.host.includes(b.wall);
  const relationship=sameSide?'same-side':'different-sides';
  const from=Math.max(p.vertical.bottom,b.vertical.slab[0]);
  const to=Math.min(p.vertical.top,b.vertical.top);
  const height=to-from;
  const vertical=height>AREA_EPS
   ?{overlap:true,from,to,height,relation:'overlap'}
   :{overlap:false,from:null,to:null,height:0,relation:b.vertical.slab[0]>=p.vertical.top-1e-9?'above':'below'};
  // Overlap and adjacency are proven by geometry. A corner contact on another
  // side stays different-sides + adjacent; it is never reported as wrapping.
  const configuration=overlap?'overlap':adjacent?'adjacent':sameSide?'same-side':'different-sides';
  const [a,end]=b.polygon,dx=end[0]-a[0],dy=end[1]-a[1],span=Math.hypot(dx,dy);
  const u=q=>((q[0]-a[0])*dx+(q[1]-a[1])*dy)/span;
  const strip=clip(clip(p.polygon,q=>-u(q)),q=>u(q)-span);
  const xs=strip.map(u),width=Math.max(0,Math.max(...xs)-Math.min(...xs));
  const planes=p.kind==='bay'?h.planes:blocks.find(v=>v.id===p.block).planes;
  const peak=width>TOUCH_EPS?(planes?.length?peakHeight(planes,strip):p.vertical.top):null;
  const elevation={width,peak,overlap:peak!==null&&peak>from+TOUCH_EPS};
  const pair={elevation,slabClearance:overlap?b.vertical.slab[0]-p.vertical.top:null,protrusion:p.id,balcony:b.id,floors,sides,sameSide,relationship,vertical,
   plan:{overlap,adjacent,touch,area, distance},configuration};
  pairs.push(pair);
  configurations[configuration]++;
  if(sameSide)relationships.sameSide++;else relationships.differentSides++;
  if(p.nearest===null||distance<p.nearest.distance)p.nearest={balcony:b.id,distance};
  if(b.nearest===null||distance<b.nearest.distance)b.nearest={protrusion:p.id,distance};
 }
 let nearest=null;
 for(const pair of pairs)if(nearest===null||pair.plan.distance<nearest.distance)
  nearest={protrusion:pair.protrusion,balcony:pair.balcony,distance:pair.plan.distance};
 return {
  adjacencyTolerance:ADJACENT_GAP,
  protrusions,balconies,pairs,
  summary:{
   protrusions:protrusions.length,balconies:balconies.length,pairs:pairs.length,
   configurations,relationships,nearest
  }
 };
}

// A floor slice and a superimposed plan have different meanings.
export function projectionImage(h,floor=0){
 requireRule(Number.isInteger(floor)&&floor>=0&&floor<=h.c.floors,'Выступ · этаж');
 const {protrusions,balconies}=h.metrics.projection;
 const poly=(pts,color,edge,opacity=1)=>'<polygon points="'+pts.join(' ')+'" fill="'+color+'" stroke="'+edge+'" fill-opacity="'+opacity+'" stroke-width=".08"/>';
 const outline=h.storeys[Math.max(floor-1,0)].pts;
 let body=poly(outline,'#e7eee8','#425d55');
 for(const p of protrusions)if(!floor||p.floors.includes(floor))body+=poly(p.polygon,'#ebc08a','#965020');
 for(const b of balconies)if(!floor||b.floor===floor)body+=poly(b.polygon,'#167c9a','#115d79',.6);
 const {left,width,depth}=h.extent,front=Math.min(0,...balconies.flatMap(b=>b.polygon.map(p=>p[1])));
 const box=[left-.6,-depth-.6,width+1.2,depth-front+1.2];
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+box.join(' ')+'"><g transform="scale(1 -1)">'+body+'</g></svg>';
}
