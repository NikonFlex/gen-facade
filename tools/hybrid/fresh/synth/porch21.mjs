import {hex,validScale} from './primitives21.mjs';
// gf#831. Front of geometryOnly is always (0,0) → (width,0).
import {DEFAULT_MIN_HEIGHT,DEFAULT_MIN_WIDTH} from './wing-links.mjs';
import {stairSpec} from './approach.mjs';

export const ids=Object.freeze([74,75,76,77,78,79,80,81,82,83,84,85,86,87,88]);
const eps=1e-8,signs=[-1,1];
const supportSize=.12,supportInset=supportSize,skin=.08,gableRise=.42;
const gap=.04,soffitGap=.14;
const palette={main:'#d8caba',trim:'#ede3d2',roof:'#474e58',accent:'#997052',plinth:'#716b64'};
const near=(x,y)=>Math.abs(x-y)<eps;
const span=(a,b)=>[Math.min(a,b),Math.max(a,b)];
const extent=(points,k)=>[Math.min(...points.map(p=>p[k])),Math.max(...points.map(p=>p[k]))];
const overlaps=([a,b],[c,d])=>a<d-eps&&c<b-eps;
const collides=(a,b)=>a.every((axis,i)=>overlaps(axis,b[i]));
const bounds=p=>[extent(p.points,0),extent(p.points,1),[p.z,p.z+p.depth]];
const rect=([a,b],[y,t])=>[[a,y],[b,y],[b,t],[a,t]];
const strip=(line,t)=>[...line.map(([x,y])=>[x,y-t]),...line.map(([x,y])=>[x,y]).reverse()];

function solid({center:[x,y,z],size:[w,h,d],angle=0}){
 const c=Math.abs(Math.cos(angle)),s=Math.abs(Math.sin(angle));
 const a=(c*w+s*d)/2,b=(c*d+s*w)/2;
 return [[x-a,x+a],[y-h/2,y+h/2],[z-b,z+b]];
}

function context(h,w,opts){
 const {scale=1,color}=opts;
 if(!validScale(scale))return;
 const {minWidth=DEFAULT_MIN_WIDTH,minHeight=DEFAULT_MIN_HEIGHT}=h.c.passageSize??{};
 const opening=w.openings.findIndex(o=>o.kind==='entry'),door=w.openings[opening];
 const deck=h.decks?.find(d=>d.original&&d.wall===0&&d.kind==='entry');
 if(!door||!deck||!near(door.b,0)||!near(deck.base,0)||door.width<minWidth||
    door.t<minHeight||Math.abs(door.u-deck.u)+door.width/2>deck.span/2-.1+eps)return;
 const st=stairSpec(h);
 if(!near(st.x,deck.u)||!near(st.depth,deck.projection)||!near(h.landing,deck.span))return;
 const blocks=h.platforms.map(solid);
 for(const [a,z,b,v,height] of h.c.site?.obstacles??[])blocks.push([[a,b],[-h.c.base,height-h.c.base],[z,v]]);
 function piece(points,[z,end],role='trim'){
  const paint=[color,h.colors?.[role],h.c.colors?.[role]].find(hex)??palette[role];
  return {points,z,depth:end-z,color:paint,opening};
 }
 const limit=Math.min(h.c.site?.depth??Infinity,-(h.c.plot?.bounds[1]??-Infinity));
 return {h,w,door,deck,st,scale,blocks,piece,limit,minWidth,minHeight};
}

function free(ctx,box){
 const [[a,b],,[z,v]]=box;
 return a>=0&&b<=ctx.w.length&&z>=0&&v<=ctx.limit+eps&&!ctx.blocks.some(q=>collides(box,q));
}

function fits(ctx,p){
 const box=bounds(p),[x,y]=box;
 if(!free(ctx,box)||!(p.depth>0&&y[0]>=-ctx.h.c.base-eps&&y[1]>y[0]))return false;
 if(p.z>eps)return true;
 return !ctx.w.openings.some(o=>overlaps(x,[o.u-o.width/2,o.u+o.width/2])&&
  overlaps(y,[o.b-gap,o.t+gap]));
}

