import {hex,validPaint} from './primitives21.mjs';
// Front yard in (u, outward z). The terrain in scene.mjs is flat here.
import {stairSpec} from './approach.mjs';

export const ids=Object.freeze(Array.from({length:26},(_,i)=>149+i));
const eps=1e-8;
const palette={
 wood:'#925f3e',bark:'#604633',leaf:'#507844',light:'#85a556',dark:'#285d48',
 stone:'#938980',pale:'#c4bcb0',metal:'#48565b',soil:'#715440',sand:'#bd9468',
 brick:'#b76445',flower:'#e89642',white:'#eee9d9',green:'#70944d'
};
const range=n=>Array.from({length:n},(_,i)=>i);
const rectangle=([a,b,c,d])=>[[a,b],[c,b],[c,d],[a,d]];
function extent(points){
 const xs=points.map(p=>p[0]),zs=points.map(p=>p[1]);
 return [Math.min(...xs),Math.min(...zs),Math.max(...xs),Math.max(...zs)];
}
function platform({center:[x,,z],size:[w,,d],angle=0}){
 const c=Math.abs(Math.cos(angle)),s=Math.abs(Math.sin(angle));
 const a=(w*c+d*s)/2,b=(d*c+w*s)/2;
 return [x-a,z-b,x+a,z+b];
}
function route(h){
 if(h.c.site)return h.metrics?.approach;
 const stairs=stairSpec(h),{x,foot}=stairs;
 const depth=-(h.c.plot?.bounds[1]??-8);
 if(depth<=foot+1||depth>20||x<.9||x>h.c.width-.9)return null;
 return {stairs,site:{depth,gate:x,gateWidth:1.6,obstacles:[]},
  paving:[rectangle([x-.5,foot,x+.5,depth])]};
}
function layout(h,w){
 const r=route(h);
 if(!r)return null;
 const {site:{depth,gate,gateWidth,obstacles},paving,stairs}=r;
 const blocks=[...h.platforms.map(platform),...obstacles,
  ...h.decks.map(d=>extent(d.pts.map(([x,y])=>[x,-y]))),
  ...(h.c.neighbours??[]).map(({bounds:[a,b,c,d]})=>[a,-d,c,-b])];
 for(const o of w.openings){
  if(o.kind!=='window'&&o.b<h.c.level)blocks.push([o.u-o.width/2,0,o.u+o.width/2,stairs.foot]);
 }
 if(!h.c.site){
  const [a,b,c,d]=extent(paving[0]);
  if(blocks.some(([x,z,u,v])=>a<u-eps&&c>x+eps&&b<v-eps&&d>z+eps))return null;
 }
 const left=gate-gateWidth/2,right=gate+gateWidth/2;
 const reserved=[...blocks,...paving.map(extent),[left-.12,depth-.25,right+.12,depth]];
 return {depth,left,right,width:w.length,paving,stairs,blocks,reserved};
}
// Subtract the projections of occupied rectangles from one horizontal strip.
function free([a,b,c,d],blocks,gap=.04){
 let spans=[[a,c]];
 for(const [x,z,u,v] of blocks){
  if(b>=v+gap-eps||d<=z-gap+eps)continue;
  spans=spans.flatMap(([l,r])=>[[l,Math.min(r,x-gap)],[Math.max(l,u+gap),r]])
   .filter(([l,r])=>r-l>eps);
 }
 return spans;
}
function painter(h,opts,tints){
 const parts=[],base=h.c.base;
 const trim=[h.colors?.trim,h.c.colors?.trim,palette.metal].find(hex);
 const colors={...palette,trim,...tints};
 function add([x,z,u,v],[b,t],key,profile){
  const shape=profile??rectangle([0,0,1,1]);
  const points=shape.map(([a,y])=>[x+a*(u-x),b+y*(t-b)-base]);
  parts.push({points,z,depth:v-z,color:opts.color??colors[key]});
 }
 return {parts,add};
}
const bevel=[[0,0],[1,0],[1,.75],[.91,1],[.09,1],[0,.75]];
const crown=[[.25,0],[.75,0],[1,.32],[.9,.78],[.58,1],[.3,.96],[.06,.7],[0,.28]];
const peak=[[0,0],[1,0],[.5,1]];
const boulder=[[.08,0],[.87,0],[1,.5],[.68,1],[.19,.82],[0,.4]];

