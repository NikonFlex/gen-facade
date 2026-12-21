import {sizes,fit} from './fit.mjs';

const window=o=>o.kind==='window';
export function layout(h,reserve=0){
 const map=sizes(h,reserve);
 return h.walls.map(w=>fit(w,map,h.c.level,reserve));
}

export function owners(h,zones){
 return h.walls.map(w=>w.openings.map(o=>{
  const floor=1+Math.floor(o.b/h.c.level);
  const found=zones.filter(z=>z.wall===w.index&&z.floor===floor&&
   o.u-o.width/2>=z.from-1e-7&&o.u+o.width/2<=z.to+1e-7);
  if(found.length!==1)throw Error('Нарушена граница комнаты');
  return [found[0].id,o.kind];
 }));
}

export function diff(old,h){
 const windows=[],axes=[];
 for(const w of h.walls){
  const before=old.walls[w.index].openings;
  for(const [i,o] of w.openings.entries()){
   if(!window(o))continue;
   const a=before[i];
   windows.push({wall:w.index,index:i,center:o.u-a.u,width:o.width-a.width,
    height:(o.t-o.b)-(a.t-a.b),sill:o.b-a.b});
   for(const [j,b] of before.slice(0,i).entries()){
    if(window(b)&&Math.abs(b.u-a.u)<=.01000001)axes.push(Math.abs(w.openings[j].u-o.u)<=.01000001);
   }
  }
 }
 return {windows,pairs:axes.length,lost:axes.filter(x=>!x).length};
}
