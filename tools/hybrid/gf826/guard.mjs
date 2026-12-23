import assert from 'node:assert/strict';
import {localPoint21} from '../fresh/synth/decor21.mjs';

const eps=1e-6;
export const pillar=id=>[5,6,7].includes(id);
export const screen=id=>[57,58].includes(id);
function rect(p){
 const xs=p.points.map(([x])=>x),ys=p.points.map(([,y])=>y);
 const left=Math.min(...xs),right=Math.max(...xs);
 return {x:(left+right)/2,width:right-left,low:Math.min(...ys),high:Math.max(...ys)};
}

export function boxes(h){
 return h.decor.parts.filter(p=>pillar(p.id)||screen(p.id)).map(p=>{
  const w=h.walls[p.wall],{x,width,low,high}=rect(p);
  const center=localPoint21(w,x,(low+high)/2,p.z+p.depth/2);
  const size=[width,high-low,p.depth];
  assert(center.every(Number.isFinite)&&size.every(x=>Number.isFinite(x)&&x>0));
  return {center,size,angle:Math.atan2(w.end[1]-w.start[1],w.end[0]-w.start[0])};
 });
}

// Match each original section to one section of the same axis in wall order.
function axes(h){
 const parts=h.decor.parts.filter(p=>pillar(p.id)).map(p=>({...rect(p),id:p.id,wall:p.wall}));
 parts.sort((a,b)=>a.wall-b.wall||a.x-b.x);
 const groups=[];
 for(const p of parts){
  const g=groups.at(-1);
  if(g&&p.wall===g.wall&&Math.abs(p.x-g.x)<eps)g.parts.push(p);
  else groups.push({wall:p.wall,x:p.x,parts:[p]});
 }
 for(const g of groups)g.parts.sort((a,b)=>a.id-b.id||a.low-b.low);
 return groups;
}

export function consistent(base,h){
 const before=axes(base),after=axes(h);
 if(before.length!==after.length)return false;
 for(const [i,a] of before.entries()){
  const b=after[i];
  if(a.wall!==b.wall||Math.abs(a.x-b.x)>.05+eps||a.parts.length!==b.parts.length)return false;
  const scale=b.parts[0].width/a.parts[0].width;
  if(!(scale>=.8-eps&&scale<=1+eps))return false;
  for(const [j,p] of a.parts.entries()){
   const q=b.parts[j];
   if(q.id!==p.id||Math.abs(q.low-p.low)>eps||Math.abs(q.high-p.high)>eps||
    Math.abs(q.width-scale*p.width)>eps)return false;
  }
 }
 // Rails and the roller box sit at z=0. Every forward slat must span the glass.
 const covers=model=>model.decor.parts.filter(p=>screen(p.id)&&p.z>0);
 const panels=covers(h);
 if(panels.length!==covers(base).length)return false;
 return panels.every(p=>{
  const o=h.walls[p.wall].openings[p.opening],r=rect(p);
  return r.width+eps>=o.width+2*Math.abs(r.x-o.u);
 });
}
