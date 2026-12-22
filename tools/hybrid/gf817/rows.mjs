import {findRoom,roundMeters as round} from '../gf5/geometry.mjs';
import {rules} from '../fresh/arch35/facade.mjs';
import {compareWall} from '../gf810/composition.mjs';

const eps=1e-7;
const win=o=>o.kind==='window';
const floor=(o,level)=>Math.floor((o.b+eps)/level);
const steps=x=>Math.ceil(20*x-eps);

// One variable per vertical axis. Intersect the limits of every attached
// opening, including those on another storey. Keep both edges on the grid.
function domain(h,w,ids,env,row){
 const {level,rooms}=h.c;
 const ref=w.openings[ids[0]],half=row[ids[0]].width/2;
 let lo=ref.u-.40,hi=ref.u+.40;
 for(const i of ids){
  const o=w.openings[i],r=findRoom(rooms,level,w.index,o);
  if(Math.abs(row[i].width-2*half)>eps)return [];
  const left=o.u-o.width/2,right=w.length-o.u-o.width/2;
  const border=Math.max(env[i].side+.05,rules.window_corner_distance.min);
  lo=Math.max(lo,half+Math.max(w.margins[0],r.from,Math.min(left,border)));
  hi=Math.min(hi,w.length-half-Math.max(w.margins[1],w.length-r.to,Math.min(right,border)));
 }
 const values=[];
 for(let k=steps(lo-half);k/20+half<=hi+eps;k++)values.push(round(k/20+half));
 return values;
}

function adjacent(h,w,env,row,i,j){
 const a=row[i],b=row[j],p=w.openings[i],q=w.openings[j];
 if(floor(a,h.c.level)!==floor(b,h.c.level))return true;
 if((a.u-b.u)*(p.u-q.u)<=0)return false;
 const old=Math.abs(p.u-q.u)-(p.width+q.width)/2;
 const reserve=Math.max(rules.pier_min.min,env[i].side+env[j].side+.04);
 const gap=Math.abs(a.u-b.u)-(a.width+b.width)/2;
 const door=b.kind==='entry'?h.c.entryGap:0;
 return gap+eps>=Math.max(h.r.pier,door,Math.min(old,reserve));
}

// Bounded beam over complete axis assignments, keeping both a low-movement
// and a balanced-spacing solution. The exact mirror and rhythm tests are last.
export function solveRow(h,w,env,sized){
 const {level,floors}=h.c;
 const byAxis=Map.groupBy(sized.flatMap((o,i)=>win(o)?[i]:[]),i=>w.openings[i].u);
 const assigned=sized.flatMap((o,i)=>win(o)?[]:[i]);
 let beam=[{row:sized,cost:0,balance:0}];
 for(const [u,ids] of [...byAxis].sort(([a],[b])=>a-b)){
  const next=[];
  const choices=domain(h,w,ids,env,sized);
  for(const plan of beam)for(const x of choices){
   const row=plan.row.slice();
   for(const i of ids)row[i]={...row[i],u:x};
   if(!ids.every(i=>assigned.every(j=>adjacent(h,w,env,row,i,j))))continue;
   const move=Math.abs(x-u);
   const target=(byAxis.size===1?w.length/2:w.length*(.5+[...byAxis.keys()].filter(a=>a<u).length)/byAxis.size);
   next.push({row,cost:plan.cost+move,balance:plan.balance+Math.abs(x-target)+move*.08});
  }
  if(!next.length)return [];
  beam=next.length<=48?next:[...new Set(['cost','balance'].flatMap(key=>
   next.sort((a,b)=>a[key]-b[key]).slice(0,24)))];
  assigned.push(...ids);
 }
 const config={level,floors,tolerance:h.r.axisTolerance};
 const valid=beam.filter(p=>!compareWall(w.openings,p.row,w,config).length);
 if(!valid.length)return [];
 const first=valid.sort((a,b)=>a.cost-b.cost)[0];
 const balanced=valid.sort((a,b)=>a.balance-b.balance)[0];
 const moved=valid.filter(p=>p.cost>.049&&p.cost<=.25*byAxis.size+eps);
 return [...new Set([first,balanced,moved[0],moved.at(-1)].filter(Boolean))].map(p=>p.row);
}
