// Axis triples stay [x slope, plan-depth slope, height]. Each convex component
// is a lower envelope. A cross gable is the union of two such roof volumes.
import {requireRule as check} from './rules.mjs';

export function checkRoofForm(c){
 if(c.gableForm==null)return;
 check(['half','cross'].includes(c.gableForm),'Неизвестная форма щипцов');
 check(c.roof==='gable'&&c.plan==='bar'&&!c.points&&!c.bay&&!c.recess,
  'Для этой кровли нужен прямоугольный основной объём и двускатная крыша');
 check(!c.fold&&!c.ridgeLock&&!c.roofView,'Снимите излом, привязку конька и подбор проекции');
 const requests=[c.decor?.items,c.decor?.required].filter(Array.isArray).flat();
 const incompatible=requests.find(id=>[122,124,125,126,131,132].includes(id)||id===123&&c.gableForm==='cross');
 check(incompatible===undefined,'Измените форму крыши или снимите деталь '+incompatible);
 check(!(c.gableForm==='half'&&Array.isArray(c.decor?.forbid)&&c.decor.forbid.includes(123)),
  'Полувальма запрещена в оформлении');
}

export function roofGroups(block){
 const p=block.planes;
 return block.roofForm?.kind==='cross'?[p.slice(0,2),p.slice(2)]:[p];
}

export function prepareRoofForm(h){
 const {c,eaves:H}=h,kind=c.gableForm;
 if(kind==null)return;
 if(kind==='half'){
  check(h.roofVariant===123&&h.planes.length===4,'Нужны плоскости полувальмы');
  h.roofForm={kind};
  return;
 }
 const {width:W,depth:D,rise:R}=c,x=W*c.ridgeAt,z=D/2,peak=H+R;
 const center=[x,peak,-z],tips=[[x,peak,0],[W,peak,-z],[x,peak,-D],[0,peak,-z]];
 const corners=h.pts.map(([u,v])=>[u,H,-v]);
 // Plan depth is -Z in the exported mesh. Positive plan winding gives upward normals.
 const triangles=tips.flatMap((tip,i)=>[
  [corners[i],tip,center],[tip,corners[(i+1)%4],center]
 ]);
 const tops=[x,z,W-x,z].map((u,i)=>[[0,H],[u,peak],[i%2?D:W,H]]);
 h.planes=[...h.planes,[0,R/z,H],[0,-R/z,H+2*R]];
 h.roofForm={kind,tops,triangles};
}

// Only surfaces above the wall profile are visible in orthographic elevation.
// Compute the truncated ridge from the actual two end planes of variant 123.
export function roofFaces(h,w){
 if(!h.roofForm||w.block)return [];
 const {width:W,ridgeAt,rise}=h.c,Y=h.eaves+rise;
 const L=w.length,[left,right]=[w.top[0],w.top.at(-1)];
 if(h.roofForm.kind==='cross'){
  const tip=w.top[1];
  return [[left,tip,[0,Y]],[tip,right,[L,Y]]];
 }
 if(w.index%2){
  const [front,back]=h.planes.slice(2).map(([,s,b])=>(Y-b)/s);
  const [a,b]=w.index===1?[front,back]:[L-back,L-front];
  // The clipped gable still rises above the side wall at both ends.
  const ends=h.planes.slice(2).map(([,s,y],i)=>y+i*L*s);
  const [lo,hi]=w.index===1?ends:ends.reverse();
  return [[left,right,[L,hi],[b,Y],[a,Y],[0,lo]]];
 }
 const tip=w.index===0?W*ridgeAt:W*(1-ridgeAt);
 return [[w.top[1],w.top.at(-2),[tip,Y]]];
}