function surface({width,depth,reserved,add,s,id,material}){
 const apron=id===159;
 const start=apron?0:1,end=apron?Math.min(depth-.3,.82*s):depth-.3;
 if(end<=start)return;
 const rows=apron?1:Math.ceil((end-start)/(.85*s));
 const soil=['soil','sand'].includes(material)?material:null;
 for(const j of range(rows)){
  const b=start+(end-start)*j/rows,d=start+(end-start)*(j+1)/rows;
  for(const [l,r] of free([.08,b,width-.08,d],reserved)){
   if(r-l<.24)continue;
   const n=Math.ceil((r-l)/((apron?1.1:id===149?2.4:1.65)*s));
   for(const i of range(n)){
    const a=l+(r-l)*i/n,c=l+(r-l)*(i+1)/n;
    const key=apron?'pale':id===149?(j%2?'green':'light'):soil??((i+j)%3?'soil':'sand');
    const joint=apron ? .006:0;
    add([a+joint,b,c-joint,d],[0,(apron ? .06:id===149 ? .035:.018)*s],key,apron?bevel:null);
   }
  }
 }
}

// A convex paving polygon contains a whole rectangular course if it contains
// both end sections. Union the safe spans before filling to avoid double tiles.
function section(poly,z){
 const xs=[];
 for(const [i,[x,b]] of poly.entries()){
  const [u,d]=poly[(i+1)%poly.length];
  if(Math.abs(z-b)<eps)xs.push(x);
  if((z-b)*(z-d)<0)xs.push(x+(u-x)*(z-b)/(d-b));
 }
 return [Math.min(...xs),Math.max(...xs)];
}
function courses(polys,b,d){
 const spans=polys.map(poly=>{
  const [x,u]=section(poly,b),[a,c]=section(poly,d);
  return [Math.max(a,x),Math.min(c,u)];
 }).filter(([x,u])=>u-x>eps).sort((a,b)=>a[0]-b[0]);
 const result=[];
 for(const [x,u] of spans){
  const last=result.at(-1);
  if(last&&x<=last[1])last[1]=Math.max(last[1],u);
  else result.push([x,u]);
 }
 return result;
}
const finishes={
 160:[.32,.22,'stone',bevel],161:[.72,.72,'pale'],162:[.51,.34,'stone',boulder],
 163:[.14,.12,'pale',crown],164:[3,.16,'wood'],165:[.26,.13,'brick',bevel]
};
function tiles({add,id,s,bed},[l,r],[b,d],j){
 const [length,,key,profile]=finishes[id],pitch=length*s;
 const seam=.004*s;
 let x=l,i=0;
 while(x<r-.035){
  const split=(id===165||id===160)&&j%2&&!i;
  const variation=(id===162||id===163) ? .68+.11*((j*7+i*3)%6):1;
  const u=Math.min(r,x+pitch*(split ? .5:variation));
  const top=(id===163 ? .022+.004*((j+i)%3):.036)*s;
  add([x+seam,b+seam,u-seam,d-seam],[bed,top],key,profile);
  x=u;i++;
 }
}
function path(ctx){
 const {id,s,depth,paving,stairs,blocks}=ctx;
 const start=stairs.foot,n=Math.ceil((depth-start)/(finishes[id][1]*s));
 const cuts=[...range(n+1).map(j=>start+(depth-start)*j/n),
  ...paving.flatMap(poly=>poly.map(p=>p[1]))].sort((a,b)=>a-b);
 let j=0;
 for(const [i,b] of cuts.entries()){
  const d=cuts[i+1];
  if(!d||d-b<.025*s)continue;
  j++;
  for(const [x,u] of courses(paving,b,d)){
   for(const span of free([x,b,u,d],blocks,0))tiles(ctx,span,[b,d],j);
  }
 }
}

