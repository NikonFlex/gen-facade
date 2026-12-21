import {level,terrainProfile,splitRing,stairway} from './yardTerrain.mjs';
import {paving} from './yardRoute.mjs';

// Shape coordinates (X, -Z, height) are rotated into the house frame.
export function surface(T,root,base,ring,style,sign,raw){
 const cut=raw?terrainProfile.origin:terrainProfile.wall;
 const parts=sign?splitRing(ring,cut):[ring];
 const low=Math.min(...ring.map(([,z])=>level(z,sign,raw)))-.38;
 for(const [index,part] of parts.entries()){
  const shape=new T.Shape(part.map(([x,z])=>new T.Vector2(x,-z)));
  const mesh=new T.ExtrudeGeometry(shape,{depth:1,bevelEnabled:false});
  const p=mesh.getAttribute('position');
  for(let i=0;i<p.count;i++){
   const h=raw?level(-p.getY(i),sign,true):index?level(cut-1,sign):0;
   p.setZ(i,p.getZ(i)===0?low:h);
  }
  mesh.computeVertexNormals();
  const lawn=new T.Mesh(mesh,[new T.MeshStandardMaterial({color:style.ground}),
   new T.MeshStandardMaterial({color:'#84725e'})]);
  lawn.rotation.x=-Math.PI/2;lawn.position.y=base;lawn.receiveShadow=true;root.add(lawn);
 }
}

// All ten demonstration plots have a single continuous span behind the house.
export function contours(ring,sign,base,solid){
 const {origin,grade}=terrainProfile;
 const end=Math.min(...ring.map(p=>p[1]));
 const pen=solid('#617153');
 for(let z=origin-.25/grade;z>end;z-=.25/grade){
  const xs=splitRing(ring,z)[1].filter(p=>p[1]===z).map(p=>p[0]);
  const a=Math.min(...xs),b=Math.max(...xs);
  if(b-a>.10)pen([(a+b)/2,base+level(z,sign,true)+.005,z],[b-a-.08,.008,.032]);
 }
}

export function retaining(ring,route,sign,base,solid){
 const stairs=stairway(route,sign),{wall}=terrainProfile;
 const high=level(wall-1,sign);
 const bottom=base+Math.min(0,high),top=base+Math.max(0,high);
 const stone=solid('#998979'),cap=solid('#cfbea4'),rail=solid('#49463e');
 const [left,rear,right,front]=stairs.box;
 const span=splitRing(ring,wall)[1].filter(p=>p[1]===wall).map(p=>p[0]);
 for(const [x,u] of [[Math.min(...span)+.12,left],[right,Math.max(...span)-.12]]){
  // The stair can reach the boundary inset. Two post centres need 35 mm each.
  if(u-x<=.07)continue;
  const n=Math.ceil((u-x)/1.35);
  for(let j=0;j<n;j++){
   const width=(u-x)/n;
   stone([x+width*(j+.5),(bottom+top)/2,wall],[width-.008,top-bottom,.18]);
  }
  cap([(x+u)/2,top+.035,wall],[u-x,.07,.23]);
  for(const y of [.48,.91])rail([(x+u)/2,top+y,wall],[u-x,.044,.045]);
  for(let j=0;j<=n;j++)rail([x+.035+(u-x-.07)*j/n,top+.46,wall],[.045,.92,.045]);
 }
 for(const {start,end,height} of stairs.steps){
  const h=height+base+.012-bottom;
  stone([stairs.x,bottom+(h-.026)/2,(start+end)/2],[right-left,h-.026,end-start]);
  cap([stairs.x,bottom+h-.013,(start+end)/2],[right-left,.026,end-start]);
 }
 for(const x of [left-.035,right+.035]){
  for(const [z,y] of [[front,base],[rear,base+high]])rail([x,y+.46,z],[.045,.92,.045]);
  const handrail=rail([x,base+high/2+.92,(front+rear)/2],[.05,.05,Math.hypot(high,front-rear)]);
  handrail.rotation.x=Math.atan2(high,front-rear);
 }
 return stairs;
}

export function pathTriangles(route,sign,base,stairs){
 const lanes=stairs?[[stairs.higherZ,0],[stairs.lowerZ,level(terrainProfile.wall-1,sign)]]:[[route,0]];
 return lanes.flatMap(([path,h])=>paving(path).flatMap(({vertices})=>{
  const [a,b,c,d]=vertices.map(([x,z])=>[x,base+h+.012,z]);
  return [[a,b,c],[a,c,d]];
 }));
}
