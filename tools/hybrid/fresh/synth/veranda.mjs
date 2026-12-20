import {requireRule as check} from './rules.mjs';
function distance(edges,start,end){
 const adj=new Map(),dist=new Map([[start,0]]),queue=[start];
 for(const [a,b] of edges){
  if(!adj.has(a))adj.set(a,[]);
  if(!adj.has(b))adj.set(b,[]);
  adj.get(a).push(b);adj.get(b).push(a);
 }
 for(const v of queue){
  if(v===end)return dist.get(v);
  for(const u of adj.get(v)??[])if(!dist.has(u)){
   dist.set(u,dist.get(v)+1);
   queue.push(u);
  }
 }
 return null;
}
export function connectivity(h){
 const {passages,rooms}=h.c,known=passages!==null;
 const nodes=new Map(rooms.filter(z=>z.id).map(z=>[z.id,z.floor]));
 const seen=new Set(),inside=passages??[];
 check(Array.isArray(inside),'Переходы задаются списком');
 for(const edge of inside){
  check(Array.isArray(edge)&&edge.length===2,'Переход связывает две комнаты');
  const [a,b]=edge,key=JSON.stringify(edge.slice().sort());
  check(nodes.has(a)&&nodes.has(b)&&a!==b&&nodes.get(a)===nodes.get(b)&&!seen.has(key),'Проверьте комнаты и этаж перехода');
  seen.add(key);
 }
 const links=h.metrics.decks.filter(d=>d.other);
 const graph=skip=>inside.concat(links.filter(d=>d!==skip).map(d=>[d.room,d.other.room]));
 return links.map(d=>{
  const a=d.room,b=d.other.room;
  if(!known&&!rooms.length)return {deck:d.id,from:null,to:null,known,withDeck:1,without:null,inside:null};
  check(a&&b&&a!==b,'Веранда требует выходы из разных именованных комнат');
  return {deck:d.id,from:a,to:b,known,withDeck:distance(graph(),a,b),
   without:known?distance(graph(d),a,b):null,inside:known?distance(inside,a,b):null};
 });
}
// Reverse the horizontal and depth axes at the far end without duplicating 3D boxes.
export function projected(h,w){
 const out=[];
 for(const p of h.platforms){
  if((p.wall??0)===w.index)out.push(p);
  else{
   const d=h.decks[p.deck];
   if(d?.across!==w.index)continue;
   const [x,y,z]=p.local;
   out.push({...p,local:[d.otherU+d.u-x,y,d.projection-z],feet:p.feet?.slice().reverse()});
  }
 }
 if(!h.decks.some(d=>d.across===w.index))return out;
 return out.sort((a,b)=>((a.local??a.center)[2]+a.size[2]/2)-((b.local??b.center)[2]+b.size[2]/2));
}
