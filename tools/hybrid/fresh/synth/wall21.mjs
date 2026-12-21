// gf#827. All distances in metres. Only additive relief below the eaves.
export const ids=Object.freeze([1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20]);
const eps=1e-8,gap=.02;
const rect=(a,b,y,t)=>[[a,y],[b,y],[b,t],[a,t]];
const hex=c=>typeof c==='string'&&/^#[a-f0-9]{6}$/i.test(c);
const same=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1])<eps;
const height=(h,w)=>Math.min((w.floors??h.c.floors)*h.c.level,...w.top.map(p=>p[1]));

function paint(h,id,color){
 const role=id===8?'plinth':[18,19].includes(id)?'accent':'trim';
 const fallback={plinth:'#877967',accent:'#994c33',trim:'#4a3524'};
 return [color,h.colors?.[role],h.c.colors?.[role],h.colors?.trim,h.c.colors?.trim].find(hex)??fallback[role];
}

function local(w){
 const dx=(w.end[0]-w.start[0])/w.length,dy=(w.end[1]-w.start[1])/w.length;
 return ([x,y])=>{
  x-=w.start[0];y-=w.start[1];
  return [dx*x+dy*y,dy*x-dx*y];
 };
}

// Clip an edge to the depth strip, then reserve room for its own projecting trim.
// At a convex turn the two outward half-strips diverge from their common edge.
function obstacle([a,z],[b,v],reach){
 if(Math.max(z,v)<-reach||Math.min(z,v)>2*reach)return null;
 if(Math.abs(v-z)<eps)return [Math.min(a,b)-reach,Math.max(a,b)+reach];
 const at=d=>a+(b-a)*Math.max(0,Math.min(1,(d-z)/(v-z)));
 const l=at(-reach),r=at(2*reach);
 return [Math.min(l,r)-reach,Math.max(l,r)+reach];
}
function exclusions(h,w,s){
 const project=local(w),reach=Math.max(.16,.26*s),cuts=[];
 for(const other of h.walls){
  if(other.index===w.index)continue;
  const a=project(other.start),b=project(other.end);
  if((same(w.start,other.end)||same(w.end,other.start))&&Math.max(a[1],b[1])<eps)continue;
  const cut=obstacle(a,b,reach);
  if(cut)cuts.push([...cut,-Infinity,Infinity]);
 }
 if(w.join)cuts.push([w.join.from-reach,w.join.to+reach,-Infinity,Infinity]);
 for(const d of h.decks??[]){
  const screens=(h.screens??[]).filter(p=>p.deck===d.id);
  const top=d.cover?h.c.level:Math.max(h.r.rail+.05,...screens.map(p=>p.height));
  const points=d.pts.map(project);
  for(const [i,p] of points.entries()){
   const cut=obstacle(p,points[(i+1)%points.length],reach);
   if(cut)cuts.push([...cut,d.base-h.r.slab-gap,d.base+top+gap]);
  }
 }
 return cuts;
}
function clearances(h,w,s){
 const cuts=exclusions(h,w,s);
 const items=h.metrics?.details?.[w.index]?.items;
 for(const [i,o] of w.openings.entries()){
  const {u,width,b,t}=items?.[i]?.outer??o;
  cuts.push([u-width/2-gap,u+width/2+gap,b-gap,t+gap]);
 }
 return cuts.sort((a,b)=>a[0]-b[0]);
}
function free({cuts,L},y,t){
 let left=0;
 const spans=[];
 for(const [a,b,low,high] of cuts){
  if(low>=t||high<=y||b<=left||a>=L)continue;
  if(a>left+eps)spans.push([left,a]);
  left=Math.max(left,b);
 }
 if(left<L-eps)spans.push([left,L]);
 return spans;
}
function repeat([a,b],pitch,draw){
 const count=Math.max(1,Math.floor((b-a)/pitch)),step=(b-a)/count;
 for(let i=0;i<count;i++)draw(a+step*(i+.5),step,i);
}
function timber(c){
 const {id,s,H,level,box}=c;
 const width=.16*s,rows=[[0,width]];
 for(let y=level;y<H-eps;y+=level)rows.push([y-width/2,y+width/2]);
 rows.push([H-width,H]);
 for(const [i,[low,high]] of rows.entries()){
  if(id===2){
   for(const [a,b] of free(c,low,high))if(b-a>=width)box(a,b,[low,high],.025);
  }else if(i){
   const y=rows[i-1][1];
   for(const span of free(c,y,low))timberBay(c,span,[y,low],width);
  }
 }
}
function timberBay(c,[a,b],row,width){
 const {s,id,box}=c;
 if(b-a<width+2*gap)return;
 if(b-a<3*width){
  if(id===1)box((a+b-width)/2,(a+b+width)/2,row,.025);
  return;
 }
 const n=Math.max(1,Math.round((b-a-width)/(1.4*s))),pitch=(b-a-width)/n;
 for(let i=0;i<=n;i++){
  const x=a+i*pitch;
  if(id===1)box(x,x+width,row,.025);
  else if(i<n&&pitch-width>=.48*s)brace(c,[x+width,x+pitch,i],row);
 }
}

