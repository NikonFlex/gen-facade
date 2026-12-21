import {roofAt} from './core.mjs';

// Keep the gallery 3.0 protocol. Distances are local to the start of each wall.
const close=(a,b)=>Math.abs(a-b)<1e-6;
function bounds(p){
 const xs=p.points.map(q=>q[0]),ys=p.points.map(q=>q[1]);
 const l=Math.min(...xs),r=Math.max(...xs);
 return {l,r,u:(l+r)/2,low:Math.min(...ys),high:Math.max(...ys)};
}

function lowEdge(h,w){
 const block=w.block?h.blocks.find(b=>b.id===w.block):h;
 const [x,y]=w.start,dx=w.end[0]-x,dy=w.end[1]-y;
 const a=x+dx/2,b=y+dy/2,step=.02/w.length;
 const height=(x,y)=>roofAt(block===h?h:block.planes,x,y);
 const edge=height(a,b);
 return w.top.every(([,z])=>close(z,edge))&&height(a-dy*step,b+dx*step)>edge;
}

function connected(pipe,boxes){
 const hopper=boxes(118).find(p=>close(p.u,pipe.u)&&close(p.low,pipe.high));
 const throat=hopper&&boxes(118).find(p=>close(p.u,pipe.u)&&close(p.low,hopper.high));
 if(!throat||!boxes(119).some(p=>close(p.u,pipe.u)))return false;
 const channel=boxes(116).filter(p=>close(p.low,throat.high));
 const left=channel.find(p=>p.r>throat.l&&p.r<pipe.u);
 const right=channel.find(p=>p.l<throat.r&&p.l>pipe.u);
 if(!left||!right||!close((left.r+right.l)/2,pipe.u))return false;
 return boxes(117).some(p=>close(p.u,pipe.u)&&close(p.high,pipe.low)&&p.low<pipe.low);
}

export function outlets(h){
 const found=[];
 for(const w of h.walls){
  const parts=h.decor?.parts.filter(p=>p.wall===w.index)??[];
  if(!parts.some(p=>p.id===117)||!lowEdge(h,w))continue;
  const boxes=id=>parts.filter(p=>p.id===id).map(bounds);
  for(const pipe of boxes(117).filter(p=>p.high-p.low>1)){
   if(connected(pipe,boxes))found.push({wall:w.index+1,u:+pipe.u.toFixed(3)});
  }
 }
 return found;
}
