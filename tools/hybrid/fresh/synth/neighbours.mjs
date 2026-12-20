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
export function neighbours(h){
 const c=h.c;
 check(Array.isArray(c.neighbours)&&c.neighbours.length<=64,'список до 64 зданий');
 if(!c.neighbours.length)return;
 check(c.plot,'нужны границы участка');
 const volumes=masses(c),windows=[];
 for(const w of h.walls){
  const {point,normal}=basis(w);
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
   const own=[h,...h.blocks].some(b=>blockHit(b,[p[0],height,-p[1]],[normal[0],0,-normal[1]],first?.distance??Infinity));
   windows.push({wall:w.index,index,floor,room:room?.id??null,use:room?.use??null,height,first,highest,own});
  }
 }
 h.metrics.neighbours={volumes,windows};
}