// Horizontal cuts at the ends. Split the counter-brace on the two long
// edges of the continuous member, so both faces remain in the same plane.
function brace({id,s,add},[a,b,i],[y,t]){
 const x=(a+b)/2;
 const k=.14*s*Math.hypot(1,(b-a)/(t-y)),run=b-a-k;
 const rising=[[a,y],[a+k,y],[b,t],[b-k,t]];
 if(id===3&&i%2)return add(rising.map(([u,v])=>[a+b-u,v]).reverse(),.025);
 add(rising,.025);
 if(id===3)return;
 const mid=(y+t)/2,dy=k*(t-y)/(2*run);
 add([[b-k,y],[b,y],[x+k/2,mid],[x,mid-dy]],.025);
 add([[a+k,t],[a,t],[x-k/2,mid],[x,mid+dy]],.025);
}
function pilasters(c){
 const {s,H,id,box}=c;
 for(const span of free(c,0,H)){
  if(span[1]-span[0]<.55*s)continue;
  repeat(span,2.4*s,x=>{
   const strip=(r,y,t,d)=>box(x-r*s,x+r*s,[y,t],d);
   if(id===5)strip(.175,.25*s,H-.25*s,.04);
   if(id===6){
    strip(.225,0,.1*s,.1);
    strip(.20,.1*s,.25*s,.07);
   }
   if(id===7){
    strip(.19,H-.25*s,H-.17*s,.06);
    strip(.21,H-.17*s,H-.09*s,.08);
    strip(.225,H-.09*s,H,.11);
   }
  });
 }
}
function corners(c){
 const {h,w,s,H,id,L,box}=c;
 const width=(id===8 ? .6 : .18)*s;
 if(L<2*width+gap)return;
 for(const right of [false,true]){
  const other=h.walls.find(v=>right?same(w.end,v.start):same(w.start,v.end));
  if(!other||other.length<2*width+gap)continue;
  const top=Math.min(H,height(h,other)-(w.inset??0));
  const neighbour={cuts:clearances(h,other,s),L:other.length};
  const fits=(side,end)=>free(side,0,top).some(([a,b])=>b-a>=width&&(end?b===side.L:a===0));
  if(!fits(c,right)||!fits(neighbour,!right))continue;
  const edge=(size,y,t,d)=>box(right?L-size:0,right?L:size,[y,t],d);
  if(id===9)edge(width,0,top,.045);
  else{
   const n=Math.round(top/(.3*s)),step=top/n;
   for(let i=0;i<n;i++)edge((i%2===Number(right) ? .6 : .4)*s,i*step+.005*s,(i+1)*step-.005*s,.03);
  }
 }
}
function cornice(c){
 const {w,s,add,H}=c;
 // The whole profile is cut together, including at a change of roof slope.
 for(const [left,right] of free(c,H-.29*s,Infinity)){
  if(right-left<.25*s)continue;
  for(let i=1;i<w.top.length;i++){
   const [u,y]=w.top[i-1],[v,t]=w.top[i];
   const a=Math.max(left,u),b=Math.min(right,v);
   if(b-a<1e-6)continue;
   const at=x=>y+(t-y)*(x-u)/(v-u);
   const p=at(a),q=at(b);
   for(const [lo,hi,d] of [[.29,.23,.08],[.23,.09,.145],[.09,0,.22]]){
    add([[a,p-lo*s],[b,q-lo*s],[b,q-hi*s],[a,p-hi*s]],d);
   }
  }
 }
}
function courses(c){
 const {id,H,level,s,box}=c;
 const profile=(base,rows)=>{
  const t=base+rows.at(-1)[0]*s;
  for(const [a,b] of free(c,base,t)){
   if(b-a<.25*s)continue;
   let y=base;
   for(const [end,d] of rows){
    box(a,b,[y,base+end*s],d);
    y=base+end*s;
   }
  }
 };
 if(id===10)for(let y=level;y<H-eps;y+=level)profile(y-.12*s,[[.18,.06],[.24,.095]]);
 if(id===11)cornice(c);
 if(id===12)profile(0,[[.11,.095],[.16,.065]]);
 if(id===14)for(let y=0;y+level<=H+.2+eps;y+=level){
  profile(y+.28*level,[[.025,.04],[.075,.025],[.1,.04]]);
 }
}