// A continuation is exact only where the roof is invariant along the extrusion.
function wallProfile(w,a,b){
 const height=x=>{
  const i=w.top.findIndex(([u])=>u>=x);
  const [u,y]=w.top[i], [v,z]=w.top[i-1];
  return y+(x-u)*(z-y)/(v-u);
 };
 if(a<=0||b>=w.length)return [];
 return [[a,height(a)],...w.top.filter(([u])=>u>a+eps&&u<b-eps),[b,height(b)]];
}
function continuation({h,w,piece},[a,b],depth,t){
 if(h.c.floors!==1||h.planes.some(([,slope])=>Math.abs(slope)>eps))return [];
 const line=wallProfile(w,a,b);
 if(!line.length)return [];
 return [piece(strip(line,t),[0,depth],'roof')];
}

function hip({piece,scale},[a,b],depth,y){
 // Gable clipped by the forward plane. Midpoint sampling only on its sloped run.
 const x=(a+b)/2,rise=gableRise*scale,run=.7*depth,t=skin*scale;
 const count=Math.ceil(rise/.012),start=depth-run;
 const roof=(line,z,end)=>piece([[a,y],[b,y],...line],[z,end],'roof');
 const edge=y+t,peak=edge+rise;
 const parts=[roof([[b,edge],[x,peak],[a,edge]],0,start)];
 for(let i=0;i<count;i++){
  const k=(i+.5)/count,cap=peak-k*rise,dx=k*(b-a)/2;
  parts.push(roof([[b,edge],[x+dx,cap],[x-dx,cap],[a,edge]],
   start+run*i/count,start+run*(i+1)/count));
 }
 return parts;
}

function supports({piece,scale,st},id,offset,y){
 const parts=[],t=supportSize*scale;
 for(const sign of signs){
  const u=st.x+sign*offset,pair=[u-t/2,u+t/2];
  if(id===78){
   const z=st.depth-supportInset;
   parts.push(piece(rect(pair,[0,y]),[z-t/2,z+t/2]));
  }else{
   // Corbel courses grow towards the roof. Their back faces touch the wall.
   for(let i=0;i<5;i++){
    const end=y-(4-i)*t;
    parts.push(piece(rect(pair,[end-t,end]),[0,t*(i+1)]));
   }
  }
 }
 return parts;
}

function canopy(ctx,id){
 const {h,door,deck,scale:s,piece,st}=ctx;
 if(deck.cover||h.c.canopy||h.balcony)return [];
 const x=st.x,shift=Math.abs(door.u-x);
 let half=Math.max(st.width/2,shift+door.width/2)+.16*s;
 const passage=shift+Math.max(door.width,h.c.site?.width??0)/2;
 const offset=Math.max(st.width/2-supportInset,passage+.05+supportSize*s/2);
 if(id===77||id===78){
  const outer=offset+supportSize*s/2;
  if(outer>deck.span/2-gap+eps)return [];
  half=Math.max(half,outer+gap);
 }
 const a=x-half,b=x+half,t=skin*s,y=door.t+soffitGap;
 const depth=id<=77 ? .92*s : st.depth+.21*s;
 if(h.decks.some(d=>d.floor>1&&overlaps([a,b],extent(d.pts,0))&&overlaps([0,depth],extent(d.pts,1).map(z=>-z).reverse())))return [];
 if(id===81)return continuation(ctx,[a,b],depth,t);
 if(id===80)return hip(ctx,[a,b],depth,y);
 if(id===77||id===78){
  return [piece(rect([a,b],[y,y+t]),[0,depth],'roof'),...supports(ctx,id,offset,y)];
 }
 const line=profile(id,[a,b],y+t,s);
 return [piece(strip(line,t),[0,depth],'roof')];
}

function profile(id,[a,b],y,s){
 const x=(a+b)/2;
 if(id===75)return [[a,y],[x,y+gableRise*s],[b,y]];
 if(id===76){
  const f=.35*s,r=((b-x)**2+f*f)/(2*f);
  return Array.from({length:25},(_,i)=>{
   const u=a+i*(b-a)/24;
   return [u,y+f-r+Math.sqrt(r*r-(x-u)**2)];
  });
 }
 // Drain sideways so both surfaces remain planes in the prism contract.
 return [[a,y+(b-a)*(id===74 ? .025 : .16)],[b,y]];
}

function roofClear({w,blocks,door},parts,id){
 if(!parts.length)return false;
 const [[a,b],[low]]=bounds(parts[0]);
 if(a<w.margins[0]||b>w.length-w.margins[1]||low<door.t+gap)return false;
 const high=Math.max(...parts.map(p=>bounds(p)[1][1]));
 // At a gable the cover can rise above the eaves without crossing the roof.
 if(id!==81&&high>extent(wallProfile(w,a,b),1)[0]-gap)return false;
 const depth=Math.max(...parts.map(p=>p.z+p.depth));
 return !blocks.some(q=>collides([[a,b],[0,low],[0,depth]],q));
}