// Object recipes use local metres about the centre of a reserved footprint.
const footprints={
 151:[2.1,1.42],152:[2.2,1.6],153:[1.65,1.25],154:[2.45,1.8],155:[.94,.8],
 156:[1.7,1],157:[2.96,.68],158:[1.52,.88],172:[2,.95],173:[.82,.82],174:[1.8,.66]
};
export function gardenSize(id,s){
 if(!Object.hasOwn(footprints,id)||!Number.isFinite(s)||s<=0)throw new RangeError('Размер объекта двора');
 return footprints[id].map(a=>a*s);
}
function place({depth,width,reserved,s,id}){
 const [w,d]=gardenSize(id,s);
 const near=id>=172?1:1.55;
 for(let z=near;z+d<=depth-.3;z+=.25){
  const spans=free([.12,z,width-.12,z+d],reserved,.16);
  const slot=spans.find(([l,r])=>r-l>=w);
  if(slot)return [(slot[0]+slot[1])/2,z+d/2];
 }
 return null;
}
// Shorter outer slices give the crown volume in oblique views.
function foliage(part,[w,b,t,d],key,profile){
 part([-w,b,w,t],[-d*.48,d*.48],key,profile);
 const low=b+(t-b)*.12,high=t-(t-b)*.14;
 part([-.71*w,low,.57*w,high],[-d,-d*.48],key,profile);
 part([-.55*w,low,.76*w,high],[d*.48,d],key==='dark'?'leaf':'light',profile);
}
function tree(id,part){
 const birch=id===153;
 const stem={151:.55,152:2.1,153:1.45,154:1.22,155:.38}[id];
 const r=birch ? .08:.115;
 part([-r,0,r,stem],[-r,r],birch?'white':'bark');
 if(birch)for(const j of range(6)){
  const x=j%2?-.08:-.02,y=.15+.21*j;
  part([x,y,x+.095,y+.045],[r,r+.01],'bark');
 }
 if(id===151){
  for(const [j,w] of [1.05,.84,.62].entries()){
   const y=stem+j*.92;
   foliage(part,[w,y,y+.92,w*.67],j===1?'leaf':'dark',
    j===2?peak:[[0,0],[1,0],[.64,1],[.36,1]]);
  }
 }else if(id===155){
  foliage(part,[.47,stem,4.4,.4],'dark',[[.23,0],[.77,0],[1,.29],[.5,1],[0,.29]]);
 }else{
  const [w,d]=footprints[id].map(a=>a/2);
  const top={152:3.26,153:4.15,154:3.45}[id];
  foliage(part,[w,stem,top,d],birch?'light':id===152?'dark':'leaf',crown);
  if(id===152)part([-.56,top,.72,top+.51],[-.5,.5],'leaf',crown);
 }
}
function planting(id,part){
 if(id===158){
  part([-.76,0,.22,.71],[-.44,.44],'stone',boulder);
  part([.25,0,.76,.35],[-.21,.34],'pale',boulder);
 }else if(id===157){
  for(const j of range(4)){
   const a=-1.48+j*.74;
   part([a+.31,0,a+.43,.16],[-.09,.09],'bark');
   part([a,.16,a+.74,1.18],[-.34,.34],j%2?'leaf':'dark',bevel);
  }
 }else{
  part([-.85,0,.08,.72],[-.45,.5],'leaf',crown);
  part([.08,0,.85,.58],[-.5,.31],'light',crown);
 }
}
function flowers(id,part){
 const pot=id===173,top=pot ? .66:.24,r=pot ? .41:1,d=pot ? .41:.475;
 if(pot){
  part([-r,0,r,.56],[-d,d],'brick',[[.15,0],[.85,0],[1,1],[0,1]]);
  part([-r,.56,r,top],[-d,d],'trim');
 }else{
  for(const z of [-d,d-.07])part([-r,0,r,top],[z,z+.07],'stone');
  for(const x of [-r,r-.07])part([x,0,x+.07,top],[-d+.07,d-.07],'stone');
  part([-.93,0,.93,top],[-d+.07,d-.07],'soil');
 }
 const n=pot?3:7;
 for(const i of range(n)){
  const x=(i-(n-1)/2)*.25,y=top+.18+.09*(i%3);
  part([x-.02,top,x+.02,y],[-.02,.02],'leaf');
  part([x-.11,y,x+.11,y+.18],[-.1,.1],i%2?'white':'flower',crown);
 }
}
function bench(part){
 for(const x of [-.7,.6]){
  part([x,0,x+.1,.4],[-.29,.29],'metal');
  part([x,.46,x+.1,.94],[-.33,-.27],'metal');
 }
 for(const i of range(4)){
  const z=-.33+i*.17;
  part([-.9,.4,.9,.46],[z,z+.15],'wood');
 }
 for(const y of [.57,.78])part([-.9,y,.9,y+.16],[-.27,-.21],'wood');
}
function object(ctx){
 const p=place(ctx);
 if(p)objectAt(ctx,p);
}
export function gardenObject(h,{x,z,id,s},tints){
 const {parts,add}=painter(h,{},tints);
 objectAt({id,s,add},[x,z]);
 return parts;
}
function objectAt({id,s,add},[x,z]){
 function part([a,y,u,t],[b,d],key,profile){
  add([x+a*s,z+b*s,x+u*s,z+d*s],[y*s,t*s],key,profile);
 }
 if(id<=155)tree(id,part);
 else if(id<=158)planting(id,part);
 else if(id===174)bench(part);
 else flowers(id,part);
}