function frame({s,box},[x,pitch],[y,t]){
 const a=x-pitch*.4,b=x+pitch*.4,r=.065*s;
 box(a,b,[y,y+r],.045);
 box(a,b,[t-r,t],.045);
 box(a,a+r,[y+r,t-r],.045);
 box(b-r,b,[y+r,t-r],.045);
}
function brick({box,s},x,y){
 box(x-.12*s,x+.12*s,[y,y+.075*s],.045);
}
function insert(c,[x],[y,t]){
 const {s}=c;
 for(let row=-2;row<=2;row++){
  const n=3-Math.abs(row);
  for(let i=0;i<n;i++)brick(c,x+(i-(n-1)/2)*.255*s,(t+y)/2+(row*.09-.0375)*s);
 }
}
function carving({s,add},[x],[y,t]){
 // Eight bevelled leaves with a diamond-shaped boss.
 const centre=(y+t)/2;
 const leaf=[[.095,0],[.22,-.065],[.35,0],[.22,.065]];
 for(let i=0;i<8;i++){
  const a=i*Math.PI/4,u=Math.cos(a)*s,v=Math.sin(a)*s;
  add(leaf.map(([r,d])=>[x+r*u-d*v,centre+r*v+d*u]),.04);
 }
 const r=.075*s;
 add([[x-r,centre],[x,centre-r],[x+r,centre],[x,centre+r]],.065);
}
function panels(c){
 const {id,H,s,level,box}=c;
 const draw=({15:frame,19:insert,20:carving})[id];
 const margin=(id===15 ? .32 : .18)*s;
 for(let base=0;base+level<=H+.2+eps;base+=level){
  const y=base+margin,t=base+level-margin;
  for(const span of free(c,y,t)){
   const width=span[1]-span[0];
   if(id===13){
    if(width>=.36*s)repeat(span,.12*s,x=>box(x-.028*s,x+.028*s,[y,t],.085));
   }else if(width>=.85*s)repeat(span,1.4*s,(...bay)=>draw(c,bay,[y,t]));
  }
 }
}
function eaves(c){
 const {id,H,s,box,add}=c;
 const y=H-.04*s;
 for(const span of free(c,H-.5*s,H)){
  if(span[1]-span[0]<.4*s)continue;
  if(id===18){
   repeat(span,.255*s,(x,pitch)=>{
    brick(c,x,y-.085*s);
    const r=(pitch-.015*s)/2;
    box(x-r,x+r,[y-.27*s,y-.1*s],.024);
    box(x-.06*s,x+.06*s,[y-.255*s,y-.115*s],.055,.024);
   });
   continue;
  }
  repeat(span,.85*s,x=>{
   if(id===17)return box(x-.09*s,x+.09*s,[y-.24*s,y],.245);
   box(x-.17*s,x+.17*s,[y-.09*s,y],.215);
   add([[-.055,-.45],[.055,-.45],[.13,-.09],[-.13,-.09]].map(([u,v])=>[x+s*u,y+s*v]),.135);
  });
 }
}

export function build(h,w,id,opts={}){
 if(!ids.includes(id)||!Array.isArray(w?.openings)||!w.top?.length||!h?.c||!h.walls?.length)return [];
 const s=opts?.scale??1,L=w.length,H=height(h,w),level=h.c.level;
 if(!(s>=.75&&s<=1.25&&L>=.25*s&&level>=2&&H>=level-.2-eps))return [];
 const color=paint(h,id,opts?.color),parts=[];
 const add=(points,d,z=0)=>parts.push({points,z:z*s,depth:d*s,color});
 const box=(a,b,[y,t],d,z)=>add(rect(a,b,y,t),d,z);
 const c={h,w,id,s,L,H,level,add,box,cuts:clearances(h,w,s)};
 if(id<=4)timber(c);
 else if(id>=5&&id<=7)pilasters(c);
 else if(id===8||id===9)corners(c);
 else if([10,11,12,14].includes(id))courses(c);
 else if([16,17,18].includes(id))eaves(c);
 else panels(c);
 return parts;
}
