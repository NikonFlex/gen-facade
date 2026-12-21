import {plantParts} from './yardGarden.mjs';
import {basis} from './decks.mjs';
import {screen,finishBoxes,siteBoxes} from './shade.mjs';
import {houseScreen} from './neighbours.mjs';
import {views} from './views.mjs';
import {level} from './yardTerrain.mjs';

export function yardRays(h,density=1){
 const fixed=[...h.platforms,...siteBoxes(h,false),...h.walls.flatMap(w=>finishBoxes(h,w))];
 const diff=(a,b)=>a.map((v,i)=>v-b[i]);
 const sum=arr=>arr.reduce((s,n)=>s+n,0);
 const samples=(n,f)=>Array.from({length:n},(_,i)=>f((i+.5)/n));
 const panes=h.walls.flatMap(w=>{
  const {point,axis,normal}=basis(w);
  return h.metrics.details[w.index].items.filter(o=>o.kind==='window'&&o.inner.b<h.c.level).map(o=>{
   const u=o.inner.u;
   const glazing=o.cells.map(c=>{
    const [a,b]=point(c.x+c.width/2,.001);
    return [a,c.y+c.height/2,-b];
   });
   return {w,u,axis,normal,glazing};
  });
 });

 function gardenBoxes(style,plan){
  return plan.items.flatMap(t=>plantParts(h,style,t).map(({points,z,depth})=>{
   const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);
   const x=Math.min(...xs),u=Math.max(...xs),y=Math.min(...ys),v=Math.max(...ys);
   return {center:[(x+u)/2,(y+v)/2,z+depth/2+level(t.z,plan.terrain?.sign??0)],size:[u-x,v-y,depth]};
  }));
 }
 function screens(boxes,limit=Infinity){
  const tests=boxes.map(b=>screen(b,null,limit));
  return (p,d)=>tests.some(fn=>fn(p,d));
 }
 const neighbours=h.metrics.neighbours?.volumes.map(v=>v.box)??[];
 const all=fixed.concat(neighbours);
 const structure=screens(all),short=screens(all,1-1e-8),body=houseScreen(h);
 const without=neighbours.length?screens(fixed):structure;
 function patio([x,z,u,v],height,deck=.12){
  return samples(4*density,t=>samples(3*density,q=>[x+t*(u-x),deck-h.c.base+height,z+q*(v-z)])).flat();
 }
 function perimeter(ring,high){
  const rays=[];
  for(let i=1;i<ring.length;i++){
   const [x,z]=ring[i],[u,v]=ring[(i+1)%ring.length];
   const n=Math.ceil(Math.hypot(u-x,v-z))*density;
   rays.push(...samples(n,t=>[x+t*(u-x),high-h.c.base,z+t*(v-z)]));
  }
  return rays;
 }
 function exposure(observers,targets,blocked){
  let bare=0,garden=0;
  for(const p of observers)for(const q of targets){
   const d=diff(q,p);
   if(body(p,d,1-1e-8)||short(p,d))continue;
   bare++;
   if(!blocked(p,d))garden++;
  }
  return [observers.length*targets.length,bare,garden];
 }
 // Use D81's real pane and frame intersection. Unknown partitions remain unknown.
 function windowLinks(targets,blocked,offset=0){
  let bare=0,garden=0;
  const connected=[];
  for(const pane of panes){
   const {w,axis,normal}=pane;
   const u=pane.u+offset,[ex,ez]=basis(w).point(u,-1);
   const eye=[ex,1.5,-ez];
   const local=targets.map(p=>{
    const dx=p[0]-w.start[0],dz=-p[2]-w.start[1];
    return [dx*axis[0]+dz*axis[1],dx*normal[0]+dz*normal[1],p[1]];
   });
   const indices=local.flatMap((p,i)=>p[1]>1e-6?[i]:[]);
   if(!indices.length)continue;
   const viewStudy={wall:w.index,floor:1,eye:[u,1,1.5],observers:indices.map(i=>local[i])};
   const rays=views({...h,c:{...h.c,viewStudy}}).observers;
   let count=0;
   rays.forEach((r,j)=>{
    if(r.state!=='unknown'||r.through!=='window')return;
    bare++;
    if(!blocked(eye,diff(targets[indices[j]],eye))){garden++;count++}
   });
   if(count)connected.push(w.index);
  }
  return [panes.length*targets.length,bare,garden,connected.length];
 }
 return {panes,diff,sum,samples,gardenBoxes,screens,body,structure,without,short,patio,perimeter,exposure,windowLinks};
}
