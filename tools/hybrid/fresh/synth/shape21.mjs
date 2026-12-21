import {validScale} from './primitives21.mjs';
// gf#828. Convex sections in wall coordinates (u, y), metres, CCW.
import {frame} from './details.mjs';
import {blocked,signedArea} from './wings.mjs';
import {screenClear} from './decks.mjs';

export const ids=[22,23,24,25,26,27,28,29,31,32,33,34,36];
export function glass(parts){
 return parts.reduce((s,p)=>p.glass===true?s+Math.abs(signedArea(p.points)):s,0);
}

const eps=1e-8;
const rect=(l,b,r,t)=>[[l,b],[r,b],[r,t],[l,t]];
const prism=(points,z,depth,color)=>({points,z,depth,color});
const bounds=points=>{
 const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);
 return {l:Math.min(...xs),r:Math.max(...xs),b:Math.min(...ys),t:Math.max(...ys)};
};
function arc(u,y,a,b,half=false){
 return Array.from({length:half?25:48},(_,i)=>{
  const angle=i*Math.PI/24;
  return [u+a*Math.cos(angle),y+b*Math.sin(angle)];
 });
}

// Half-plane clipping keeps a narrow ellipse convex even when the frame
// is thicker than the local radius of curvature at its poles.
function clip(poly,distance){
 const out=[];
 let p=poly.at(-1);
 for(const q of poly){
  const a=distance(p),b=distance(q);
  if(a>eps&&b< -eps||a< -eps&&b>eps){
   const f=a/(a-b);
   out.push([p[0]+f*(q[0]-p[0]),p[1]+f*(q[1]-p[1])]);
  }
  if(b>=-eps)out.push(q);
  p=q;
 }
 return out;
}
function inset(poly,margin){
 let result=poly;
 for(const [i,[x,y]] of poly.entries()){
  const [u,v]=poly[(i+1)%poly.length],dx=u-x,dy=v-y;
  const offset=margin*Math.hypot(dx,dy);
  result=clip(result,([a,b])=>dx*(b-y)-dy*(a-x)-offset);
 }
 return result;
}

function cells(poly,count,bar,min){
 const {l,r}=bounds(poly),width=(r-l-(count-1)*bar)/count;
 if(!(width>=min))return [];
 const parts=[];
 for(let i=0;i<count;i++){
  const start=l+i*(width+bar);
  const cell=clip(clip(poly,([x])=>x-start),([x])=>start+width-x);
  const {b,t}=bounds(cell);
  if(t-b<min||signedArea(cell)<min*min)return [];
  parts.push(cell);
 }
 return parts;
}

function glazed(poly,count,z,s){
 const lights=cells(inset(poly,s.edge),count,s.bar,s.min);
 if(!lights.length)return [];
 return [prism(poly,z,.012,s.trim),
  ...lights.map(p=>({...prism(p,z+.012,.006,s.glass),glass:true}))];
}

function grouped(o,count,z,s){
 const {u,b,t,width}=o;
 const units=cells(rect(u-width/2,b,u+width/2,t),count,s.bar,s.min+2*s.edge);
 return units.flatMap(p=>glazed(p,1,z,s));
}

function surround(l,b,r,t,e){
 return [rect(l,b,l+e,t),rect(r-e,b,r,t),rect(l+e,b,r-e,b+e),rect(l+e,t-e,r-e,t)];
}

// The recess is measured from the front of the new surround. Its four
// sides and mullions share edges with the glazing, never its volume.
function reveal(o,id,z,s){
 const {u,b,t,width}=o,l=u-width/2,r=u+width/2;
 const step=(id===33 ? .03 : .075)*s.scale,e=step+s.edge;
 const depth=.006+(id===33 ? .045 : .14)*s.scale;
 if(t-b<=2*e||width<=2*e)return [];
 const lights=cells(rect(l+e,b+e,r-e,t-e),o.panes,s.bar,s.min);
 if(!lights.length)return [];
 const parts=surround(l+step,b+step,r-step,t-step,s.edge).map(p=>prism(p,z,.03,s.trim));
 for(const p of surround(l,b,r,t,step))parts.push(prism(p,z,depth,s.main));
 for(const [i,p] of lights.entries()){
  const x=bounds(p).l;
  if(i)parts.push(prism(rect(x-s.bar,b+e,x,t-e),z,.024,s.trim));
  parts.push({...prism(p,z,.006,s.glass),glass:true});
 }
 return parts;
}