function side(ctx,sign,ramp){
 const {h,deck,scale:s,st,piece}=ctx;
 const start=st.x+sign*deck.span/2,base=h.c.base;
 const tread=st.tread*s,run=ramp?base*8:(st.risers-1)*tread;
 const width=Math.min(st.depth,.75+.2*s);
 const z=[st.depth-width,st.depth],end=start+sign*run;
 const exit=Math.max(width,h.c.site?.width??0);
 const box=[span(start,end+sign*exit),[-base,Math.max(2,ctx.minHeight)],z];
 if(width<ctx.minWidth||!free(ctx,box))return [];
 if(ramp){
  const points=[[start,-base],[end,-base],[start,0]];
  return [piece(sign>0?points:points.reverse(),z,'accent')];
 }
 return Array.from({length:st.risers-1},(_,i)=>{
  const x=start+sign*tread*i;
  return piece(rect(span(x,x+sign*tread),[-base,-st.rise*(i+1)]),z,'plinth');
 });
}

function wingWalls({h,st,door,deck,piece,scale}){
 const top=door.t+soffitGap;
 return signs.map(sign=>{
  const x=st.x+sign*deck.span/2;
  const wall=rect(span(x,x+sign*.14*scale),[-h.c.base,top]);
  return piece(wall,[0,st.depth],'main');
 });
}

// Split at the actual post faces before rounding the rail elevation.
// On each span the end slices are half as long, preserving both end
// heights and bounding the error along z by half a vertical increment.
function railSpan({h,st,piece},u,[start,end],post){
 const t=u[1]-u[0],run=end-start;
 const height=z=>h.r.rail-(z-st.depth)*st.rise/st.tread;
 const n=Math.ceil(run*st.rise/st.tread/.012);
 return Array.from({length:n+1},(_,i)=>{
  const top=height(start+run*i/n),low=post?-h.c.base:top-t;
  const z=start+run*Math.max(0,i-.5)/n;
  const next=start+run*Math.min(n,i+.5)/n;
  return piece(rect(u,[low,top]),[z,next]);
 });
}

function handrails(ctx){
 const {st,scale}=ctx,t=.055*scale,out=[];
 if(!(st.tread>=2*t-eps&&st.rise>0&&st.risers>=2))return [];
 // Snap near-tangent end posts to a common face rather than leave a sliver.
 const footPost=near(st.tread,2*t)?st.foot-st.tread+t:st.foot-t;
 for(const sign of signs){
  const x=st.x+sign*st.width/2,u=span(x,x+sign*t);
  for(let i=1;i<st.risers;i++){
   const start=st.depth+(i-1)*st.tread;
   const end=i===st.risers-1?footPost:st.depth+i*st.tread;
   out.push(...railSpan(ctx,u,[start,start+t],true));
   if(end>start+t+eps)out.push(...railSpan(ctx,u,[start+t,end],false));
  }
  out.push(...railSpan(ctx,u,[footPost,st.foot],true));
 }
 return out;
}

function overlays({h,st,scale:s,piece}){
 // An overlay raises the first step and reduces the last rise.
 const t=Math.min(.006*s,h.r.step-st.rise);
 if(t<=eps)return [];
 return Array.from({length:st.risers-1},(_,i)=>{
  const y=-st.rise*(i+1),start=st.depth+st.tread*i;
  return piece(rect([st.x-st.width/2,st.x+st.width/2],[y,y+t]),[start,start+st.tread],'accent');
 });
}

export {buildPorch as build};
function buildPorch(h,w,id,opts={}){
 if(!ids.includes(id)||w?.index!==0||!h?.c||!h.r||!w.openings?.length||!h.platforms?.length)return [];
 const ctx=context(h,w,opts??{});
 if(!ctx)return [];
 let parts;
 if(id<=81){
  parts=canopy(ctx,id);
  if(!roofClear(ctx,parts,id))return [];
 }else if(id===88){
  parts=side(ctx,1,true);
  if(!parts.length)parts=side(ctx,-1,true);
 }else if(id<=84){
  parts=[];
  for(const sign of id===84?signs:[id===82?-1:1]){
   const flight=side(ctx,sign,false);
   if(!flight.length)return [];
   parts.push(...flight);
  }
 }else parts=id===86?wingWalls(ctx):id===85?handrails(ctx):overlays(ctx);
 return parts.every(p=>fits(ctx,p))?parts:[];
}
