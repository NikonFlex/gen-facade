import {radius} from './yardRoute.mjs';
// Parameters of a synthetic comparison, not code requirements. Z decreases uphill in the + case.
export const terrainProfile=Object.freeze({origin:-8,wall:-9.2,grade:.10,count:6,rise:.15,tread:.32});
const {origin,wall,grade,count,rise,tread}=terrainProfile;
const delta=count*rise;
export function level(z,sign,raw=false){
 return sign*(raw?Math.max(0,origin-z)*grade:z<wall?delta:0);
}
export function splitRing(ring,z){
 const parts=[[],[]];
 for(let i=0;i<ring.length;i++){
  const p=ring[i],q=ring[(i+1)%ring.length];
  if(p[1]>=z)parts[0].push(p);
  if(p[1]<=z)parts[1].push(p);
  if((p[1]-z)*(q[1]-z)<0){
   const point=[p[0]+(q[0]-p[0])*(z-p[1])/(q[1]-p[1]),z];
   for(const part of parts)part.push(point);
  }
 }
 return parts;
}

// Signed triangle fans integrate an affine height difference on each strip.
// Split first at the wall and then at the intersection of slope and garden level.
function integral(ring,offset){
 let sum=0;
 for(let i=0;i<ring.length;i++){
  const [x,z]=ring[i],[u,v]=ring[(i+1)%ring.length];
  sum+=(x*v-z*u)*(offset+grade*(z+v)/3)/2;
 }
 return Math.abs(sum);
}
export function earthworks(ring,sign){
 const rear=splitRing(ring,origin)[1];
 const [near,far]=splitRing(rear,wall);
 const [bank,tip]=splitRing(far,origin-delta/grade);
 const cut=integral(near,-grade*origin)+integral(tip,delta-grade*origin);
 const fill=integral(bank,delta-grade*origin);
 return sign>0?{cut,fill}:{cut:fill,fill:cut};
}

// Five horizontal treads between two landings. The high landing is the sixth rise.
export function stairway(route,sign){
 const run=(count-1)*tread;
 const front=wall+(sign>0?run:0),rear=front-run;
 const i=route.findIndex(([x,z],k)=>k>0&&z<rear&&route[k-1][1]>front&&route[k-1][0]===x);
 if(i<0||![-1,1].includes(sign)||route.some(([,z],k)=>k<i?z<=wall:z>=wall))throw Error('Для лестницы нужен прямой участок через стенку');
 const x=route[i][0];
 const steps=Array.from({length:count-1},(_,j)=>({
  start:front-(j+1)*tread,end:front-j*tread,height:sign*(j+1)*rise
 }));
 return {x,steps,box:[x-radius,rear,x+radius,front],
  lowerZ:[[x,rear],...route.slice(i)],higherZ:[...route.slice(0,i),[x,front]]};
}
