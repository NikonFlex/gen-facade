import * as T from './three.module.js';
import {edges,validate} from './volumes.mjs';

const palette={coal:'#454641',oak:'#b18052',sand:'#bd8051',cream:'#f5e7cc',stone:'#b5ac99',cedar:'#9c5330',brick:'#aa503d',zinc:'#495155',sage:'#8f9c82'};
const steel='#353d40',light='#fff3d4',wood='#af7649',concrete='#aa9e89',glass='#446374',ink='#242e31';
export function build(h,site=false,white=false){
 validate(h);
 const group=new T.Group(), batches=new Map();
 function face(c,...pts){
  if(!batches.has(c))batches.set(c,[]);
  for(let i=2;i<pts.length;i++)batches.get(c).push(...pts[0],...pts[i-1],...pts[i]);
 }
 const world=(x,y,z)=>[x,y,z];
 function box(c,x,y,z,w,v,d,P=world){
  if(Math.min(w,v,d)<1e-6)return;
  const point=(i,j,k)=>P(x+i*w/2,y+j*v/2,z+k*d/2);
  const a=point(-1,-1,1),b=point(1,-1,1),r=point(1,1,1),s=point(-1,1,1),
        e=point(-1,-1,-1),f=point(1,-1,-1),g=point(1,1,-1),k=point(-1,1,-1);
  face(c,a,b,r,s);face(c,f,e,k,g);face(c,e,a,s,k);face(c,b,f,g,r);face(c,s,r,g,k);face(c,f,b,a,e);
 }
 function plate(c,pts,depth){
  const down=pts.map(([x,y,z])=>[x,y-depth,z]);
  face(c,...pts);face(c,...down.slice().reverse());
  pts.forEach((v,i)=>{const j=(i+1)%pts.length;face(c,down[i],down[j],pts[j],v)});
 }
 function wall(p,e){
  const {x,z,dx,dz,len,row}=e,H=p.Y-p.y;
  const P=(u,y,v)=>[x+dx*u-dz*v,p.y+y,z+dz*u+dx*v];
  const B=(...a)=>box(...a,P);
  const c=h.tone?.[p.finish]??palette[p.finish],trim=h.id===4?light:ink;
  const horizontal=['brick','stone','zinc'].includes(p.finish);
  const step={brick:.11,stone:.34,zinc:.19,oak:.15,coal:.17,cedar:.14,sage:.2}[p.finish];
  function panel(a,b,l,t){
   if(p.roof[0]==='base')t=Math.min(t,H-.14);
   if(b-a<.00001||t-l<.00001)return;
   B(c,(a+b)/2,(l+t)/2,-.08,b-a,t-l,.16);
   if(!step||white)return;
   const shade=h.tone?new T.Color(c).multiplyScalar(.69).getStyle():{stone:'#90877a',brick:'#d49978',zinc:'#333d3f',coal:'#343936',cedar:'#764126',oak:'#92633c',sage:'#697c68'}[p.finish];
   if(horizontal){
    for(let i=Math.ceil((l+.01)/step);i*step<t-.005;i++){
     B(shade,(a+b)/2,i*step,.001,b-a,.009,.006);
     if(p.finish==='brick')for(let u=.16*(i%2)+.32*Math.ceil((a+.01-.16*(i%2))/.32);u<b;u+=.32){
      const high=Math.min(t,i*step+step);
      B(shade,u,(i*step+high)/2,.001,.008,high-i*step,.005);
     }
    }
   }else for(let u=Math.ceil((a+.02)/step)*step;u<b-.015;u+=step)
    B(shade,u,(l+t)/2,.008,.025,t-l,.027);
  }
  const ys=[...new Set([0,H,...row.flatMap(o=>o.slice(2,4))])].sort((a,b)=>a-b);
  for(let i=1;i<ys.length;i++){
   const l=ys[i-1],t=ys[i];
   let start=0;
   for(const [u,w] of row.filter(o=>o[2]<=l&&o[3]>=t).sort((a,b)=>a[0]-b[0])){
    panel(start,u-w/2,l,t);start=u+w/2;
   }
   panel(start,len,l,t);
  }
  for(const [u,w,b,t,n,kind] of row){
   const door=kind==='entry',hh=t-b,m=(b+t)/2;
   B(ink,u,m,-.12,w,hh,.06);
   B(door?wood:glass,u,m,-.07,w-.08,hh-.08,.05);
   for(const k of [-1,1]){
    B(trim,u+k*(w/2-.022),m,0,.088,hh+.095,.14);
    B(trim,u,m+k*(hh/2-.022),0,w,.088,.14);
   }
   if(door){
    B(steel,u+w/2+.24,1.88,.08,.105,.36,.15);
    B(light,u+w/2+.24,1.88,.158,.083,.253,.015);
    for(let i=-4;i<=4;i++)B('#865333',u+w*i/10,m,-.036,.013,hh-.14,.027);
    B('#e4c487',u+w*.31,1.05,.05,.034,.62,.066);
   }else{
    for(let i=1;i<n;i++)B(trim,u-w/2+i*w/n,m,-.014,.055,hh,.082);
    if([4,6].includes(h.id)){
     B(trim,u,t-.54,-.003,w,.052,.09);
     if(h.id===4&&n%2)B(trim,u,m,-.01,.042,hh,.07);
    }
    if(kind==='window')B(h.id===4?light:steel,u,b-.045,.044,w+.18,.075,.19);
    if(!white)B('#769097',u,t-.23,-.042,w-.16,.19,.004);
   }
  }
  if(h.id===4&&p.finish==='brick'){
   B(light,len/2,3.15,.019,len,.072,.069);
   B(light,len/2,H-.096,.019,len,.13,.115);
  }
  if(p.y===0||h.id===3)B(concrete,len/2,-.17,-.1,len,.34,.18);
  if(p.finish==='oak'&&h.id===5)B(ink,len/2,.083,.01,len,.16,.12);
 }
 function roof(p){
  const {x,X,z,Z,Y,points}=p,W=X-x,D=Z-z;
  const [type,a,b]=p.roof,metal=h.id===6?'#416763':h.id===3?'#3e4242':'#343e45';
  if(type==='flat'||type==='base'){
   const base=type==='base',e=base?.042:h.id===5?.3:.12;
   box(steel,(x+X)/2,Y+(base?-.07:.05),(z+Z)/2,W+2*e,.14,D+2*e);
   if(!base)box('#84817a',(x+X)/2,Y+.124,(z+Z)/2,W+e,.014,D+e);
   return;
  }
  if(type==='pyramid'){
   const top=[0,Y+a,3],rim=points.map(([u,v])=>[u*1.1,Y-.15,3+(v-3)*1.1]);
   rim.forEach((v,i)=>{
    const end=rim[(i+1)%rim.length];
    plate(metal,[v,end,top],.16);
    for(let j=0;j<9;j++){
     const at=k=>v.map((q,r)=>q+(end[r]-q)*k/9+(r===1?.018:0));
     face('#618680',at(j),at(j+.085),[0,Y+a+.02,3]);
    }
   });
   box(steel,0,Y+a+.05,3,.32,.16,.32);
   return;
  }
  const side=type==='ridge',peak=x+W*a;
  const height=u=>side?b*(u<peak?(u-x)/(peak-x):(X-u)/(X-peak)):Math.abs(a)*(a>0?(u-x)/W:(X-u)/W);
  const facets=side?[[x,peak],[peak,X]]:[[x,X]];
  for(const [l,r] of facets){
   for(const v of [z,Z]){
    const f=[[l,Y,v],[r,Y,v],[r,Y+height(r),v],[l,Y+height(l),v]];
    face(h.tone?.[p.finish]??palette[p.finish],...f.filter((q,i)=>i<2||q[1]>Y));
   }
   const lo=l-(l===x&&!(h.id===3&&x===0)?.24:0),hi=r+(r===X&&!(h.id===3&&X===0)?.24:0);
   const pt=(u,v,d=0)=>[u,Y+.17+height(u)+d,v];
   plate(metal,[pt(lo,Z+.32),pt(hi,Z+.32),pt(hi,z-.32),pt(lo,z-.32)],.18);
   for(let v=z-.27;v<Z+.25;v+=.48)face('#566168',pt(lo,v,.012),pt(hi,v,.012),pt(hi,v+.023,.012),pt(lo,v+.023,.012));
  }
  if(type==='ridge'){
   for(const v of [z,Z]){
    const sign=v===z?-1:1;
    if(h.id===4){
     box(light,peak,Y+.97,v+sign*.055,.72,.84,.12);
     for(let j=-2;j<=2;j++)box(steel,peak,Y+.97+.123*j,v+sign*.12,.54,.07,.045);
    }else if(!white){
     for(let u=x+.09;u<X;u+=.17)
      box(h.tone?new T.Color(h.tone[p.finish]).multiplyScalar(.69).getStyle():'#343936',u,Y+height(u)/2,v+sign*.018,.026,height(u),.029);
    }
   }
  }
  for(const u of [x,X])if(height(u)>0)
   box(h.tone?.[p.finish]??palette[p.finish],u+(u===x?.06:-.06),Y+height(u)/2,(z+Z)/2,.12,height(u),D);
 }
 for(const p of h.parts){
  edges(p).forEach(e=>wall(p,e));roof(p);
  plate(steel,p.points.map(([x,z])=>[x,p.y+.002,z]),.16);
 }
 function deck(x,z,w,d,y=0){
  box('#88624b',x,y-.105,z,w,.19,d);
  for(let k=0;k<Math.floor(d/.16);k++)box('#b8875c',x,y-.007,z-d/2+.08+k*.16,w,.018,.152);
 }
 function porch(x,z,w,d,y,posts=true){
  box(steel,x,y+2.86,z+d/2,w,.14,d);
  box(wood,x,y+2.77,z+d/2,w-.08,.058,d-.08);
  if(posts)for(const sign of [-1,1])box(wood,x+sign*(w/2-.12),y+1.39,z+d-.11,.14,2.78,.14);
 }
 if(h.id===1){
  deck(3,2,8,4);porch(5.95,0,2.08,1.85,0);
  box(steel,-5.7,5.9,-2,.52,1.94,.52);
 }else if(h.id===2){
  deck(0,.84,7,3.68);porch(0,-1,7,2.07,0,h.forecourt.posts.length>0);
  const [u,v,a,b]=h.forecourt.obstacles[0];
  for(let i=0;i<10;i++)box(wood,u+.035+i*(v-u-.07)/9,1.4,(a+b)/2,.069,2.8,b-a);
  box(steel,2.74,2.81,2.55,1.51,.1,.15);
 }else if(h.id===3){
  deck(-8,0,2,6);deck(1.46,3.9,2.92,1.8,1.5);
  const [l,r,start,end]=h.forecourt.obstacles[0];
  const run=(end-start)/10;
  for(let i=0;i<10;i++){
   const z=end-run*(i+.5);
   box(concrete,(l+r)/2,.075*(i+1)-.15,z,r-l,.15*(i+1)+.3,run);
   for(const x of [l+.05,r-.05])box(steel,x,.15*(i+1)+.46,z,.038,.92,.038);
  }
  porch(1.46,3,2.9,1.75,1.5,false);
  const rail=(u,y,v)=>[u,y+2.42+.5*(start-v),v];
  for(const x of [l+.05,r-.05])box(steel,x,0,(start+end)/2,.065,.069,end-start,rail);
  for(const x of [.05,2.87]){
   for(let i=0;i<=10;i++)box(steel,x,1.96,3.1+.165*i,.035,.92,.035);
   box(steel,x,2.42,3.9,.069,.06,1.8);
   box(steel,x<1?.33:2.59,2.42,4.78,.6,.06,.05);
  }
  box('#8d8376',3.5,.57,-1,7,1.54,8);
 }else if(h.id===4){
  deck(0,6.8,2.55,1.6);porch(0,6,2.52,1.52,0);
  box(steel,-1.62,9.04,1,.78,.13,.78);
  box(steel,-1.62,7.83,1,.65,2.4,.65);
 }else if(h.id===5){
  deck(-3.4,5.72,2.4,1.44);porch(-3.4,5,2.48,1.48,0,false);
  deck(4.5,-6,4.7,2);
 }else{
  deck(2.84,-4.25,1.68,2.45);
  box(steel,2.81,2.81,-4.25,1.64,.15,2.46);
 }
 if(site){
  box('#afb89c',0,-.44,0,85,.48,85);
  // Small planting groups for scale. They are excluded from exported shells.
  function shrub(x,z,r,y=-.2,color='#76834e'){
   if(site==='clear')return;
   const geo=new T.DodecahedronGeometry(1,0),m=new T.Mesh(geo,new T.MeshStandardMaterial({color,flatShading:true}));
   m.scale.set(r,r*.85,r*.9);m.position.set(x,y+r*.54,z);m.rotation.y=x*3;
   m.castShadow=m.receiveShadow=true;group.add(m);
  }
  function tree(x,z,size){
   if(site==='clear')return;
   box('#71543c',x,size*.4-.2,z,.135,size*.8,.135);
   for(let j=0;j<7;j++){
    const a=2.4*j;
    shrub(x+Math.cos(a)*size*.16,z+Math.sin(a)*size*.16,size*(.21+.026*(j%3)),size*(.52+.046*j),['#859859','#788f54','#a3ac72'][j%3]);
   }
  }
  const plants=[[],[[-3.2,6.57,6],[1.87,4.57,6]], [[-5.62,5.63,7],[5.62,5.63,7]], [[-5.37,3.53,4]], [[-5.77,-.32,7],[5.06,-.32,6]], [[4.5,5.75,8],[-5.7,5.55,3]], [[0,8.64,6],[5.6,3,2]]];
  for(const [x,z,n] of plants[h.id])for(let i=0;i<n;i++)
   shrub(x+.54*(i-(n-1)/2),z+.11*Math.sin(i*9),.29+.078*(i%3),-.2,i%2?'#848e4f':'#687744');
  if(h.id===2)tree(-1.88,4.15,2.72);
  if(h.id===1)tree(-8.57,.35,4.3);
  if(h.id===4)tree(-5.84,2,3.6);
  if(h.id===6)tree(-6.3,1.25,4.3);
  if(h.id===5)tree(-8.7,-1,3.7);
  const path=(x,z,w,d,y=-.19)=>box('#d8cbb1',x,y-.035,z,w,.07,d);
  if(h.id===3){
   box('#a2ac93',6, .54,-1,12,1.46,11.6);
   box(concrete,1.46,-.1,8.7,1.8,.2,1.8);
   path(1.46,13.6,1.8,8);
   for(let j=0;j<6;j++)shrub(3.55+j*.62,3.69,.39,1.27);
   for(let j=0;j<6;j++)shrub(3.55+j*.76,5.54,.41);
  }else if(h.id===6){
   path(5,-4.75,6,1.87);path(7,3.2,2,16);
  }else{
   const [x,z]=[[],[5.95,4],[0,2.68],[],[0,7.6],[-3.4,6.44]][h.id];
   path(x,z+3.6,1.9,7.2);
   if(h.id===5)path(0,0,3.8,17,-.18);
  }
 }
 for(const [c,vertices] of batches){
  const material=new T.MeshStandardMaterial({color:white&&c!==glass&&c!==ink?'#efeee7':c,side:T.DoubleSide});
  const m=new T.Mesh(geometryFrom(vertices),material);m.castShadow=m.receiveShadow=true;group.add(m);
 }
 return group;
}