function panel({id,s,add},[a,c],[b,d]){
 if(id===168){
  for(const j of range(5)){
   const y=j*.25*s,n=Math.ceil((c-a)/(.6*s))+j%2;
   for(const i of range(n)){
    const x=a+(c-a)*i/n,u=a+(c-a)*(i+1)/n;
    add([x+.005,b,u-.005,d],[y,y+.25*s],(i+j)%3?'stone':'pale',bevel);
   }
  }
  add([a,b,c,d],[1.25*s,1.34*s],'trim');
  return;
 }
 const wood=id===166,n=Math.ceil((c-a)/((wood ? .17:.14)*s));
 for(const y of [.3,.97])add([a,b,c,(b+d)/2],[y*s,(y+.08)*s],wood?'bark':'metal');
 for(const i of range(n)){
  const x=a+(i+.5)*(c-a)/n,r=(wood ? .39:.12)*(c-a)/n;
  add([x-r,(b+d)/2,x+r,d],[.08*s,1.23*s],wood?'wood':'trim',
   wood?[[0,0],[1,0],[1,.94],[.5,1],[0,.94]]:null);
 }
}
function fence(ctx){
 const {width,depth,s,add,reserved}=ctx;
 const b=depth-.19*s,d=depth-.02;
 for(const [l,r] of free([.08,b,width-.08,d],reserved)){
  if(r-l<.68*s)continue;
  const n=Math.ceil((r-l)/(2.3*s)),post=.12*s;
  for(const j of range(n+1)){
   const x=l+(r-l-post)*j/n;
   add([x,b,x+post,d],[0,1.41*s],'trim',bevel);
   if(j<n)panel(ctx,[x+post,l+(r-l-post)*(j+1)/n],[b,d]);
  }
 }
}

// Both leaves are open 90 degrees. Keep the centre clear at every height.
function leaves({add,s,depth},[a,c],height){
 const t=.09*s,h=height*s,z=depth-.03;
 for(const x of [a-t,c]){
  add([x,z-t,x+t,z],[0,h+.14*s],'trim');
  const end=z-t,start=end-(c-a)/2;
  for(const y of [.12*s,h-.09*s])add([x,start,x+t,end],[y,y+t],'metal');
  const n=Math.ceil((end-start)/(.18*s));
  for(const i of range(n)){
   const b=start+(end-start)*i/n;
   add([x,b,x+t,b+.73*(end-start)/n],[.21*s,h-.09*s],'wood');
  }
 }
}
function wicket(ctx){
 const {left,right,depth,s,blocks,paving}=ctx;
 const start=depth-.03-.09*s-(right-left)/2;
 if(start<0||left<.09*s||right+.09*s>ctx.width)return;
 const avoid=[...blocks,...paving.map(extent)];
 for(const x of [left-.09*s,right]){
  if(!free([x,start,x+.09*s,depth],avoid,0).some(([a,c])=>c-a>=.09*s-eps))return;
 }
 leaves(ctx,[left,right],1.28);
}
function driveway(ctx){
 const {depth,width,reserved,add,id,s}=ctx;
 const start=depth-5.2;
 if(start<.45)return;
 const slot=free([.1,start,width-.1,depth],reserved,.15).find(([a,c])=>c-a>=3.2);
 if(!slot)return;
 const x=(slot[0]+slot[1])/2;
 if(id===170)return leaves(ctx,[x-1.45,x+1.45],1.65);
 add([x-1.45,start,x+1.45,depth],[0,.045*s],'stone');
 for(const a of [-1.4,1.32])add([x+a,start,x+a+.08,depth],[.045*s,.05*s],'white');
 for(const a of [-1.05,.43])add([x+a,start+.35,x+a+.62,start+.54],[.045*s,.16*s],'pale',bevel);
}
export {buildGarden as build};
function buildGarden(h,w,id,opts={}){
 if(!ids.includes(id)||!w||w.index!==0||w!==h?.walls?.[0]||!h.c||!h.r||
    !Array.isArray(w.openings)||!w.openings.some(o=>o.kind==='entry')||
    !Array.isArray(h.platforms)||!Array.isArray(h.decks)||
    w.start?.[0]!==0||w.start[1]!==0||w.end?.[1]!==0||w.end[0]!==h.c.width||
    !Number.isFinite(h.c.base)||!Number.isFinite(w.length)||!opts)return [];
 const s=opts.scale??1;
 if(!validPaint(s,opts.color))return [];
 const yard=layout(h,w);
 if(!yard)return [];
 const ctx={bed:h.c.site ? .007:0,...yard,...painter(h,opts),s,id,material:opts.material};
 if(id<=150||id===159)surface(ctx);
 else if(id<=158||id>=172)object(ctx);
 else if(id<=165)path(ctx);
 else if(id<=168)fence(ctx);
 else if(id===169)wicket(ctx);
 else driveway(ctx);
 return ctx.parts;
}
