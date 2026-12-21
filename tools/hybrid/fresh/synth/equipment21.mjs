import {basis} from './decks.mjs';

export const ids=Object.freeze([176,177,178,179,180,181,182,183]);
const gap=.08;
const hex=value=>typeof value==='string'&&/^#[a-f\d]{6}$/i.test(value)&&value;
const range=values=>[Math.min(...values),Math.max(...values)];
const rectangle=(x,y,width,height)=>[[x,y],[x+width,y],[x+width,y+height],[x,y+height]];
const disc=(x,y,r)=>Array.from({length:16},(_,i)=>{
 const t=i*Math.PI/8;
 return [x+r*Math.cos(t),y+r*Math.sin(t)];
});

function palette(h,color){
 const trim=hex(color)||hex(h.colors?.trim)||hex(h.c.colors?.trim)||'#e1e6e8';
 const dark=hex(h.colors?.roof)||'#313d47';
 return {trim,dark:dark===trim?'#182029':dark,metal:'#82929b',glass:'#264a60'};
}

function fan(add,c){
 const x=-.125,y=.355;
 add(disc(x,y,.245),.41,.016,c.dark);
 add(disc(x,y,.199),.426,.01,c.metal);
 // Four blades in separate quadrants on the face of the rotor.
 let blade=[[.065,.014],[.174,.035],[.139,.119],[.066,.054]];
 for(let i=0;i<4;i++){
  add(blade.map(([u,v])=>[x+u,y+v]),.436,.008,c.dark);
  blade=blade.map(([u,v])=>[-v,u]);
 }
 add(disc(x,y,.058),.436,.014,c.dark);
}

function condenser(add,c,basket){
 // Brackets touch the underside of the unit and return to the wall.
 for(const x of [-.35,.27])add(rectangle(x,0,.08,.07),0,.41,c.metal);
 add(rectangle(-.45,.07,.9,.57),.07,.34,c.trim);
 fan(add,c);
 for(let i=0;i<5;i++)add(rectangle(.19,.18+i*.06,.18,.022),.41,.012,c.dark);
 if(!basket)return;
 for(const x of [-.53,.49])add(rectangle(x,0,.04,.69),0,.49,c.dark);
 for(let i=0;i<8;i++)add(rectangle(-.53,.02+i*.086,1.06,.044),.49,.03,c.trim);
}

function grille(add,c,low){
 const width=low ? .44 : .56,height=low ? .2 : .4,n=low?3:6;
 add(rectangle(-width/2,0,width,height),0,.024,c.trim);
 add(rectangle(-width/2+.024,.024,width-.048,height-.048),.024,.006,c.dark);
 const pitch=(height-.048)/n;
 for(let i=0;i<n;i++)
  add(rectangle(-width/2+.024,.024+(i+.25)*pitch,width-.048,.4*pitch),.03,.026,c.metal);
}

function aerial(add,c){
 for(const y of [.04,.38])add(rectangle(-.07,y,.14,.08),0,.19,c.dark);
 add(rectangle(-.024,0,.048,.88),.19,.048,c.trim);
 add(rectangle(-.47,.84,.94,.04),.238,.04,c.metal);
 for(let i=0;i<5;i++){
  const length=.42-i*.045;
  add(rectangle(-.43+i*.21,.86-length/2,.024,length),.278,.024,c.trim);
 }
}

function camera(add,c){
 add(rectangle(-.075,0,.15,.19),0,.035,c.metal);
 add(rectangle(-.03,.055,.06,.06),.035,.13,c.trim);
 add(rectangle(-.105,.005,.21,.16),.165,.18,c.trim);
 add(rectangle(-.125,.165,.25,.025),.165,.24,c.metal);
 add(disc(0,.085,.068),.345,.025,c.dark);
 add(disc(0,.085,.044),.37,.012,c.glass);
}

function cabinet(add,c){
 add(rectangle(-.24,0,.48,.64),0,.15,c.dark);
 add(rectangle(-.222,.018,.444,.604),.15,.018,c.trim);
 add(rectangle(-.155,.374,.31,.16),.168,.01,c.glass);
 add(rectangle(.15,.16,.034,.105),.168,.028,c.dark);
 for(const y of [.09,.47])add(rectangle(-.231,y,.026,.076),.168,.014,c.metal);
}

const devices={
 177:(add,c)=>condenser(add,c,false),
 178:(add,c)=>condenser(add,c,true),
 179:(add,c)=>grille(add,c,false),
 180:(add,c)=>grille(add,c,true),
 181:aerial,182:camera,183:cabinet
};

function device(id,c,scale){
 const parts=[];
 devices[id]((points,z,depth,color)=>parts.push({
  points:points.map(([x,y])=>[x*scale,y*scale]),z:z*scale,depth:depth*scale,color
 }),c);
 const vertices=parts.flatMap(p=>p.points);
 return {parts,half:Math.max(...vertices.map(([x])=>Math.abs(x))),
  height:Math.max(...vertices.map(([,y])=>y)),depth:Math.max(...parts.map(p=>p.z+p.depth))};
}

// Plan coordinates use inward +Y on the front, scene boxes use outward +Z.
function projection(w){
 const {axis,normal}=basis(w);
 return ([x,y])=>[axis,normal].map(([a,b])=>(x-w.start[0])*a+(y-w.start[1])*b);
}

function corners({center:[x,,z],size:[width,,depth],angle=0}){
 const a=Math.cos(angle),b=Math.sin(angle);
 return rectangle(-width/2,-depth/2,width,depth).map(([u,v])=>[x+a*u-b*v,-z+b*u+a*v]);
}

