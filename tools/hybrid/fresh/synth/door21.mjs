import {hex,validPaint} from './primitives21.mjs';
// One entrance per house (decks.prepareDecks). All dimensions in wall metres.
import {frame} from './details.mjs';
import {blocked} from './wings.mjs';

export const ids=Object.freeze([59,60,61,62,63,64,65,66,67,68,69,70,71,72,73]);
const eps=1e-8;
const fallback={door:'#684635',trim:'#eadfc8',glass:'#476675'};
const tint=(color,target,ratio)=>'#'+color.slice(1).match(/../g).map(pair=>
 Math.round(parseInt(pair,16)*(1-ratio)+target*ratio).toString(16).padStart(2,'0')).join('');

function painter(h,opening,id,opts){
 const role=name=>[h.colors?.[name],h.c?.colors?.[name],h.r?.[name],fallback[name]].find(hex);
 const material=opts.material==null?null:h.coatings?.[opts.material]??
  (opts.material===h.c?.material?h.material:null);
 const paint=opts.color??(hex(material?.color)?material.color:role(id<=67?'door':'trim'));
 const s=opts.scale??1;
 const dark=tint(paint,0,.42),light=tint(paint,255,.32);
 const parts=[];
 function polygon(points,color,z,depth){parts.push({points,z,depth,color,opening})}
 function rect([x,y,r,t],color=paint,z=0,depth=.04*s){
  polygon([[x,y],[r,y],[r,t],[x,t]],color,z,depth);
 }
 return {s,paint,light,dark,glass:role('glass'),rect,polygon,parts,holes:[],face:.036*s,
  sidePaint:id===60?paint:null};
}
const inset=([l,b,r,t],d)=>[l+d,b+d,r-d,t-d];
const area=([l,b,r,t],[x,y,u,v])=>[l+x*(r-l),b+y*(t-b),l+u*(r-l),b+v*(t-b)];
function ring(p,box,width){
 const [x,y,r,t]=box,[a,b,c,d]=inset(box,width);
 const {rect,light,dark,face,s,sidePaint}=p;
 rect([x,y,r,b],dark,face,.012*s);
 rect([x,d,r,t],light,face,.012*s);
 // A horizontal reflection exchanges the jambs but preserves top and bottom.
 rect([x,b,a,d],sidePaint??light,face,.012*s);
 rect([c,b,r,d],sidePaint??dark,face,.012*s);
 return [a,b,c,d];
}
function panel(p,box){
 const inner=ring(p,box,.017*p.s);
 p.rect(inset(inner,.014*p.s),p.light,p.face,.008*p.s);
}
function lights(p,box,n,glazed){
 for(let i=0;i<n;i++){
  const cell=inset(area(box,[i/n,0,(i+1)/n,1]),.008*p.s);
  const inner=ring(p,cell,.022*p.s);
  if(glazed)p.holes.push([...inner,p.glass,.7]);
  else p.rect(inner,p.dark,p.face,.004*p.s);
 }
}
// Cut every insert out of the solid slab, including a separate transom.
// Rectangles are disjoint, so a horizontal sweep needs only their endpoints.
function slab(p,box){
 const [l,b,r,t]=box;
 const levels=[...new Set([b,t,...p.holes.flatMap(a=>[a[1],a[3]])])].sort((a,b)=>a-b);
 for(let i=1;i<levels.length;i++){
  const y=levels[i-1],top=levels[i];
  let x=l;
  const row=p.holes.filter(a=>a[1]<top&&a[3]>y).sort((a,b)=>a[0]-b[0]);
  for(const [a,,c] of row){
   if(a>x+eps)p.rect([x,y,a,top],p.paint,0,p.face);
   x=c;
  }
  if(r>x+eps)p.rect([x,y,r,top],p.paint,0,p.face);
 }
 for(const hole of p.holes)p.rect(hole,hole[4],0,p.face*hole[5]);
}
function panels(p,box,rows){
 for(let i=0;i<2;i++)for(let j=0;j<rows;j++){
  const cell=area(box,[i/2,j/rows,(i+1)/2,(j+1)/rows]);
  panel(p,area(cell,[.1,.09,.9,.91]));
 }
}
function divided(p,box,id,glazed){
 if(id===61){
  const [x,b,,t]=area(box,[.5,0,.5,1]),gap=.006*p.s;
  p.holes.push([x-gap,b,x+gap,t,p.dark,.78]);
 }
 if(glazed)lights(p,area(box,[.05,.72,.95,.96]),id===61?2:1,true);
 panels(p,area(box,[.035,.035,.965,glazed ? .70 : .965]),3);
}
function craftsman(p,box,glazed){
 lights(p,area(box,[.045,2/3,.955,.96]),3,glazed);
 p.rect(area(box,[.03,.62,.97,.65]),p.light,p.face,.048*p.s);
 for(let i=0;i<3;i++)panel(p,area(box,[.055+i*.31,.07,.325+i*.31,.59]));
}
function arched(p,box,glazed){
 const [l,b,r,t]=box,w=r-l,h=t-b,spring=b+.8*h;
 const rise=Math.min(.46*w,.15*h),thick=.032*p.s;
 const arc=x=>spring+rise*Math.sqrt(Math.max(0,1-(2*x-1)**2));
 const count=8,gap=.004*p.s;
 const shades=[tint(p.paint,255,.09),p.paint,tint(p.paint,0,.1)];
 for(let i=0;i<count;i++){
  const a=i/count,c=(i+1)/count,x=l+a*w,u=l+c*w,y=arc(a),v=arc(c);
  p.polygon([[x,y],[u,v],[u,v+thick],[x,y+thick]],p.light,p.face,.018*p.s);
  const middle=i>=2&&i<6,low=middle?spring-.03:b+.02,shade=shades[i%3];
  const dy=gap*(v-y)/(u-x);
  p.polygon([[x+gap,low],[u-gap,low],[u-gap,v-dy],[x+gap,y+dy]],shade,p.face,.01*p.s);
  if(middle)p.rect([x+gap,b+.02,u-gap,b+.55*h],shade,p.face,.01*p.s);
  if(i)p.rect([x-gap,b+.02,x+gap,b+.55*h],p.dark,p.face,.004*p.s);
 }
 p.rect(area(box,[.25,.55,.75,.58]),p.dark,p.face,.02*p.s);
 lights(p,area(box,[.27,.6,.73,.77]),1,glazed);
}
function colonial(p,box,glazed){
 if(glazed)lights(p,area(box,[.05,.59,.95,.94]),3,true);
 for(const x of [.045,.93])p.rect(area(box,[x,.04,x+.025,glazed ? .56 : .96]),p.light,p.face,.014*p.s);
 panels(p,area(box,[.085,.025,.915,glazed ? .56 : .965]),2);
}
function pattern(p,box,id,glazed){
 switch(id){
  case 59: if(glazed)lights(p,area(box,[.2,.51,.8,.93]),1,true);break;
  case 60: case 61: divided(p,box,id,glazed);break;
  case 62:
   for(const a of [0,.8])lights(p,area(box,[a,.015,a+.2,.985]),1,glazed);
   break;
  case 63: craftsman(p,box,glazed);break;
  case 64: lights(p,area(box,[.38,.025,.62,.975]),1,glazed);break;
  case 65: lights(p,area(box,[.12,.58,.88,.94]),1,glazed);break;
  case 66: arched(p,box,glazed);break;
  case 67: colonial(p,box,glazed);break;
 }
}
function leaf(p,opening,id,variant){
 const box=inset(opening,frame.edge),[x,b,r,t]=box;
 const transom=variant==='transom';
 if(id===61&&r-x<1.16-eps||id===62&&r-x<1.42-eps)return;
 let body=box;
 if(transom||id===67){
  const split=Math.max(b+1.9,t-.38*p.s);
  if(t-split<.16*p.s-eps)return;
  lights(p,[x,split,r,t],1,transom);
  body=[x,b,r,split];
 }
 pattern(p,body,id,variant==='glazed');
 slab(p,box);
}

