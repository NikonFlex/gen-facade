import {findRoom,roundMeters} from '../gf5/geometry.mjs';
import {recommendations} from '../gf85/quality.mjs';
import {preview} from '../gf88/scan.mjs';
import {coordinates} from '../gf89/detail.mjs';
import {screen} from '../gf810/menu.mjs';
import {otherRooms} from '../gf811/menu.mjs';

export const FIRST=1000;
const grid=.05,eps=1e-7;
const win=o=>o.kind==='window';
const ceilGrid=x=>roundMeters(grid*Math.ceil((x-eps)/grid));
const floorGrid=x=>roundMeters(grid*Math.floor((x+eps)/grid));

// Minimum common sill lift preserving the existing excess over the glass limit.
export function margin(row,indices,limit,dw,up){
 const area=row.reduce((s,o)=>s+(win(o)?o.width*(o.t-o.b):0),0);
 let extra=0,width=0;
 for(const i of indices){
  const o=row[i];
  extra+=dw*(o.t-o.b)+(o.width+dw)*up;
  width+=o.width+dw;
 }
 return width?Math.max(0,ceilGrid((extra-Math.max(0,limit-area))/width)):0;
}

// Only the original model and the proposed rectangles are available here.
// Head and side envelopes include the existing casing, crown and shutters.
export function envelopes(h){
 return h.walls.map(w=>w.openings.map((o,j)=>{
  const parts=h.decor.parts.filter(d=>d.wall===w.index&&d.opening===j);
  const pts=parts.flatMap(p=>p.points);
  const top=Math.max(o.t,...pts.map(p=>p[1]))-o.t;
  const side=Math.max(o.width/2,...pts.map(p=>Math.abs(p[0]-o.u)))-o.width/2;
  return {top,side,count:new Set(parts.map(p=>p.id)).size};
 }));
}

export function hints(h,env,p){
 let head=5,side=5,parts=0,above=0,before=0,raised=0,changed=0;
 const {level,rooms}=h.c;
 for(const [w,row] of p.input.fixed.entries())for(const [j,v] of row.entries()){
  if(!win(v))continue;
  const o=h.walls[w].openings[j],r=findRoom(rooms,level,w,o);
  const z=(r.floor-1)*level+.8;
  if(r.use==='living'){
   above+=v.width*Math.max(0,v.t-Math.max(z,v.b));
   before+=o.width*Math.max(0,o.t-Math.max(z,o.b));
  }
  if(v.t===o.t&&v.b===o.b&&v.u===o.u&&v.width===o.width)continue;
  const e=env[w][j];
  head=Math.min(head,r.floor*level-v.t-e.top);
  side=Math.min(side,v.u-v.width/2-e.side,h.walls[w].length-v.u-v.width/2-e.side);
  parts+=e.count;
  raised+=v.b-o.b;
  changed++;
 }
 return [head,side,parts,changed,raised,before?100*(above/before-1):0].map(roundMeters);
}

function groups(h,all){
 const {level,rooms}=h.c;
 return h.walls.map(w=>{
  const living=w.openings.flatMap((o,i)=>win(o)&&findRoom(rooms,level,w.index,o).use==='living'?[i]:[]);
  if(!all||!living.length)return living;
  return w.openings.flatMap((o,i)=>win(o)?[i]:[]);
 });
}

// Odd grid widths move the centre by a half step. Try either rounding, and a
// common spread of aligned rows to preserve the space between neighbouring axes.
function move(xs,js,dw,up,lift,style){
 const axes=[...new Set(js.map(j=>xs[j].u))].sort((a,b)=>a-b);
 const mid=(axes.length-1)/2;
 for(const j of js){
  const v=xs[j],i=axes.indexOf(v.u);
  const bias=style===0?-1:style===1?i-mid:1;
  const displacement=style===1&&axes.length>1?dw*bias:0;
  const dx=displacement-dw/2;
  const shift=(bias>0?ceilGrid(dx):floorGrid(dx))+dw/2;
  v.u=roundMeters(v.u+shift);
  v.width=roundMeters(v.width+dw);
  v.t=roundMeters(v.t+up);
  v.b=roundMeters(v.b+lift);
 }
}

export function expand(item,h,prior){
 const {project:base,widths}=item;
 const {level,floors,fixed}=base.input;
 const env=envelopes(h),seen=new Set(prior),offers=[],rejected={};
 const reject=rule=>{rejected[rule]=(rejected[rule]??0)+1};
 const whole=fixed.map(row=>row.flatMap((o,i)=>win(o)?[i]:[]));
 const scopes=new Map([groups(h,false),groups(h,true),whole].map(rows=>[JSON.stringify(rows),rows]));
 for(const rows of scopes.values()){
  const room=Math.min(...rows.flatMap((js,i)=>js.map(j=>{
   const o=fixed[i][j];
   return (1+Math.floor(o.b/level))*level-h.r.lintel-o.t;
  })));
  const maxUp=Math.min(6,Math.round(floorGrid(room)/grid));
  for(let width=0;width<=10;width++)for(let top=0;top<=maxUp;top++){
   if(!width&&!top)continue;
   const dw=roundMeters(grid*width),up=roundMeters(grid*top);
   const lift=Math.max(...rows.map((js,i)=>margin(fixed[i],js,
    recommendations[2][2][1]*widths[i]*floors*level,dw,up)));
   if(lift>.5+eps){reject('подоконник выше диапазона поиска');continue}
   for(const style of width?[0,1,2]:[0]){
    const next=structuredClone(fixed);
    rows.forEach((js,i)=>move(next[i],js,dw,up,lift,style));
    const key=JSON.stringify(next);
    if(seen.has(key))continue;
    seen.add(key);
    const p={...base,input:{...base.input,fixed:next},yard:{...base.yard,garden:'3'}};
    const issues=screen(h,p);
    if(issues.length){
     for(const rule of new Set(issues.map(x=>x.rule)))reject(rule);
     continue;
    }
    const x={...preview(base,p,widths,FIRST),dw:width*5,up:top*5,down:roundMeters(-100*lift),coords:coordinates(p)};
    if(Math.min(x.edge,x.clear,x.gap,x.aspect)<-eps||x.gap<h.r.pier-eps){reject('зазоры или пропорции');continue}
    const hint=hints(h,env,p),outside=otherRooms(base,p);
    offers.push({project:p,x,hint,outside,modes:outside.length?['linked']:['linked','living']});
   }
  }
 }
 // Alternate exposure, conservative detailing, and smallest edit near a target.
 const options=[];
 for(let k=0;k<12&&offers.length;k++){
  const target=[15,10,5][Math.floor(k/2)%3];
  function utility({x,hint:[top,side,n,count,,area],outside}){
   const gain=area+.65*x.up;
   const cost=outside.length*.3+.3*x.delta+2*x.shift+.02*n+.05*count;
   const risk=Math.max(0,.35-top)*60+Math.max(0,.25-side)*45;
   return (k%2?Math.min(gain,target)-cost:gain)-risk*(k%4<2?1:.15);
  }
  offers.sort((a,b)=>utility(b)-utility(a));
  options.push({...offers.shift(),code:FIRST+k});
 }
 return {options,rejected,remaining:offers.length};
}