function height(top,x){
 const i=top.findIndex(([u],j)=>j>0&&u>=x);
 if(i<1||x<top[0][0])return -Infinity;
 const [a,b]=top[i-1],[u,v]=top[i];
 return b+(v-b)*(x-a)/(u-a);
}
function available(h,w,{l,r,b,t},opening){
 if(l<0||r>w.length||b<0||t<=b||r<=l)return false;
 const gap=h.r?.roofGap??.16;
 const samples=[l,r,...w.top.map(p=>p[0]).filter(x=>x>l&&x<r)];
 if(!samples.every(x=>height(w.top,x)>=t+gap))return false;
 const span=blocked(w,b,0,gap);
 if(span&&l<span[1]&&r>span[0])return false;
 if(h.screens?.length&&!screenClear(h,w,{u:(l+r)/2,width:r-l,b,t}))return false;
 return !w.openings.some((o,j)=>j!==opening&&o.b<t&&o.t>b&&o.u+o.width/2>l&&o.u-o.width/2<r);
}

// Translate the actual roof segments down together until the highest
// point hits the lintel. No horizontal shelf or invented ridge.
function sloped(h,w,o,id){
 const kind=w.roof??h.c.roof;
 if(kind!=='gable'&&!(kind==='shed'&&id===26))return [];
 if(o.b<((w.floors??h.c.floors)-1)*h.c.level)return [];
 const {u,width,b,t}=o,l=u-width/2,r=u+width/2;
 const roof=[[l,height(w.top,l)],...w.top.filter(([x])=>x>l&&x<r),[r,height(w.top,r)]];
 if(roof.length!==(id===26?2:3))return [];
 const peak=Math.max(...roof.map(p=>p[1]));
 if(id===27&&(peak-roof[0][1]<.04||peak-roof[2][1]<.04))return [];
 if(id===26&&Math.abs(roof[0][1]-roof[1][1])<.04)return [];
 const head=roof.reverse().map(([x,y])=>[x,t-(peak-y)]);
 if(head.some(([,y])=>y-b<.25))return [];
 return [[l,b],[r,b],...head];
}

function outline(h,w,o,id){
 const {u,b,t,width}=o,a=width/2,l=u-a,r=u+a,y=(b+t)/2,d=(t-b)/2;
 switch(id){
  case 22:{
   const rise=Math.min(a,d);
   return [[l,b],[r,b],...arc(u,t-rise,a,rise,true)];
  }
  case 23:{
   const radius=Math.min(a,t-b);
   return arc(u,y-radius/2,radius,radius,true);
  }
  case 24:return arc(u,y,Math.min(a,d),Math.min(a,d));
  case 25:return arc(u,y,a,d);
  case 26:case 27:return sloped(h,w,o,id);
  case 28:return [[l,b],[r,b],[u,t]];
  default:return [];
 }
}

