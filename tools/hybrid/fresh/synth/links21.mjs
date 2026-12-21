import {basis} from './decks.mjs';
import {stairSpec} from './approach.mjs';

export const ids=[106,108];
const eps=1e-8,postPitch=.2;
const left=d=>d.u-d.span/2;
const right=d=>d.u+d.span/2;
const rectangle=([a,b],[y,t])=>[[a,y],[b,y],[b,t],[a,t]];
const section=(a,b,low,high)=>[[a,low(a)],[b,low(b)],[b,high(b)],[a,high(a)]];

// A rectangular shell separates the four exterior strips. Only the corner
// infill reaches outside its strip, into the empty quadrant shared by two faces.
function supported(h){
 const {width,depth,site,plot,neighbours}=h.c;
 const box=[[0,0],[width,0],[width,depth],[0,depth]];
 return !site&&!plot&&!neighbours.length&&!h.blocks.length&&h.walls.length===4&&
  h.pts.every(([x,y],i)=>x===box[i][0]&&y===box[i][1]);
}
function eligible(h,d){
 return !d.cover&&d.across===undefined&&!h.screens.some(s=>s.deck===d.id)&&
  h.walls[d.wall].openings.some(o=>o.kind===d.kind&&Math.abs(o.b-d.base)<eps&&
   Math.abs(o.u-d.u)+o.width/2<=d.span/2-.1+eps);
}
function clear(h,{wall,z=0},[a,b],[y,t]){
 return !h.metrics.details[wall].items.some(({outer:o,parts})=>
  o.u+o.width/2>a+eps&&o.u-o.width/2<b-eps&&o.t>y+eps&&o.b<t-eps&&
  parts.some(q=>q.depth>z+eps));
}
function fitsBase(h,p){
 const {point}=basis(h.walls[p.wall]);
 const xs=p.points.map(([x])=>x),ys=p.points.map(([,y])=>y);
 // The ground is piecewise linear at the street edge. Check both faces
 // of the extrusion, including the part beyond the original wall.
 for(const [x,y] of p.points)for(const z of [p.z,p.z+p.depth]){
  const distance=Math.max(0,point(x,z)[1]);
  if(y<=-h.c.base-distance*h.c.grade/100+eps)return false;
 }
 // Bounding boxes are conservative for the sloping parts. Include jambs
 // and sills, especially at the entrance which previously had no returns.
 return clear(h,p,[Math.min(...xs),Math.max(...xs)],[Math.min(...ys),Math.max(...ys)]);
}
function isolated(h,a,b){
 return h.decks.every(d=>d===a||d===b||![a.wall,b.wall].includes(d.wall)||
  (d.kind==='entry'&&!d.cover&&a.floor>1&&b.floor>1));
}
function style(h,{scale=1,color}){
 if(!Number.isFinite(scale)||scale<.5||scale>2)return null;
 if(color!=null&&(typeof color!=='string'||!/^#[0-9a-f]{6}$/i.test(color)))return null;
 return {rail:h.r.rail,slab:h.r.slab,bar:.07*scale,post:.042*scale,
  trim:color??h.colors?.trim??h.c.colors.trim??'#35424a',accent:color??h.colors?.accent??h.c.colors.accent??'#b5aca0'};
}
function builder(d,s){
 const parts=[];
 function add(points,z,depth,color=s.trim){
  parts.push({wall:d.wall,points,z,depth,color,replacesRail:d.id});
 }
 return {d,s,parts,add};
}
function rail(ctx,[a,b],side=false){
 const {d,s,add}=ctx,{base:y,projection:v}=d;
 const top=y+s.rail,low=top-s.bar/2;
 const across=(span,height,z,depth)=>add(rectangle(span,height),z,depth);
 // On a return, a is the inside-wall coordinate of the post strip.
 if(side)across([a,a+s.bar],[low,low+s.bar],0,b);
 else across([a,b],[low,low+s.bar],v-s.bar,s.bar);
 const length=side?b:b-a,n=Math.max(1,Math.ceil(length/postPitch));
 const offset=(s.bar-s.post)/2;
 for(let i=0;i<n;i++){
  const p=length*(i+.5)/n-s.post/2;
  const x=a+(side?offset:p);
  across([x,x+s.post],[y,low],side?p:v-s.bar+offset,s.post);
 }
}
function end(ctx,atLeft){
 const {d,s}=ctx;
 rail(ctx,[atLeft?left(d):right(d)-s.bar,d.projection-s.bar],true);
}
function corner(h,a,b,s){
 if(a.floor<2||a.floor!==b.floor||(a.wall+1)%4!==b.wall)return [];
 const L=h.walls[a.wall].length,y=a.base,slab=[y-s.slab,y];
 const A=builder(a,s),B=builder(b,s);
 // The entire outer rectangle belongs to A. B's handrail turns back
 // along it and meets A's handrail at the inner face of the latter.
 const limit=L+b.projection;
 A.add(rectangle([right(a),limit],slab),0,a.projection,s.accent);
 B.add(rectangle([0,left(b)],slab),0,b.projection,s.accent);
 rail(A,[left(a),limit]);
 rail(B,[s.bar-a.projection,right(b)]);
 end(A,true);
 end(B,false);
 return [...A.parts,...B.parts];
}
function landing(ctx,atLeft,approach){
 const {d}=ctx;
 end(ctx,atLeft);
 if(d.kind!=='entry')rail(ctx,[left(d),right(d)]);
 else{
  rail(ctx,[left(d),d.u-approach/2]);
  rail(ctx,[d.u+approach/2,right(d)]);
 }
}
function march(ctx,[from,to],rise,count){
 const {d,s,add}=ctx,run=to-from,step=run/count,dh=rise/count;
 const line=x=>d.base+rise*(x-from)/run;
 const bottom=x=>line(x)-s.slab;
 const low=x=>line(x)+s.rail-s.bar/2;
 const sides=[0,d.projection-s.bar];
 const posts=Math.ceil(Math.abs(step)/postPitch);
 for(const z of sides)add(section(Math.min(from,to),Math.max(from,to),low,x=>low(x)+s.bar),z,s.bar);
 for(let i=0;i<count;i++){
  const x=from+i*step,u=from+(i+1)*step,top=d.base+(i+1)*dh;
  const a=Math.min(x,u),b=Math.max(x,u);
  add(section(a,b,bottom,()=>top),0,d.projection,s.accent);
  for(let j=0;j<posts;j++){
   const p=a+(b-a)*(j+.5)/posts-s.post/2;
   const shape=section(p,p+s.post,()=>top,low);
   for(const z of sides)add(shape,z+(s.bar-s.post)/2,s.post);
  }
 }
}
function stair(h,a,b,s){
 if(a.wall!==b.wall||b.floor!==a.floor+1||a.projection!==b.projection)return [];
 const forward=a.u<b.u;
 const from=forward?right(a):left(a),to=forward?left(b):right(b);
 const rise=b.base-a.base,count=Math.ceil(rise/h.r.step),run=(to-from)*(forward?1:-1);
 const tread=run/count;
 if(tread<h.r.tread*.85-eps||tread>h.r.tread*1.2+eps)return [];
 if(!clear(h,a,[Math.min(from,to),Math.max(from,to)],[a.base-s.slab,b.base+s.rail+s.bar]))return [];
 const approach=stairSpec(h).width;
 if(a.kind==='entry'&&a.span<approach+2*s.bar)return [];
 const A=builder(a,s),B=builder(b,s);
 landing(A,forward,approach);
 landing(B,!forward,approach);
 march(A,[from,to],rise,count);
 return [...A.parts,...B.parts];
}

export function linkDecks(h,id,opts={}){
 if(!ids.includes(id)||!h?.decks?.length||!supported(h))return [];
 const s=style(h,opts);
 if(!s)return [];
 const candidates=h.decks.filter(d=>eligible(h,d));
 for(const a of candidates)for(const b of candidates){
  if(a===b||!isolated(h,a,b))continue;
  const parts=id===106?corner(h,a,b,s):stair(h,a,b,s);
  if(parts.length&&parts.every(p=>fitsBase(h,p)))return parts;
 }
 return [];
}
