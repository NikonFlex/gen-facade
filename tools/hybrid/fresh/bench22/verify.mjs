import {generate,elevation21,sheet} from '../synth/core.mjs';
import {profiles21} from '../synth/styles21.mjs';
import {effects21} from '../synth/appearance21.mjs';
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const eps=1e-7;
const read=name=>JSON.parse(readFileSync(name,'utf8'));
const digest=value=>createHash('sha256').update(JSON.stringify(value)).digest('hex');
const unique=arr=>[...new Set(arr)];
const sorted=arr=>unique(arr).sort((a,b)=>a-b);
const range=xs=>[Math.min(...xs),Math.max(...xs)];
const overlaps=([a,b],[c,d])=>Math.min(b,d)-Math.max(a,c)>eps;
const subtract=(a,b)=>a.map((v,i)=>v-b[i]);
const cross=([x,y,z],[u,v,w])=>[y*w-z*v,z*u-x*w,x*v-y*u];
const dot=([x,y,z],[u,v,w])=>x*u+y*v+z*w;
const finite=xs=>xs.every(Number.isFinite);
function body(id,key,points,edges,normals){
 assert(points.every(finite),'invalid vertex '+key);
 const box=[0,1,2].map(i=>range(points.map(p=>p[i])));
 assert(box.every(([l,r])=>r-l>eps),'degenerate solid '+key);
 return {id,key,points,edges,normals,box};
}
function extrude(p,w){
 const [x,z]=w.start,[a,b]=w.end;
 const len=Math.hypot(a-x,b-z),dx=(a-x)/len,dz=(b-z)/len;
 const axis=[dz,0,dx];
 const face=p.points.map(([u,y])=>[x+dx*u+dz*p.z,y,-z-dz*u+dx*p.z]);
 const edges=face.map((v,i)=>subtract(v,face[(i+1)%face.length]));
 const back=face.map(v=>v.map((q,i)=>q+axis[i]*p.depth));
 assert(p.depth>0&&face.length>=3&&Math.abs(p.points.reduce((s,[x,y],i)=>{
  const [u,v]=p.points[(i+1)%face.length];
  return s+x*v-y*u;
 },0))>1e-12,'invalid prism '+p.key);
 return body(p.id,p.key,[...face,...back],[axis,...edges],[axis,...edges.map(e=>cross(axis,e))]);
}
function rooftop(id,solid,i){
 const edges=[],normals=[];
 for(const [a,b,c] of solid.triangles){
  edges.push(subtract(a,b),subtract(b,c),subtract(c,a));
  normals.push(cross(subtract(b,a),subtract(c,a)));
 }
 return body(id,'roof-'+id+'-'+i,solid.triangles.flat(),edges,normals);
}
// A disjoint projection proves separation even for concave profiles; a hit may
// overstate contact on a concavity. Reject those candidates for manual review.
function separated(a,b,axis){
 const len=Math.hypot(...axis);
 if(len<1e-12)return false;
 const unit=axis.map(x=>x/len);
 const project=solid=>range(solid.points.map(p=>dot(p,unit)));
 return !overlaps(project(a),project(b));
}
function contact(a,b){
 if(!a.box.every((r,i)=>overlaps(r,b.box[i])))return false;
 for(const n of [...a.normals,...b.normals])if(separated(a,b,n))return false;
 for(const v of a.edges)for(const w of b.edges)if(separated(a,b,cross(v,w)))return false;
 return true;
}
export function checkPrisms(h){
 const roof=h.decor.rooftop;
 const solids=h.decor.parts.map(p=>extrude(p,h.walls[p.wall]));
 if(roof)solids.push(...roof.solids.map((s,i)=>rooftop(roof.id,s,i)));
 for(let i=0;i<solids.length;i++){
  const a=solids[i];
  for(let j=0;j<i;j++){
   const b=solids[j];
   if(a.id!==b.id&&contact(a,b))throw Error('potential 3D overlap '+a.key+' vs '+b.key);
  }
 }
 return solids.length;
}
function wallHeight(w,u){
 const heights=[];
 w.top.slice(1).forEach(([v,t],i)=>{
  const [a,b]=w.top[i];
  if(v>a+eps&&u>=a-eps&&u<=v+eps)heights.push(b+(t-b)*(u-a)/(v-a));
 });
 assert(heights.length,'missing roof line');
 return Math.min(...heights);
}
function rectangle(o){
 return [[o.u-o.width/2,o.u+o.width/2],[o.b,o.t]];
}
function checkWall(w){
 const boxes=w.openings.map(rectangle);
 for(const [i,[[l,r],[b,t]]] of boxes.entries()){
  const label=w.index+'/'+i;
  assert(finite([l,r,b,t])&&r>l&&t>b&&l>=-eps&&r<=w.length+eps,'opening outside wall '+label);
  const corners=w.top.filter(([u])=>l<u&&u<r).map(([,y])=>y);
  assert(t<=Math.min(wallHeight(w,l),wallHeight(w,r),...corners)+eps,'opening through roof '+label);
  for(const [x,y] of boxes.slice(0,i)){
   assert(!(overlaps(x,[l,r])&&overlaps(y,[b,t])),'opening overlap '+label);
  }
 }
}
export function checkOpenings(h,input){
 const os=h.walls.map(w=>w.openings);
 if(input.fixed)assert.deepEqual(os,input.fixed,'fixed');
 if(input.keep?.length)for(const k of input.keep)assert.deepEqual(os[k.wall],k.openings,'keep');
 assert(os.flat().some(o=>o.kind==='entry'),'missing entrance');
 h.walls.forEach(checkWall);
 return os.flat().length;
}
export function checkLog(h){
 const {log,parts,rooftop}=h.decor;
 assert(parts.length||rooftop?.solids.length,'empty decor');
 const applied=log.filter(r=>r.status==='applied');
 const printable=applied.filter(r=>!effects21.includes(r.id));
 assert(printable.length,'empty application');
 assert(unique(parts.map(p=>p.key)).length===parts.length,'duplicate prism key');
 assert.deepEqual(sorted(printable.map(r=>r.id)),sorted([...parts.map(p=>p.id),...rooftop?[rooftop.id]:[]]),'log vs parts');
 for(const r of log){
  assert(['skip','applied'].includes(r.status)&&r.reason,'missing status/reason');
  const n=r.id===rooftop?.id?rooftop.solids.length:parts.filter(p=>p.id===r.id&&(r.wall===null||p.wall===r.wall)).length;
  if(!effects21.includes(r.id))assert(n===r.count,'count '+r.id+'@'+r.wall);
  assert((r.status==='skip')===(r.count===0),'count vs status');
 }
 return sorted(applied.map(r=>r.id));
}
function comparePolygon(shape,coords,color,bounds){
 assert(shape&&color===shape.color,'SVG color');
 const points=coords.split(' ').map(q=>q.split(',').map(Number));
 assert(points.length===shape.points.length,'SVG point count');
 const [x,y,w,h]=bounds;
 points.forEach(([u,v],i)=>{
  const [a,b]=shape.points[i];
  assert(Math.abs(u-a)<eps&&Math.abs(v+b)<eps,'SVG projection');
  assert(u>=x-eps&&v>=y-eps&&u<=x+w+eps&&v<=y+h+eps,'SVG crop');
 });
}
export function checkSVG(h,svg,index){
 assert(svg.startsWith('<svg ')&&svg.endsWith('</svg>')&&!/NaN|Infinity|undefined/.test(svg),'invalid SVG');
 const bounds=svg.match(/viewBox="([^"]+)"/)[1].split(' ').map(Number);
 assert(finite(bounds)&&bounds.length===4&&bounds[2]>0&&bounds[3]>0,'invalid SVG frame');
 const match=p=>index===undefined||p.wall===index;
 const keyed=new Map(h.decor.parts.filter(match).map(p=>[p.key,p]));
 const roof=h.decor.rooftop,faces=(roof?.projection??[]).filter(match);
 if(index===undefined)faces.sort((a,b)=>a.wall-b.wall);
 let i=0;
 for(const [,mode,key,coords,color] of svg.matchAll(/<g data-gf21(-roof)?="([^"]+)"><polygon points="([^"]+)" fill="([^"]+)"\/><\/g>/g)){
  if(mode)assert.equal(key,String(roof.id));
  const shape=mode?faces[i++]:keyed.get(key);
  if(!mode)keyed.delete(key);
  comparePolygon(shape,coords,color,index===undefined?[-1e9,-1e9,2e9,2e9]:bounds);
 }
 assert.equal(keyed.size,0,'SVG mapping');
 assert.equal(i,faces.length,'SVG roof mapping');
}
export function checkGeometry(h,input){
 const count=checkOpenings(h,input);
 const applied=checkLog(h);
 const solids=checkPrisms(h);
 const svg=sheet(h);
 checkSVG(h,svg);
 h.walls.forEach(w=>checkSVG(h,elevation21(h,w),w.index));
 const base=digest(h.walls.map(w=>[w.start,w.end,w.top,w.openings]));
 const requested=sorted(h.decor.log.map(r=>r.id));
 const profile=profiles21.find(p=>digest(sorted(p.items))===digest(requested))?.id??null;
 return {profile,requested,applied,openings:count,solids,walls:h.walls.length,base,svg:digest(svg)};
}
function audit(row,lib){
 const input=structuredClone(row.input),h=generate(lib,input),copy=generate(lib,structuredClone(row.input));
 assert.deepEqual(input,row.input,'mutated input');
 assert.equal(digest(h),digest(copy),'nondeterministic output');
 const report=checkGeometry(h,input);
 assert.equal(report.profile,row.style,'profile mismatch');
 assert.deepEqual(report.applied,sorted(row.applied),'applied mismatch');
 assert.deepEqual(h.decor.log,row.log,'journal mismatch');
 assert.equal(report.svg,digest(sheet(copy)),'nondeterministic SVG');
 return {id:row.id,...report};
}
function summary(rows){
 const valid=rows.filter(r=>!r.error),profiles={};
 for(const r of valid)profiles[r.profile]=(profiles[r.profile]??0)+1;
 const sum=k=>valid.reduce((s,r)=>s+r[k],0);
 const uniqueCount=k=>unique(valid.map(r=>r[k])).length;
 return {total:rows.length,passed:valid.length,ids:unique(rows.map(r=>r.id)).length,
  walls:sum('walls'),openings:sum('openings'),solids:sum('solids'),
  uniqueBase:uniqueCount('base'),uniqueSVG:uniqueCount('svg'),profiles};
}
if(import.meta.url===pathToFileURL(process.argv[1]??'').href){
 const lib=read(process.argv[2]),src=read(process.argv[3]).cards;
 for(const p of profiles21){
  const cards=src.filter(c=>c.style===p.id);
  assert.equal(cards.length,5);
  assert.equal(unique(cards.map(c=>c.input.width/c.input.depth)).length,5);
  assert(unique(cards.map(c=>c.input.plan+c.input.floors)).length>=2);
 }
 const rows=src.map(r=>{try{return audit(r,lib)}catch(e){return {id:r.id,error:e.message.slice(0,200)}}});
 const counts=summary(rows);
 const report={counts,catalog:digest(lib),inputs:digest(src),rows};
 writeFileSync(process.argv[4],JSON.stringify(report,null,2));
 console.log(counts,rows.filter(r=>r.error).slice(0,10));
 if(counts.passed!==counts.total||counts.ids!==counts.total||counts.uniqueSVG!==counts.total||counts.uniqueBase!==counts.total)process.exitCode=1;
}