// An unbound overlay needs its own free strip. Limit it to a full gable
// on an exterior supporting line, away from wings and folded profiles.
function gable(h,w,id,s){
 if(!Array.isArray(h.pts)||!w.start||!w.end||!Number.isFinite(h.eaves))return [];
 const z=.003;
 if(z+.012+.006>(h.r?.clearance??1))return [];
 if(w.block||w.join||h.blocks?.length||h.c.roof!=='gable'||w.top.length!==3)return [];
 const [[l,b],[u,t],[r,y]]=w.top;
 if(Math.abs(b-h.eaves)>eps||Math.abs(y-b)>eps||u<=l||u>=r||t<=b)return [];
 const [x0,z0]=w.start,[x1,z1]=w.end;
 if(h.pts.some(([x,z])=>(x1-x0)*(z-z0)-(z1-z0)*(x-x0)<-eps))return [];
 const field=inset([[l,b],[r,b],[u,t]],Math.max(.18,h.r?.roofGap??0));
 if(field.length!==3)return [];
 const box=bounds(field);
 if(box.t-box.b<.5||box.r-box.l<1)return [];
 if(h.screens?.length&&!screenClear(h,w,{...box,u:(box.l+box.r)/2,width:box.r-box.l}))return [];
 if(w.openings.some(o=>o.t>box.b))return [];
 if(id===36)return glazed(field,Math.max(3,Math.ceil((box.r-box.l)/1.5)),z,s);
 // On an asymmetric roof the inset apex shifts away from the ridge.
 // Constrain the circle centred at (u, box.b + radius) by each side.
 let radius=.65*s.scale;
 for(const [i,[x,y]] of field.entries()){
  const [a,b]=field[(i+1)%field.length],dx=a-x,dy=b-y;
  if(Math.abs(dy)<eps)continue;
  radius=Math.min(radius,(dx*(box.b-y)-dy*(u-x))/(Math.hypot(dx,dy)-dx));
 }
 if(radius<.22)return [];
 return glazed(arc(u,box.b+radius,radius,radius),1,z,s);
}

function overlay(h,w,o,i,id,s){
 if(o?.kind!=='window'||o.fixed||o.keep)return [];
 const {u,width,b,t}=o,l=u-width/2,r=u+width/2;
 if(!available(h,w,{l,r,b,t},i))return [];
 const old=h.metrics?.details?.[w.index]?.items?.[i]?.parts??[];
 const depths=old.filter(p=>['frame','mullion','transom'].includes(p.layer)).map(p=>p.depth);
 const mask=prism(rect(l,b,r,t),Math.max(frame.edge,...depths)+.002,.004,s.main);
 const z=mask.z+mask.depth;
 let parts;
 if(id===33||id===34)parts=reveal(o,id,z,s);
 else if(id===31||id===32)parts=grouped(o,id===31?2:3,z,s);
 else{
  const poly=outline(h,w,o,id);
  if(!poly.length)return [];
  parts=glazed(poly,1,z,s);
 }
 if(!parts.length)return [];
 const front=Math.max(...parts.map(p=>p.z+p.depth));
 if(front>(h.r?.clearance??1))return [];
 // Across a bridge, an extended reveal may reach past the clear end.
 if(h.decks?.some(d=>d.across===w.index&&d.cover&&front>=(1-h.c.coverRatio)*d.projection
  &&Math.abs(d.otherU-u)<(width+d.span)/2&&b<d.base+h.c.level-.22&&t>d.base+h.c.level-.38))return [];
 return [mask,...parts].map(p=>({...p,opening:i}));
}

export {buildShape as build};
function buildShape(h,w,id,opts={}){
 if(!ids.includes(id)||!h?.c||!Array.isArray(w?.openings)||!Array.isArray(w.top)||w.top.length<2)return [];
 if(h.c.fixed!=null||h.c.keep?.some(k=>k.wall===w.index)||w.fixed||w.keep)return [];
 const scale=opts?.scale??1;
 if(!validScale(scale))return [];
 const colors=h.colors??h.c.colors;
 const s={scale,edge:frame.edge*scale,bar:frame.bar*scale,min:Math.max(.12,h.detail?.minCell??0),
  main:colors?.main??'#e5ddcb',trim:opts?.color??colors?.trim??'#f4f1e8',
  glass:colors?.glass??h.r?.glass??'#476675'};
 if(id===29||id===36)return gable(h,w,id,s);
 return w.openings.flatMap((o,i)=>overlay(h,w,o,i,id,s));
}
