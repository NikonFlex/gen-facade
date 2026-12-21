import * as standard from './roofForms.mjs';
import {signedArea} from './wings.mjs';
import {requireRule as check} from './rules.mjs';

const eps=1e-8;
const height=([a,b,c],[x,y])=>a*x+b*y+c;
const difference=(a,b)=>a.map((v,i)=>v-b[i]);
const next=(ring,i)=>ring[(i+1)%ring.length];

export function checkRoofForm(c){
 if(c.gableForm!=='compound')return standard.checkRoofForm(c);
 check(c.roof==='hip'&&c.rise>0,'Составная вальма требует положительного подъёма и типа hip');
 check(!c.roofView&&!c.ridgeLock&&!c.lightGoal&&!c.sunStudy&&!c.daylight&&!c.viewStudy,
  'Для составной вальмы отключите подбор, проекцию и расчёт освещения');
}

export function roofGroups(block){
 return block.roofForm?.groups??standard.roofGroups(block);
}

function edge([x,y],[u,v]){
 const L=Math.hypot(u-x,v-y);
 return [(y-v)/L,(u-x)/L,(x*v-y*u)/L];
}

// Supporting edges bound every component. A run around one notch allows
// the interior half-plane of ANY edge of the run. Distribute AND over OR
// to obtain the same max of minima as the existing cross-gable sampler.
function components(pts){
 const planes=pts.map((p,i)=>edge(p,next(pts,i)));
 const common=[],runs=[];
 let run=[];
 for(const a of planes){
  if(pts.some(p=>height(a,p)<-eps))run.push(a);
  else{
   common.push(a);
   if(run.length)runs.push(run);
   run=[];
  }
 }
 if(run.length)runs.push(run);
 return runs.reduce((groups,list)=>groups.flatMap(g=>list.map(a=>[...g,a])),[common]);
}

function cut(poly,line){
 const out=[];
 for(const [i,p] of poly.entries()){
  const q=next(poly,i),a=height(line,p),b=height(line,q);
  if(a>=-eps)out.push(p);
  if((a>eps&&b< -eps)||(b>eps&&a< -eps))
   out.push(p.map((x,j)=>x+(q[j]-x)*a/(a-b)));
 }
 return out;
}

// Clip one component into its active faces. Overlay the other components
// by splitting each face wherever another plane can overtake its height.
function pieces(groups,c){
 const {width:w,depth:d}=c,box=[[0,0],[w,0],[w,d],[0,d]];
 const planes=[...new Set(groups.flat())],cells=[];
 for(const plane of planes){
  let regions=[cut(box,plane)];
  for(const other of planes){
   const line=difference(plane,other);
   if(line.every(x=>Math.abs(x)<eps))continue;
   regions=regions.flatMap(r=>[cut(r,line),cut(r,line.map(x=>-x))]).filter(r=>signedArea(r)>eps);
  }
  for(const ring of regions){
   const mid=[0,1].map(k=>ring.reduce((s,p)=>s+p[k]/ring.length,0));
   const low=g=>g.reduce((a,b)=>height(a,mid)<=height(b,mid)?a:b);
   const active=groups.map(low).reduce((a,b)=>height(a,mid)>=height(b,mid)?a:b);
   if(active===plane)cells.push({ring,plane});
  }
 }
 return cells;
}

// Heights are affine between consecutive crossings. Checking all crossings
// along a wall also catches a gap away from its midpoint.
function wallTop(p,q,planes,at){
 const ensure=t=>check(Math.abs(at(p.map((x,j)=>x+(q[j]-x)*t)))<eps,'Разрыв карниза');
 ensure(0);
 for(const [i,a] of planes.entries())for(const b of planes.slice(0,i)){
  const line=difference(a,b),u=height(line,p),v=height(line,q);
  if(u*v<0)ensure(u/(u-v));
 }
}

function valleyEdges(cells){
 const sides=new Map(),edges=[];
 const key=p=>p.map(x=>Math.round(x/eps)).join(',');
 for(const {ring,plane} of cells)for(const [i,p] of ring.entries()){
  const q=next(ring,i),id=[key(p),key(q)].sort().join('/');
  const other=sides.get(id);
  if(!other){sides.set(id,plane);continue}
  const [a,b]=difference(plane,other);
  if(b*(q[0]-p[0])-a*(q[1]-p[1])>eps)edges.push([p,q]);
 }
 return edges;
}

function mesh(cells,lift){
 return cells.flatMap(({ring})=>ring.slice(2).map((p,i)=>[ring[0],ring[i+1],p])
  .filter(t=>signedArea(t)>eps).map(t=>t.map(lift)));
}

export function compound27(pts,c,H){
 check(pts.length<=10,'Составная вальма поддерживает до десяти вершин');
 const groups=components(pts),cells=pieces(groups,c);
 const area=cells.reduce((s,f)=>s+signedArea(f.ring),0);
 const at=p=>Math.max(...groups.map(g=>Math.min(...g.map(a=>height(a,p)))));
 const peak=Math.max(...cells.flatMap(f=>f.ring.map(at)));
 check(peak>eps&&Math.abs(area-signedArea(pts))<1e-6,'Скаты не покрывают этот контур');
 const scale=c.rise/peak,lift=p=>[p[0],H+at(p)*scale,-p[1]];
 const scaled=groups.map(g=>g.map(([a,b,k])=>[a*scale,b*scale,H+k*scale]));
 const triangles=mesh(cells,lift),valleys=valleyEdges(cells).map(e=>e.map(lift));
 const tops=pts.map((p,i)=>{
  const q=next(pts,i);
  wallTop(p,q,[...new Set(groups.flat())],at);
  return [[0,H],[Math.hypot(q[0]-p[0],q[1]-p[1]),H]];
 });
 return {kind:c.gableForm,groups:scaled,triangles,tops,valleys};
}

export function prepareRoofForm(h){
 if(h.c.gableForm!=='compound')return standard.prepareRoofForm(h);
 h.roofForm=h.planes;
 h.planes=h.roofForm.groups.flat();
}

export function roofFaces(h,w){
 if(h.roofForm?.kind!=='compound')return standard.roofFaces(h,w);
 if(w.block)return [];
 const [x,y]=w.start,[dx,dy]=difference(w.end,w.start);
 const project=([u,Y,z])=>[((u-x)*dx-(z+y)*dy)/w.length,Y];
 // Both SVG bounds and paint use these polygons. Interpolate the height
 // at each wall end before snapping residual roundoff to the wall span.
 const span=t=>cut(cut(t.map(project),[1,0,0]),[-1,0,w.length])
  .map(([u,Y])=>[Math.max(0,Math.min(w.length,u)),Y]);
 return h.roofForm.triangles.map(span).filter(face=>signedArea(face)>eps);
}
