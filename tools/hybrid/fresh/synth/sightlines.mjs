import {basis} from './decks.mjs';
import {requireRule} from './rules.mjs';
const eps=1e-8;
const check=(v,msg)=>requireRule(v,'Оси · '+msg);
const sub=([x,y],[a,b])=>[x-a,y-b];
const dot=([x,y],[a,b])=>x*a+y*b;
const cross=([x,y],[a,b])=>x*b-y*a;
const at=([x,y],[a,b],t)=>[x+a*t,y+b*t];
const keys=(v,names)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).every(k=>names.includes(k));
const point=p=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite);
// Closed segments. A collinear contact is never a transverse door crossing.
export function hit(a,b,p,q){
 const r=sub(b,a),s=sub(q,p),v=sub(p,a),d=cross(r,s);
 if(Math.abs(d)<eps){
  if(Math.abs(cross(v,r))>eps)return null;
  const x=dot(v,r)/dot(r,r),y=dot(sub(q,a),r)/dot(r,r);
  const lo=Math.max(0,Math.min(x,y)),hi=Math.min(1,Math.max(x,y));
  return lo<=hi+eps?{t:(lo+hi)/2,along:true}:null;
 }
 const t=cross(v,s)/d,u=cross(v,r)/d;
 return t>=-eps&&t<=1+eps&&u>=-eps&&u<=1+eps?{t,u}:null;
}
export function pointInPlan(pts,[x,y]){
 let inside=false;
 for(let i=0;i<pts.length;i++){
  const p=pts[i],q=pts[(i+1)%pts.length];
  if(hit(p,q,[x,y],[x,y]))return null;
  if((p[1]>y)!==(q[1]>y)&&x<p[0]+(q[0]-p[0])*(y-p[1])/(q[1]-p[1]))inside=!inside;
 }
 return inside;
}
export function interior(pts,a,b){
 return pointInPlan(pts,at(a,sub(b,a),.5))&&pts.every((p,i)=>{
  const r=hit(a,b,p,pts[(i+1)%pts.length]);
  return !r||r.t<=eps||r.t>=1-eps;
 });
}
function segment(a,b,doors,level,wall=null){
 check(point(a)&&point(b)&&Array.isArray(doors),'отрезок и проёмы');
 const length=Math.hypot(...sub(b,a));
 check(length>eps&&Number.isFinite(length),'нулевой отрезок');
 let end=0;
 for(const d of doors){
  check(keys(d,['from','to','bottom','top'])&&[d.from,d.to,d.bottom,d.top].every(Number.isFinite)&&
   d.from>=end&&d.to-d.from>eps&&d.to<=length+eps&&d.bottom>=0&&d.top-d.bottom>eps&&d.top<=level,'границы проёмов перегородки');
  end=d.to;
 }
 return {a,b,length,doors,wall};
}
function barriers(h,s){
 const {level}=h.c,pts=h.storeys[s.floor-1].pts;
 const joins=new Map(),parts=[];
 check(Array.isArray(s.joins??[])&&(!s.joins||s.partitions!==null),'стыки без плана');
 for(const j of s.joins??[]){
  check(keys(j,['wall','doors'])&&Number.isInteger(j.wall)&&!joins.has(j.wall)&&Array.isArray(j.doors)&&
   h.walls[j.wall]?.join?.floors>=s.floor,'неверное примыкание крыла');
  joins.set(j.wall,j.doors);
 }
 for(const w of h.walls)if(w.join?.floors>=s.floor){
  const {point}=basis(w);
  parts.push(segment(point(w.join.from,0),point(w.join.to,0),joins.get(w.index)??[],level,w.index));
 }
 for(const p of s.partitions??[]){
  check(keys(p,['a','b','doors']),'параметры перегородки');
  const line=segment(p.a,p.b,p.doors,level);
  check(interior(pts,p.a,p.b),'перегородка выходит за контур');
  for(const other of parts){
   const r=hit(p.a,p.b,other.a,other.b);
   if(r&&!r.along&&other.wall!==null){
    const u=r.u*other.length;
    check(!other.doors.some(d=>d.from+eps<u&&u<d.to-eps),'перегородка пересекает проём стыка');
   }
   check(!r?.along||r.t<=eps||r.t>=1-eps,'совпадающие перегородки');
  }
  parts.push(line);
 }
 return parts;
}
function trace(out,parts,pts,known,low,high){
 const {a,b}=out;
 if(!interior(pts,a,b))return 'outside';
 if(!known)return 'unknown';
 for(const [index,p] of parts.entries()){
  const r=hit(a,b,p.a,p.b);
  if(!r)continue;
  const u=r.u*p.length;
  const d=!r.along&&p.doors.find(z=>u>z.from+eps&&u<z.to-eps);
  out.hits.push({index,u:r.along?null:u,through:!!d});
  if(!d)return p.wall===null?'wall':'joint';
  low=Math.max(low,d.bottom);
  high=Math.min(high,d.top);
 }
 out.planClear=true;
 if(high-low<=eps)return 'height';
 out.interval=[low,high];
 return 'clear';
}
function windows(h,w,base){
 return w.openings.flatMap((o,i)=>o.kind==='window'&&o.b>=base&&o.b<base+h.c.level?[{...o,index:i}]:[]);
}
export function sightPlan(h){
 const s=h.c.sightlines;
 check(keys(s,['floor','tolerance','partitions','joins','goal'])&&Number.isInteger(s.floor)&&h.storeys[s.floor-1],'этаж или ключ');
 const {floor,tolerance,partitions,goal='observe'}=s;
 const known=partitions!==null;
 check(Number.isFinite(tolerance)&&tolerance>=0&&tolerance<=.5&&(!known||Array.isArray(partitions)),'допуск или план');
 check(goal==='observe'||known&&['clear','avoid'].includes(goal),'цель требует план');
 check(goal==='observe'||h.c.fixed!==null||h.c.composition!=='legacy','исходная сетка не подбирает оси');
 return {floor,known,goal,tolerance,parts:barriers(h,s)};
}
export function sightlines(h,plan){
 const {floor,known,goal,tolerance,parts}=plan;
 const pairs=[],base=(floor-1)*h.c.level,pts=h.storeys[floor-1].pts;
 for(const p of parts)if(p.wall===null)for(const end of [p.a,p.b])for(const w of h.walls){
  const {axis,normal}=basis(w),v=sub(end,w.start);
  if(Math.abs(dot(v,normal))>eps)continue;
  const u=dot(v,axis);
  check(!w.openings.some(o=>o.b>=base&&o.b<base+h.c.level&&Math.abs(o.u-u)<o.width/2-eps),'торец перегородки внутри проёма');
 }
 const sides=h.walls.map(w=>({...basis(w),w,row:windows(h,w,base)})).filter(d=>d.row.length);
 for(const [i,p] of sides.entries())for(const q of sides.slice(i+1)){
  if(dot(p.axis,q.axis)>0||Math.abs(cross(p.axis,q.axis))>eps||dot(sub(q.w.start,p.w.start),p.normal)>=-eps)continue;
  const end=dot(sub(q.w.start,p.w.start),p.axis);
  if(Math.min(end,p.w.length)-Math.max(0,end-q.w.length)<=eps)continue;
  for(const x of p.row)for(const y of q.row){
   const a=p.point(x.u,0),b=q.point(y.u,0),shift=dot(sub(b,a),p.axis);
   const item={walls:[p.w.index,q.w.index],indices:[x.index,y.index],offset:Math.abs(shift),hits:[],planClear:null,interval:null};
   pairs.push(item);
   if(item.offset>tolerance+eps||item.offset>=Math.min(x.width,y.width)-eps){
    // An offset chord only determines whether the pair belongs to the interior sample.
    item.status=interior(pts,a,b)?'offset':'outside';
    continue;
   }
   item.a=at(a,p.axis,shift/2);item.b=at(b,p.axis,-shift/2);
   item.status=trace(item,parts,pts,known,Math.max(x.b,y.b)-base,Math.min(x.t,y.t)-base);
   if(item.status!=='unknown')item.planClear??=false;
  }
 }
 const count=status=>pairs.filter(p=>p.status===status).length;
 const outside=count('outside'),total=pairs.length-outside,aligned=total-count('offset'),clear=known?count('clear'):null;
 return {floor,known,goal,parts,pairs,total,outside,aligned,planClear:known?pairs.filter(p=>p.planClear).length:null,clear,
  alignedShare:total?aligned/total:null,clearShare:known&&total?clear/total:null};
}
function along(p,u){
 return at(p.a,sub(p.b,p.a),u/p.length);
}
// Door bounds split each zero-thickness partition into rectangular faces.
export function partitionFaces(h){
 const {parts,floor}=h.metrics.sightlines,{level}=h.c,base=(floor-1)*level,out=[];
 for(const p of parts){
  const emit=(from,to,low,high)=>{
   if(to-from<=eps||high-low<=eps)return;
   out.push({a:along(p,from),b:along(p,to),low:base+low,high:base+high,wall:p.wall});
  };
  let u=0;
  for(const d of p.doors){
   emit(u,d.from,0,level);
   emit(d.from,d.to,0,d.bottom);
   emit(d.from,d.to,d.top,level);
   u=d.to;
  }
  emit(u,p.length,0,level);
 }
 return out;
}
export function sightImage(h,light=false,activity=false){
 const report=activity?h.metrics.activity:null;
 const r=report&&!report.plan?{floor:report.floor,parts:[]}:h.metrics.sightlines,pts=h.storeys[r.floor-1].pts;
 const color={clear:'#087764',outside:'#b33629',wall:'#b33629',joint:'#b33629',height:'#a5670b',unknown:'#656281'};
 const line=([x,y],[u,v],stroke,size,extra='')=>'<line x1="'+x+'" y1="'+y+'" x2="'+u+'" y2="'+v+'" stroke="'+stroke+'" stroke-width="'+size+'" '+extra+'/>';
 let s='<polygon points="'+pts.join(' ')+'" fill="#f3f0e9" stroke="#264446" stroke-width=".14"/>';
 for(const p of r.parts){
  let u=0;
  for(const d of p.doors){
   s+=line(along(p,u),along(p,d.from),'#264446',.11);
   u=d.to;
  }
  s+=line(along(p,u),p.b,'#264446',.11);
 }
 for(const w of h.walls){
  const {point}=basis(w);
  for(const o of w.openings)if(Math.floor(o.b/h.c.level)+1===r.floor){
   s+=line(point(o.u-o.width/2,0),point(o.u+o.width/2,0),o.kind==='window'?'#6da7bb':'#c99962',.2);
  }
 }
 if(report){
  const items=h.c.activity.items;
  for(const z of report.windows){
   const item=items.find(a=>a.id===z.equipmentId);
   if(item)s+=line(z.origin,[item.x,item.y],z.state==='match'?'#087764':'#b33629',.09);
   else s+='<circle cx="'+z.x+'" cy="'+z.y+'" r=".17" fill="#806b96"/>';
  }
  for(const [i,a] of items.entries()){
   s+='<g transform="translate('+a.x+' '+a.y+') scale(1 -1)"><circle r=".3" fill="#2a445b"/><text y=".13" font-size=".4" text-anchor="middle" fill="white">'+(i+1)+'</text></g>';
  }
 }
 else if(light)for(const [i,p] of h.metrics.daylight.points.entries()){
  s+='<g transform="translate('+p.x+' '+p.y+') scale(1 -1)" data-lux="'+p.lux+'"><circle r=".32" fill="#185449"/><text y=".13" font-size=".39" text-anchor="middle" fill="white">'+(i+1)+'</text></g>';
 }
 else for(const p of r.pairs)if(p.a){
  const extra='data-axis="'+p.status+'"'+(p.status==='clear'?'':' stroke-dasharray=".19 .11"');
  s+=line(p.a,p.b,color[p.status],.065,extra);
 }
 return planSvg(h.extent,s);
}

