import {findRoom,roundMeters} from '../gf5/geometry.mjs';
import {recommendations} from '../gf85/quality.mjs';
import {rules} from '../fresh/arch35/facade.mjs';

const step=.05,eps=1e-7;
const rhythmLimit=recommendations[0][2],corner=rules.window_corner_distance.min,pier=rules.pier_min.min;
const window=o=>o.kind==='window';
const rows=(xs,level)=>Object.values(Object.groupBy(xs,o=>Math.floor((o.b+eps)/level)));
const snap=x=>Math.round(x/step)*step;
const clamp=(x,low,high)=>Math.max(low,Math.min(x,high));
const spread=xs=>Math.max(...xs)-Math.min(...xs);

function rhythmic(us) {
 const gaps=us.slice(1).map((u,i)=>u-us[i]);
 return gaps.length<2||spread(gaps)<=rhythmLimit*(us.at(-1)-us[0])/gaps.length+eps;
}

function bounds(input,index,width) {
 const {fixed,level,rooms}=input,map=new Map();
 for(const o of fixed[index].filter(window)) {
  const z=findRoom(rooms,level,index,o);
  const old=map.get(o.u)??[-Infinity,Infinity];
  const l=Math.max(z.from,Math.min(corner,o.u-o.width/2))+o.width/2;
  const r=Math.min(z.to,Math.max(width-corner,o.u+o.width/2))-o.width/2;
  map.set(o.u,[Math.max(old[0],Math.ceil((l-o.u-eps)/step)),Math.min(old[1],Math.floor((r-o.u+eps)/step))]);
 }
 return map;
}

function valid(lines,shift) {
 for(const line of lines) {
  const u=line.map(o=>o.u+(window(o)?shift.get(o.u)??0:0));
  for(let i=1;i<u.length;i++)
   if(u[i]-u[i-1]<pier+(line[i].width+line[i-1].width)/2-eps)return false;
  if(!rhythmic(u.filter((_,i)=>window(line[i]))))return false;
 }
 return true;
}

function alternatives(us,limits,lines) {
 const out=[];
 const [l,r]=limits.get(us[0]),[a,b]=limits.get(us.at(-1));
 for(let i=l;i<=r;i++)for(let j=a;j<=b;j++) {
  const start=us[0]+step*i,end=us.at(-1)+step*j;
  const shift=new Map(us.map((u,k)=>{
   const delta=start+(end-start)*k/(us.length-1)-u;
   return [u,clamp(Math.round(delta/step),...limits.get(u))*step];
  }));
  if(!valid(lines,shift))continue;
  const loss=[...shift.values()].reduce((s,x)=>s+x*x,0);
  out.push({shift,loss});
 }
 return out.sort((x,y)=>x.loss-y.loss);
}

export function adjustRhythm(project,widths,choice) {
 const p=structuredClone(project);
 p.input.fixed.forEach((xs,i)=>{
  const lines=rows(xs,p.input.level).map(line=>line.sort((a,b)=>a.u-b.u));
  const us=lines.map(line=>line.filter(window).map(o=>o.u)).find(u=>!rhythmic(u));
  if(!us)return;
  const list=alternatives(us,bounds(p.input,i,widths[i]),lines);
  if(!list.length)return;
  const {shift}=list[Math.min(choice,list.length-1)];
  for(const o of xs.filter(window))o.u=roundMeters(o.u+(shift.get(o.u)??0));
 });
 return p;
}

export function inset(project,widths) {
 const p=structuredClone(project);
 p.input.fixed.forEach((xs,i)=>{
  for(const o of xs.filter(window)){
   const margin=corner+o.width/2;
   const lower=Math.ceil((margin-o.u-eps)/step),upper=Math.floor((widths[i]-margin-o.u+eps)/step);
   o.u=roundMeters(o.u+step*clamp(0,lower,upper));
  }
 });
 return p;
}

const size=o=>[o.width,roundMeters(o.t-o.b)].join('/');
export function lift(project) {
 const p=structuredClone(project);
 const rise=new Map();
 for(const line of p.input.fixed.flatMap(xs=>rows(xs.filter(window),p.input.level))) {
  const top=Math.max(...line.map(o=>o.t));
  for(const o of line) {
   const delta=snap(top-o.t-recommendations[1][2]);
   rise.set(size(o),Math.max(delta,rise.get(size(o))??0));
  }
 }
 for(const o of p.input.fixed.flat().filter(window))o.t=roundMeters(o.t+rise.get(size(o)));
 return p;
}

export function resize(project,widths,delta) {
 const p=structuredClone(project),types=new Set();
 const {fixed,level,floors}=p.input;
 fixed.forEach((xs,i)=>{
  const wins=xs.filter(window);
  const area=wins.reduce((a,o)=>a+o.width*(o.t-o.b),0);
  const ratio=area/(level*floors*widths[i]);
  if(delta>0?ratio<.08-eps:ratio>.50+eps)for(const o of wins)types.add(size(o));
 });
 for(const o of fixed.flat().filter(window))if(types.has(size(o)))o.width=roundMeters(o.width+delta);
 return p;
}