function pull(p,[l,b,r]){
 // Cover the existing vertical grip in core.panes, even at minimum scale.
 const x=l+.78*(r-l)+.0225,y=b+1.145,{s,rect,paint,dark}=p;
 const a=.046*s,h=.27+.06*s;
 if(x+a>r-frame.edge)return;
 rect([x-a,y-h,x+a,y+h],dark,0,.012*s);
 for(const d of [-1,1]){
  const cy=y+d*.22*s;
  rect([x-.018*s,cy-.018*s,x+.018*s,cy+.018*s],paint,.012*s,.06*s);
 }
 rect([x-.019*s,y-.26*s,x+.019*s,y+.26*s],paint,.072*s,.035*s);
}
function surround(p,[x,b,r,t]){
 const {s,rect,paint,light}=p,a=.105*s;
 for(const u of [x-a,r]){
  rect([u,b,u+a,t],paint);
  rect([u+.035*s,b,u+.07*s,t],light,.04*s,.018*s);
 }
 rect([x-a,t,r+a,t+a],paint);
 rect([x-a,t+a,r+a,t+a+.026*s],light,0,.075*s);
}
function portal(p,[x,b,r,t]){
 const {s,rect,polygon,paint,dark,light}=p;
 for(const u of [x-.16*s,r+.16*s]){
  const shaft=.093*s,cap=.14*s;
  rect([u-cap,b,u+cap,b+.19*s],dark,0,.13*s);
  rect([u-shaft,b+.19*s,u+shaft,t-.115*s],paint,0,.096*s);
  for(const d of [-.055,0,.055]){
   const a=u+d*s;
   rect([a-.012*s,b+.22*s,a+.012*s,t-.14*s],light,.096*s,.012*s);
  }
  rect([u-cap,t-.115*s,u+cap,t],light,0,.13*s);
 }
 const l=x-.33*s,u=r+.33*s,m=(x+r)/2,y=t+.155*s;
 rect([l,t,u,y],paint,0,.14*s);
 rect([l-.03*s,y,u+.03*s,y+.045*s],light,0,.18*s);
 polygon([[l,y+.045*s],[u,y+.045*s],[m,t+.43*s]],paint,0,.11*s);
 polygon([[l+.24*s,y+.066*s],[u-.24*s,y+.066*s],[m,t+.377*s]],dark,.11*s,.01*s);
}
const accessories={
 71:{width:.31,height:.19,y:1.88},
 72:{width:.38,height:.36,y:1},
 73:{width:.138,height:.296,y:1.45}
};
function number(p,box){
 const {rect,paint,dark,light,s}=p;
 const ink=parseInt(paint.slice(1,3),16)+2*parseInt(paint.slice(3,5),16)>380?'#151920':'#faf4e5';
 rect(box,dark,0,.018*s);
 rect(inset(box,.009*s),paint,.018*s,.008*s);
 const mark=a=>rect(area(box,a),ink,.026*s,.008*s);
 for(const y of [.15,.46,.77])mark([.19,y,.48,y+.08]);
 mark([.19,.23,.245,.46]);
 mark([.425,.54,.48,.77]);
 mark([.68,.15,.74,.85]);
 mark([.61,.71,.68,.79]);
 for(const x of [.06,.90])rect(area(box,[x,.46,x+.04,.54]),light,.026*s,.006*s);
}
function mailbox(p,box){
 const {rect,paint,light,dark,s}=p;
 rect(box,paint,0,.135*s);
 rect(area(box,[.04,.04,.96,.62]),dark,.135*s,.012*s);
 rect(area(box,[.07,.07,.93,.59]),paint,.147*s,.01*s);
 rect(area(box,[.43,.47,.57,.53]),light,.157*s,.01*s);
 rect(area(box,[.12,.71,.88,.79]),dark,.135*s,.006*s);
 rect(area(box,[0,.82,1,.95]),light,.135*s,.05*s);
}
function intercom(p,box){
 const {rect,paint,dark,light,s}=p;
 rect(box,paint,0,.032*s);
 rect(area(box,[.1,.65,.9,.95]),dark,.032*s,.006*s);
 rect(area(box,[.38,.74,.62,.86]),light,.038*s,.009*s);
 for(const y of [.4,.47,.54])rect(area(box,[.2,y,.8,y+.03]),dark,.032*s,.004*s);
 rect(area(box,[.19,.07,.81,.31]),dark,.032*s,.008*s);
 rect(area(box,[.28,.11,.72,.27]),light,.04*s,.012*s);
}
function accessory(p,[l,b,r],id,side){
 const {width,height,y}=accessories[id],s=p.s;
 const x=side>0?r+.13*s:l-(.13+width)*s;
 const box=[x,b+y-height*s/2,x+width*s,b+y+height*s/2];
 if(id===71)number(p,box);
 if(id===72)mailbox(p,box);
 if(id===73)intercom(p,box);
}