// A directed sweep keeps earlier walls as anchors. Locked walls always act as anchors.
export function snapAxes(ctx,{reverse,shift},bandsFor){
 const {h,sight,kept}=ctx,base=(sight.floor-1)*h.c.level;
 const ordered=h.walls.slice();
 if(reverse)ordered.reverse();
 const anchors=ordered.filter(w=>kept.has(w.index));
 for(const w of ordered){
  if(kept.has(w.index))continue;
  const {axis,normal}=basis(w),targets=[];
  for(const anchor of anchors){
   const b=basis(anchor);
   if(dot(axis,b.axis)>0||Math.abs(cross(axis,b.axis))>eps||dot(sub(anchor.start,w.start),normal)>=-eps)continue;
   for(const o of windows(h,anchor,base))targets.push(dot(sub(b.point(o.u,0),w.start),axis));
  }
  anchors.push(w);
  if(!targets.length&&shift===undefined)continue;
  const bands=bandsFor(w,sight.floor-1);
  const moves=[];
  for(const {index,u,width} of windows(h,w,base)){
   const band=bands.find(z=>u-width/2>=z.lo-eps&&u+width/2<=z.hi+eps);
   if(!band)continue;
   if(shift!==undefined){
    const limit=shift>0?band.hi-u-width/2:u-width/2-band.lo;
    const gaps=w.openings.filter(o=>o.b>=base&&o.b<base+h.c.level&&(o.u-u)*shift>0)
     .map(o=>Math.abs(o.u-u)-(width+o.width)/2-h.r.pier);
    const dx=shift*Math.max(0,Math.min(limit,...gaps));
    moves.push({o:w.openings[index],x:u+dx,dist:Math.abs(dx)});
    continue;
   }
   for(const x of targets)if(x-width/2>=band.lo-eps&&x+width/2<=band.hi+eps)
    moves.push({o:w.openings[index],x,dist:Math.abs(u-x)});
  }
  const done=new Set();
  for(const {o,x} of moves.sort((a,b)=>a.dist-b.dist)){
   if(done.has(o))continue;
   if(w.openings.some(z=>z!==o&&z.b>=base&&z.b<base+h.c.level&&Math.abs(z.u-x)<(z.width+o.width)/2+h.r.pier-eps))continue;
   o.u=x;done.add(o);
  }
  w.openings.sort((a,b)=>Math.floor(a.b/h.c.level)-Math.floor(b.b/h.c.level)||a.u-b.u);
 }
}

