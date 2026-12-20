import {requireRule} from './rules.mjs';
const eps=1e-8;
const check=(v,msg)=>requireRule(v,'Экран · '+msg);
const fields=(p,keys)=>p&&typeof p==='object'&&!Array.isArray(p)&&Object.keys(p).every(k=>keys.includes(k));
export function prepareScreens(h,basis){
 const list=h.c.screens;
 check(Array.isArray(list)&&list.length<=2*h.decks.length,'список вдоль сторон площадки');
 const used=new Set();
 h.screens=list.map(p=>{
  check(fields(p,['deck','side','near','far','height','inset','thickness']),'поля');
  const {deck,side,height,inset,thickness}=p,d=h.decks[deck];
  check(Number.isInteger(deck)&&d&&['left','right'].includes(side),'площадка или сторона');
  const key=deck+side;
  check(!used.has(key),'повтор стороны');used.add(key);
  check([height,p.near,p.far,inset,thickness].every(Number.isFinite)&&thickness>=.04&&thickness<=.4,'размеры');
  const limit=d.projection-(d.across!==undefined||d.original&&d.floor===1?0:.05);
  check(p.near>=0&&p.far<=limit+eps&&p.far-p.near>=.1-eps,'длина и отступ от переднего поручня');
  const near=p.near<=eps?0:p.near,far=Math.abs(p.far-limit)<=eps?limit:p.far;
  const under=d.cover&&near<d.projection*h.c.coverRatio;
  check(height>=.2&&height<=h.c.level-(under ? .38 : h.r.slab)+eps,'высота под навесом или плитой');
  const offset=d.span/2-inset;
  check(inset>=thickness/2+.05&&offset>=thickness/2+h.r.door/2+.1,'перила или проход к двери');
  if(deck===0)check(offset>=thickness/2+Math.min(d.span,2)/2,'проход на лестницу');
  const u=d.u+(side==='left'?-offset:offset),{axis,normal,point}=basis(h.walls[d.wall]);
  const pts=[near,far].flatMap(v=>[-1,1].map(s=>point(u+s*thickness/2,v)));
  const mid=(near+far)/2,[x,z]=point(u,mid),y=d.base+height/2;
  const box={deck,wall:d.wall,part:'screen',role:near===0||d.across!==undefined&&far===d.projection?'main':'accent',center:[x,y,-z],
   local:[u,y,mid],angle:Math.atan2(axis[1],axis[0]),size:[thickness,height,far-near]};
  return {...p,near,far,u,floor:d.floor,base:d.base,normal,axis,pts:[pts[0],pts[1],pts[3],pts[2]],box};
 });
}
// A partition has to reach the junction, with solid material at the end.
function continues(h,s,far){
 const plan=h.metrics.sightlines;
 if(!plan?.known||plan.floor!==s.floor)return false;
 const a=s.pts[far?3:0],b=s.pts[far?2:1],x=(a[0]+b[0])/2,y=(a[1]+b[1])/2;
 return plan.parts.some(p=>p.wall===null&&[false,true].some(reverse=>{
  const [i,j]=reverse?[p.b,p.a]:[p.a,p.b];
  if(Math.hypot(i[0]-x,i[1]-y)>eps)return false;
  const dot=(j[0]-x)*s.normal[0]+(j[1]-y)*s.normal[1];
  if(Math.abs(dot*(far?1:-1)-p.length)>eps*p.length)return false;
  return !p.doors.some(o=>(reverse?p.length-o.to:o.from)<eps&&o.bottom<s.height);
 }));
}
export function screenReport(h){
 return h.screens.map(s=>{
  const d=h.decks[s.deck],length=s.far-s.near;
  const type=(touch,far)=>!touch?'free':continues(h,s,far)?'extension':'attached';
  const start=type(s.near===0,false),end=type(d.across!==undefined&&s.far===d.projection,true);
  const kind=[start,end].includes('extension')?'extension':start==='free'&&end==='free'?'free':'attached';
  return {deck:s.deck,side:s.side,u:s.u,start,end,kind,length,ratio:length/d.projection,footprint:s.thickness*length};
 });
}
export function checkPassage(h,d,door){
 const mid=d.wall===h.decks[d.id].wall?door.u:h.decks[d.id].u+d.u-door.u;
 for(const s of h.screens)if(s.deck===d.id){
  const gap=(s.side==='left'?mid-s.u:s.u-mid)-(door.width+s.thickness)/2;
  check(gap>=.1-eps,'проход через дверь');
 }
}
// Coordinates from the left edge of the deck, in the chosen wall's frame.
export function exposedRects(h,d,regions){
 for(const s of h.screens??[])if(s.deck===d.id){
  const reverse=d.wall!==s.box.wall;
  const center=d.span/2+(reverse?-1:1)*(s.u-h.decks[d.id].u);
  const lo=center-s.thickness/2,hi=center+s.thickness/2;
  const a=reverse?d.projection-s.far:s.near,b=reverse?d.projection-s.near:s.far;
  regions=regions.flatMap(r=>{
   const {x,y,width,height}=r,X=x+width,Y=y+height;
   const l=Math.max(x,lo),u=Math.min(X,hi),m=Math.max(y,a),n=Math.min(Y,b);
   if(u<=l||n<=m)return [r];
   return [{x,y,width:l-x,height},{x:u,y,width:X-u,height},
    {x:l,y,width:u-l,height:m-y},{x:l,y:n,width:u-l,height:Y-n}].filter(p=>p.width>eps&&p.height>eps);
  });
 }
 return regions;
}