const overlap=(a,b,c,d)=>a<d-eps&&c<b-eps;
function obstruction({center:[x,y,z],size:[a,b,c],angle=0}){
 // Entry wall runs from (0,0) along +X. Enclose rotated decks and screens.
 const co=Math.abs(Math.cos(angle)),si=Math.abs(Math.sin(angle));
 const u=(a*co+c*si)/2,v=(a*si+c*co)/2;
 return [x-u,y-b/2,x+u,y+b/2,z-v,z+v];
}
function obstacles(h,w,index){
 const items=h.metrics?.details?.[w.index]?.items;
 const boxes=(h.platforms??[]).map(obstruction);
 for(const [i,o] of w.openings.entries()){
  if(i===index)continue;
  const outer=items?.[i]?.outer??o;
  boxes.push([outer.u-outer.width/2,outer.b,outer.u+outer.width/2,outer.t,0,Infinity]);
 }
 return boxes;
}
function clear(w,limit,boxes,part){
 const xs=part.points.map(a=>a[0]),ys=part.points.map(a=>a[1]);
 const x=Math.min(...xs),r=Math.max(...xs),b=Math.min(...ys),t=Math.max(...ys);
 if(x<0||r>w.length||b<0||t>limit+eps)return false;
 const join=blocked(w,b,0,0);
 if(join&&overlap(x,r,...join))return false;
 return !boxes.some(([a,y,c,v,z,d])=>overlap(x,r,a,c)&&overlap(b,t,y,v)&&overlap(part.z,part.z+part.depth,z,d));
}
function candidate(p,box,choice,side){
 const {id,variant}=choice;
 if(id<=67)leaf(p,box,id,variant);
 else if(id===68)pull(p,box);
 else if(id===69)surround(p,box);
 else if(id===70)portal(p,box);
 else accessory(p,box,id,side);
 return p.parts.sort((a,b)=>a.z-b.z);
}
export {buildDoor as build};
function buildDoor(h,w,id,opts={}){
 if(!ids.includes(id)||!Array.isArray(w?.openings)||!Array.isArray(h?.decks)||!opts)return [];
 if(w.index!==0)return [];
 const i=w.openings.findIndex(o=>o?.kind==='entry');
 const s=opts.scale??1;
 if(i<0||!validPaint(s,opts.color))return [];
 const {u,b,t,width,panes,variant}=w.openings[i];
 const kind=variant?.kind??variant??'regular';
 if(!['regular','glazed','transom'].includes(kind)||panes!==1)return [];
 const limit=h.c?.level-frame.edge;
 if(![u,b,t,width,limit,w.length].every(Number.isFinite)||width<.8||b!==0||t-b<2||t>limit)return [];
 const box=[u-width/2,b,u+width/2,t];
 if(box[0]<0||box[2]>w.length)return [];
 if(!h.decks.some(d=>d.wall===w.index&&d.kind==='entry'&&d.base===b&&
  Math.abs(d.u-u)+width/2<=d.span/2-.1+eps))return [];
 const boxes=obstacles(h,w,i);
 for(const side of id>=71?[1,-1]:[1]){
  const parts=candidate(painter(h,i,id,opts),box,{id,variant:kind},side);
  if(parts.length&&parts.every(p=>clear(w,limit,boxes,p)))return parts;
 }
 return [];
}