// Both heights are local to the same floor.
export function partitionClear(parts,a,b,low,high){
 for(const part of parts){
  const r=hit(a,b,part.a,part.b);
  if(!r)continue;
  const height=low+(high-low)*r.t,u=r.u*part.length;
  if(r.along||!part.doors.some(d=>d.from+eps<u&&u<d.to-eps&&d.bottom+eps<height&&height<d.top-eps))return false;
 }
 return true;
}

export function planSvg({left,width,depth},s){
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+(left-.5)+' -.5 '+(width+1)+' '+(depth+1)+'"><g transform="translate(0 '+depth+') scale(1 -1)">'+s+'</g></svg>';
}

// Show a section for each join in its own local coordinates, from floor level.
export function joinImage(h){
 const {parts,known,floor}=h.metrics.sightlines,level=h.c.level;
 const joints=parts.filter(p=>p.wall!==null);
 if(!joints.length)return null;
 const width=Math.max(8,...joints.map(j=>j.length));
 const step=level+1.35;
 let shapes='';
 for(const [i,p] of joints.entries()){
  const top=i*step+1;
  shapes+='<text x="0" y="'+(top-.33)+'" font-size=".42" fill="#263e3b">Этаж '+floor+' · стена '+(p.wall+1)+' · '+p.length.toFixed(2)+' м'+(known?'':' · нет плана')+'</text>';
  shapes+='<rect x="0" y="'+top+'" width="'+p.length+'" height="'+level+'" fill="'+(known?'#cbdad4':'none')+'" stroke="#456d66" stroke-width=".04"'+(known?'':' stroke-dasharray=".15 .1"')+'/>';
  if(known)for(const [index,d] of p.doors.entries()){
   const join=h.metrics.wingLinks.floors[floor-1].joins.find(j=>j.wall===p.wall);
   const passage=join.passages.some(item=>item.index===index);
   shapes+='<rect x="'+d.from+'" y="'+(top+level-d.top)+'" width="'+(d.to-d.from)+'" height="'+(d.top-d.bottom)+'" fill="'+(passage?'#57a38b':'#dfad62')+'" stroke="#416879" stroke-width=".04"/>';
  }
 }
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-.1 0 '+(width+.2)+' '+Math.max(1,step*joints.length)+'" font-family="sans-serif">'+shapes+'</svg>';
}
