import {basis} from './decks.mjs';
import {blockHit} from './shade.mjs';
import {requireRule} from './rules.mjs';
const eps=1e-8;
const check=(v,msg)=>requireRule(v,'Соседи · '+msg);
const overlaps=([x,y,u,v],[a,b,c,d])=>x<c&&a<u&&y<d&&b<v;

function masses(c){
 const volumes=[];
 for(const n of c.neighbours){
  check(n&&typeof n==='object'&&Object.keys(n).every(k=>['id','bounds','top'].includes(k)),'поля');
  const {id,bounds,top}=n;
  check(typeof id==='string'&&id.trim()===id&&id.length>0&&id.length<=60&&!volumes.some(v=>v.id===id),'имя');
  check(Array.isArray(bounds)&&bounds.length===4&&bounds.every(x=>Number.isFinite(x)&&Math.abs(x)<=1000),'координаты');
  const [x,y,u,v]=bounds;
  check(u-x>.01&&v-y>.01&&!overlaps(bounds,c.plot.bounds)&&!volumes.some(b=>overlaps(bounds,b.bounds)),'пересечение или размеры');
  if(c.site){
   const {gate,gateWidth,depth}=c.site;
   for(const sign of [-1,1]){
    const a=gate+sign*(gateWidth/2+.05);
    check(!overlaps(bounds,[a-.05,-depth-.1,a+.05,-depth]),'стойка калитки');
   }
  }
  const ends=[y,v].map(t=>-c.base-Math.max(0,t)*c.grade/100),bottom=Math.min(...ends);
  check(Number.isFinite(top)&&top<=500&&top>Math.max(...ends),'верх и рельеф');
  const box={center:[(x+u)/2,(top+bottom)/2,-(y+v)/2],size:[u-x,top-bottom,v-y]};
  volumes.push({id,bounds,top,bottom,box});
 }
 return volumes;
}
// Closed rectangles. A corner or an edge touched by the normal counts.
function distanceTo(p,n,b){
 let lo=0,hi=Infinity;
 for(let i=0;i<2;i++){
  if(Math.abs(n[i])<1e-12){
   if(p[i]<b[i]-eps||p[i]>b[i+2]+eps)return null;
  }else{
   const a=(b[i]-p[i])/n[i],z=(b[i+2]-p[i])/n[i];
   lo=Math.max(lo,Math.min(a,z));hi=Math.min(hi,Math.max(a,z));
  }
 }
 return hi>=lo-eps?lo:null;
}
// Clip the upper solid at the slab before testing its own footprint and roof.
export function houseScreen(h){
 const low=h.c.upper?{pts:h.pts,planes:[[0,0,h.c.level]]}:h;
 const blocks=[low,...h.blocks];
 const upper=h.c.upper&&{pts:h.storeys[1].pts,planes:h.planes};
 return (p,d,limit=Infinity)=>{
  if(blocks.some(b=>blockHit(b,p,d,limit)))return true;
  if(!upper)return false;
  const delta=h.c.level-p[1];
  if(delta>0&&d[1]<=0)return false;
  const start=delta>0?delta/d[1]:0;
  const end=d[1]<0?Math.min(limit,delta/d[1]):limit;
  return end>start&&blockHit(upper,p.map((v,i)=>v+start*d[i]),d,end-start);
 };
}
export function neighbours(h){
 const c=h.c;
 check(Array.isArray(c.neighbours)&&c.neighbours.length<=64,'список до 64 зданий');
 if(!c.neighbours.length)return;
 check(c.plot,'нужны границы участка');
 const volumes=masses(c),windows=[],hit=houseScreen(h);
 for(const w of h.walls){
  const {point,normal}=basis(w),{sector,azimuth}=h.brief.orientation[w.index];
  for(const [index,o] of w.openings.entries()){
   if(o.kind!=='window')continue;
   const p=point(o.u,0),height=(o.b+o.t)/2,floor=1+Math.floor(o.b/c.level);
   const room=c.rooms.find(r=>r.wall===w.index&&r.floor===floor&&o.u>=r.from&&o.u<=r.to);
   const hits=[];
   for(const {id,bounds,top} of volumes){
    const distance=distanceTo(p,normal,bounds);
    if(distance===null)continue;
    hits.push({id,distance,angle:Math.atan2(top-height,distance)*180/Math.PI});
   }
   hits.sort((a,b)=>a.distance-b.distance||b.angle-a.angle);
   const first=hits[0]??null;
   const highest=hits.reduce((a,b)=>b.angle>a.angle?b:a,first);
   const own=hit([p[0],height,-p[1]],[normal[0],0,-normal[1]],first?.distance??Infinity);
   windows.push({wall:w.index,index,floor,sector,azimuth,room:room?.id??null,use:room?.use??null,height,first,highest,own});
  }
 }
 h.metrics.neighbours={volumes,windows};
}

// Schematic markings only. The opaque mass in scene.mjs remains the sole occluder.
export function neighbourFacades({bounds:[x,y,u,v],bottom,top}){
 const height=top-bottom,marks=[];
 if(height<2.4||Math.min(u-x,v-y)<2)return marks;
 const floors=Math.min(3,Math.max(1,Math.round(height/3.2)));
 function face(horizontal,start,end,edge){
  const length=end-start,count=Math.min(8,Math.floor(length/2));
  function mark(a,b,w,h){
   const center=horizontal?[a,b,edge]:[edge,b,a];
   marks.push({center,size:horizontal?[w,h,.01]:[.01,h,w]});
  }
  mark((start+end)/2,top-.12,length,.18);
  for(let i=0;i<count;i++)for(let j=0;j<floors;j++){
   mark(start+length*(i+.5)/count,bottom+height*(j+.52)/floors,1.15,1.32);
  }
 }
 for(const z of [-v-.006,-y+.006])face(true,x,u,z);
 for(const a of [x-.006,u+.006])face(false,-v,-y,a);
 return marks;
}