function obstacles(h,w,depth){
 const spans=[],local=projection(w);
 function reserve(points){
  const pts=points.map(local),[near,far]=range(pts.map(p=>p[1]));
  if(far>1e-8&&near<depth+gap)spans.push(range(pts.map(p=>p[0])));
 }
 if(w.join)spans.push([w.join.from,w.join.to]);
 for(const wall of h.walls){
  if(wall.index===w.index)continue;
  reserve([wall.start,wall.end]);
  const {point}=basis(wall);
  for(const {outer:o} of h.metrics.details[wall.index].items)
   reserve(rectangle(o.u-o.width/2,0,o.width,h.r.clearance).map(([u,v])=>point(u,v)));
 }
 for(const box of h.platforms)reserve(corners(box));
 for(const d of h.decks)reserve(d.pts);
 const path=h.metrics.approach;
 if(path){
  for(const [a,b,x,z] of path.site.obstacles)reserve(rectangle(a,-z,x-a,z-b));
  for(const polygon of path.paving)reserve(polygon.map(([x,z])=>[x,-z]));
 }
 return spans;
}

function insidePlot(h,w,{x,half,depth}){
 const plot=h.c.plot;
 if(!plot)return true;
 const {point}=basis(w),[a,b,c,d]=plot.bounds;
 return rectangle(x-half,0,2*half,depth).every(([u,v])=>{
  const [s,t]=point(u,v);
  return s>=a&&s<=c&&t>=b&&t<=d;
 });
}

// Centre each candidate in a free interval. Subtract occupied ranges before
// ranking, so a narrow usable pier never depends on a sampling grid.
function places([lo,hi],blocked,half){
 const free=[];
 function take(end){
  if(end-lo>=2*(half+gap))free.push((lo+end)/2);
 }
 for(const [a,b] of blocked.sort((p,q)=>p[0]-q[0])){
  if(a>=hi)break;
  take(a);
  lo=Math.max(lo,b);
 }
 take(hi);
 return free;
}

function limits(w){
 return [Math.max(.45,w.margins[0]),w.length-Math.max(.45,w.margins[1])];
}

function elevations(h,w,id,height){
 const eaves=Math.min((w.floors??h.c.floors)*h.c.level,...w.top.map(p=>p[1]));
 const high=eaves-.22-height;
 if(id===180)return [-height-.08];
 if(id===181)return [high];
 if(id===182)return [high,2.52].filter(y=>y>=2.2&&y<=high);
 if(id===183)return [1,.75];
 const bottom=id===179?1.8:.45;
 return [high,h.c.level-.22-height,bottom].filter(y=>y>=bottom&&y<=high);
}

function aboveGround(h,w,{x,half,depth},bottom){
 const {point}=basis(w);
 return rectangle(x-half,0,half*2,depth).every(([u,v])=>{
  const [,y]=point(u,v);
  return bottom>=-h.c.base-Math.max(0,y)*h.c.grade/100+gap;
 });
}

function mount(h,w,id,model){
 const {height,half,depth,parts}=model,blocked=obstacles(h,w,depth);
 for(const y of elevations(h,w,id,height)){
  const spans=blocked.slice();
  for(const {outer:o} of h.metrics.details[w.index].items){
   if(o.t+gap>y&&o.b-gap<y+height)spans.push([o.u-o.width/2,o.u+o.width/2]);
  }
  for(const x of places(limits(w),spans,half)){
   const box={x,half,depth};
   if(!insidePlot(h,w,box)||!aboveGround(h,w,box,y))continue;
   return parts.map(p=>({...p,points:p.points.map(([u,v])=>[u+x,v+y])}));
  }
 }
 return [];
}

function shelter({x,half,depth},ground,clear,c){
 const parts=[];
 const add=(points,z,d,color)=>parts.push({points,z,depth:d,color});
 for(const u of [x-half+.08,x+half-.2]){
  for(const z of [.22,depth-.34])add(rectangle(u,ground,.12,clear),z,.12,c.dark);
  add(rectangle(u,ground+clear,.12,.16),0,depth,c.metal);
 }
 for(const z of [0,depth/2-.06,depth-.12])
  add(rectangle(x-half,ground+clear+.16,2*half,.12),z,.12,c.dark);
 add(rectangle(x-half,ground+clear+.28,2*half,.09),0,depth,c.trim);
 return parts;
}

function carport(h,w,scale,c){
 const site=h.metrics.approach?.site;
 if(w.index!==0||!site||h.c.plot&&!h.c.plot.streets.front?.includes(0))return [];
 const half=Math.max(1.5,1.62*scale),depth=Math.max(5,5.4*scale);
 const clear=Math.max(2.2,2.4*scale),ground=-h.c.base;
 if(depth+gap>site.depth||ground+clear+.37+gap>Math.min(...w.top.map(p=>p[1])))return [];
 const [lo,hi]=limits(w),{gate,gateWidth}=site;
 const bounds=[Math.max(lo,gate-gateWidth/2),Math.min(hi,gate+gateWidth/2)];
 const blocked=obstacles(h,w,site.depth);
 for(const {outer:o} of h.metrics.details[0].items)
  if(o.b<ground+clear+.37+gap)blocked.push([o.u-o.width/2,o.u+o.width/2]);
 for(const x of places(bounds,blocked,half)){
  const box={x,half,depth};
  if(insidePlot(h,w,{...box,depth:site.depth}))return shelter(box,ground,clear,c);
 }
 return [];
}

export function build(h,w,id,opts={}){
 const scale=opts?.scale??1;
 if(!ids.includes(id)||!h?.metrics?.details?.[w?.index]?.items||
    !w?.openings||!w.start||!w.end||!w.margins||!w.top?.length||!(w.length>0)||
    !Number.isFinite(scale)||scale<.75||scale>1.25)return [];
 const c=palette(h,opts?.color);
 return id===176?carport(h,w,scale,c):mount(h,w,id,device(id,c,scale));
}
