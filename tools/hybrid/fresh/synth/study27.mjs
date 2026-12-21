import {blocked,signedArea} from './wings.mjs';
const eps=1e-7;
const near=(x,y)=>Math.abs(x-y)<eps;

// Vertical clearance in metres above an absolute floor datum, in Three coordinates.
export function clearArea(triangles,limit){
 let total=0;
 for(const t of triangles){
  const poly=[];
  for(const [i,[x,y,z]] of t.entries()){
   const [u,v,w]=t[(i+1)%3];
   if(y>=limit)poly.push([x,z]);
   if((y-limit)*(v-limit)<0){
    const f=(limit-y)/(v-y);
    poly.push([x+f*(u-x),z+f*(w-z)]);
   }
  }
  total+=Math.abs(signedArea(poly));
 }
 return total;
}

export function route27(levels,next,outlet){
 const visited=new Set();
 let i=0;
 while(i!==outlet){
  if(visited.has(i)||!(levels[i]-levels[next[i]]>eps))return false;
  visited.add(i);
  i=next[i];
 }
 return visited.size>0&&Number.isFinite(levels[i]);
}

function drain(h,wall,top,edge){
 const parts=h.decor?.parts.filter(p=>p.wall===wall)??[];
 const range=(id,k=1)=>parts.filter(p=>p.id===id).flatMap(p=>p.points.map(q=>q[k]));
 const axis=id=>(Math.min(...range(id,0))+Math.max(...range(id,0)))/2;
 const gutter=range(116),hopper=range(118),pipe=range(117);
 if(!gutter.length||!hopper.length||!pipe.length)return false;
 const a=Math.min(...gutter),b=Math.min(...hopper);
 return near(axis(117),axis(118))&&near(a,Math.max(...hopper))&&near(b,Math.max(...pipe))&&
  route27([top,edge,a,b,Math.min(...pipe)],[1,2,3,4],4);
}

function joint(h,b){
 const w=h.walls[b.wall],{top}=w.join;
 const at=([x,z])=>Math.min(...b.planes.map(([a,d,c])=>a*x+d*z+c));
 const matches=top.every(([u,y])=>near(y,at(w.start.map((v,k)=>v+u*b.axis[k]))));
 const clear=w.openings.every(o=>{
  const zone=blocked(w,o.b,h.r.corner,h.r.roofGap);
  return !zone||o.u+o.width/2<=zone[0]+eps||o.u-o.width/2>=zone[1]-eps;
 });
 const result={wall:b.wall,matches,clear};
 if(b.roof!=='shed')return result;
 const edge=at(b.pts[1]),drop=top[0][1]-edge;
 const drained=matches&&near(at(b.pts[2]),edge)&&drain(h,b.walls[1],top[0][1],edge);
 return {...result,drop,drained};
}

function contact(h,d,slab,post){
 const [x,y,z]=post.center,[u,v,w]=slab.center;
 const on=(axis,k)=>Math.abs((x-u)*axis[0]-(z-w)*axis[1])+post.size[k]/2<=slab.size[k]/2+eps;
 const ground=([a,b,c])=>near(b,-h.c.base-Math.max(-c,0)*h.c.grade/100);
 return near(y+(post.size[1]+slab.size[1])/2,v)&&on(d.axis,0)&&on(d.normal,2)&&
  ground([x,y-post.size[1]/2,z])&&post.feet?.length===4&&post.feet.every(ground);
}

function support(h,d){
 const boxes=h.platforms.filter(b=>b.deck===d.id);
 const slab=boxes.find(b=>b.part==='slab');
 const contacts=boxes.filter(b=>b.part==='support'&&slab&&contact(h,d,slab,b)).length;
 return {deck:d.id,contacts,status:contacts===4?'posts':'unknown'};
}

export function inspect27(h){
 return {joints:h.blocks.map(b=>joint(h,b)),supports:h.decks.filter(d=>!d.original).map(d=>support(h,d))};
}