function geometryFrom(vertices){
 if(vertices.length%9)throw Error('Неполный треугольник');
 const attribute=new T.Float32BufferAttribute(vertices,3);
 const geo=new T.BufferGeometry().setAttribute('position',attribute);
 geo.computeVertexNormals();
 return geo;
}
export function sunlight(extent=16){
 const sun=new T.DirectionalLight('#fff0d6',2.24);
 sun.position.set(13,23,16);
 sun.castShadow=true;
 Object.assign(sun.shadow.camera,{left:-extent,right:extent,top:extent,bottom:-extent,near:1,far:65});
 sun.shadow.mapSize.set(2048,2048);
 sun.shadow.normalBias=.018;
 sun.shadow.bias=-.00015;
 return sun;
}
function bounds(h){
 const pts=h.parts.flatMap(p=>p.points.flatMap(([x,z])=>[p.y,p.Y].map(v=>new T.Vector3(x,v,z))));
 for(const p of h.parts){
  const [type,a,b]=p.roof;
  if(type==='ridge'||type==='shed')for(const z of [p.z,p.Z]){
   const x=type==='ridge'?p.x+(p.X-p.x)*a:a>0?p.X:p.x;
   pts.push(new T.Vector3(x,p.Y+(b||Math.abs(a)),z));
  }
  if(type==='pyramid')pts.push(new T.Vector3(0,p.Y+a,3));
 }
 return pts;
}
export function point(camera,h,[theta,phi,zoom=1],aspect,y=0){
 camera.position.set(42*Math.sin(theta)*Math.cos(phi),y+42*Math.sin(phi),42*Math.cos(theta)*Math.cos(phi));
 camera.lookAt(0,y,0);
 camera.updateMatrixWorld();
 const box=new T.Box3().setFromPoints(bounds(h).map(p=>p.applyMatrix4(camera.matrixWorldInverse)));
 const center=box.getCenter(new T.Vector3()),size=box.getSize(new T.Vector3());
 const extent=Math.max((size.x+3.3)/aspect,size.y+3.5)/zoom;
 camera.left=center.x-extent*aspect/2;
 camera.right=center.x+extent*aspect/2;
 camera.top=center.y+extent/2;
 camera.bottom=center.y-extent/2;
 camera.updateProjectionMatrix();
}
