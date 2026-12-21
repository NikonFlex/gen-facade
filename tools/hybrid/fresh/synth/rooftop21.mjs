// gf#833. Local coordinates [u,x,y]: along wall 3, uphill, above eaves.
// The cyclic permutation to Three [x,y,z] preserves orientation.
export const ids=[124,125,126,131,132];
export const materials={metal:'#646e79',wood:'#936647',zinc:'#939ca2',copper:'#ab603e'};
const sub=(a,b)=>a.map((v,i)=>v-b[i]);
const cross=([x,y,z],[a,b,c])=>[y*c-z*b,z*a-x*c,x*b-y*a];
const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0);
const mean=(points,i)=>points.reduce((s,p)=>s+p[i],0)/points.length;
const fan=face=>face.slice(2).map((p,i)=>[face[0],face[i+1],p]);

// Join corresponding vertices of two convex sections with planar faces.
function builder(world,viewSlope,flat){
 const solids=[],views=[];
 function loft(role,color,a,b){
  const points=[...a,...b].map(world),center=[0,1,2].map(i=>mean(points,i));
  const n=a.length,front=points.slice(0,n),back=points.slice(n);
  const faces=[front,back,...front.map((p,i)=>{
   const j=(i+1)%n;
   return [p,front[j],back[j],back[i]];
  })];
  const triangles=[];
  for(const face of faces){
   const [p,q,r]=face,normal=cross(sub(q,p),sub(r,p));
   if(dot(normal,sub(p,center))<0)face.reverse();
   triangles.push(...fan(face));
   const [a,b,c]=face,[nx,,nz]=cross(sub(b,a),sub(c,a));
   if(nz< -1e-10)views.push({solid:solids.length,wall:2,depth:-mean(face,2),face,color});
   // On a gable the opposite slope hides every solid below the ridge.
   if(flat&&nx>1e-10)views.push({solid:solids.length,wall:1,depth:mean(face,0),face,color});
   if(nz>1e-10)views.push({solid:solids.length,wall:0,depth:mean(face,2),face,color});
   // At fixed Y, larger Y - slope*X is closer to wall 3. Sort inclined
   // faces by this offset so the backing never paints over the upper cells.
   const depth=viewSlope?mean(face,1)-viewSlope*mean(face,0):-mean(face,0);
   if(nx< -1e-10)views.push({solid:solids.length,wall:3,depth,face,color});
  }
  solids.push({role,color,triangles});
 }
 function box(role,color,map,l,r,f,b,lo,hi){
  const ring=y=>[map(l,f,y),map(r,f,y),map(r,b,y),map(l,b,y)];
  loft(role,color,ring(lo),ring(hi));
 }
 function rim(role,color,map,w,f,b,t,lo,hi){
  for(const l of [-w,w-t])box(role,color,map,l,l+t,f,b,lo,hi);
  for(const x of [f,b-t])box(role,color,map,t-w,w-t,x,x+t,lo,hi);
 }
 function projection(depth,width){
  return views.sort((a,b)=>a.depth-b.depth).map(({wall,face,color,solid})=>({
   wall,color,solid,points:face.map(([x,y,z])=>[[x,-z,width-x,depth+z][wall],y])
  }));
 }
 return {solids,loft,box,rim,projection};
}

// Partition in strips parallel to the ridge. Split the opposite slope at
// the same stations so every interior edge has exactly one reverse edge.
function cutRoof(h,{w,f,b,peak},scale,world){
 const {width,depth,roof,ridgeAt}=h.c,flat=roof==='flat';
 const end=width/scale,ridge=flat?end:end*ridgeAt,half=depth/(2*scale);
 const y=x=>flat?0:Math.min(h.planes[0][0]*x,-h.planes[1][0]*(end-x));
 const p=(u,x)=>world([u,x,y(x)]);
 const triangles=[];
 function strip(l,r,low,high,last=low){
  triangles.push(...fan([p(l,low),p(r,last),p(r,high),p(l,high)]));
 }
 for(const [l,r] of [[-half,-w],[w,half]]){
  strip(l,r,0,f);
  strip(l,r,f,b);
  strip(l,r,b,ridge);
 }
 strip(-w,w,0,f);
 const stations=[-half,-w,w,half];
 if(peak){
  strip(-w,0,b,ridge,peak);
  strip(0,w,peak,ridge,b);
  stations.splice(2,0,0);
 }else strip(-w,w,b,ridge);
 if(!flat)stations.slice(1).forEach((r,i)=>strip(stations[i],r,ridge,end));
 return triangles;
}

function roofWindow(g,m,trim,glass){
 const w=.39,length=1.18,k=Math.hypot(1,m),f=.8/m;
 // Vertical reveals keep their footprint. The upper frame and pane follow
 // the slope, with heights measured vertically from the roof surface.
 const map=(u,v,t)=>[u,f+v/k,.8+m*v/k+t];
 g.rim('reveal',trim,map,w,0,length,.055,0,.045);
 g.rim('frame',trim,map,w,0,length,.075,.045,.11);
 g.box('glass',glass,map,.075-w,w-.075,.075,length-.075,.06,.085);
 return {w,f,b:f+length/k};
}

function panel(g,m,center,trim){
 const k=Math.hypot(1,m),map=(u,v,t)=>[u,center+v/k,m*(center+v/k)+t];
 for(const v of [-.6,.6])g.box('rail',trim,map,-.49,.49,v-.035,v+.035,0,.11);
 g.rim('frame',trim,map,.56,-.88,.88,.04,.11,.17);
 g.box('backing','#344257',map,-.52,.52,-.84,.84,.11,.145);
 for(let i=0;i<4;i++)for(let j=0;j<6;j++){
  const u=-.52+i*.26,v=-.84+j*.28;
  g.box('cell','#172f54',map,u+.006,u+.254,v+.006,v+.274,.145,.16);
 }
}

const xyz=(u,x,y)=>[u,x,y];
function lantern(g,center,trim,glass){
 const w=.8,f=center-.6,b=center+.6;
 g.rim('reveal',trim,xyz,w,f,b,.09,0,.32);
 g.rim('frame',trim,xyz,w,f,b,.07,.32,.39);
 // Glass end gables and two inclined panes between edge rafters.
 const end=x=>[[-w,x,.39],[w,x,.39],[0,x,.79]];
 for(const x of [f,b-.04])g.loft('glass',glass,end(x),end(x+.04));
 for(const l of [-w,0]){
  const map=(u,x,t)=>[u,x,.79-.5*Math.abs(u)+t];
  g.box('glass',glass,map,l,l+w,f+.05,b-.05,0,.035);
  for(const x of [f,b-.05])g.box('frame',trim,map,l,l+w,x,x+.05,0,.07);
  const start=l===0?0:-.035;
  g.box('frame',trim,map,start,start+.035,f+.05,b-.05,.035,.07);
 }
 return {w,f,b};
}

function dormer(g,m,gabled,trim,glass,cladding){
 const w=.8,f=.3,back=.39,top=1.2,t=.07,slope=gabled?0:1/3;
 const height=u=>top+(gabled?w-Math.abs(u):0);
 const meet=(u,lift)=>(height(u)+lift-slope*f)/(m-slope);
 const roof=(u,x)=>height(u)+slope*(x-f);
 const sill=m*back+.09,head=top-.09;
 const face=(u,y,x)=>[u,x,y];
 // The sill follows the main roof on its underside. The lintel follows
 // the dormer roof on top. Jambs and pane occupy the actual opening.
 g.box('reveal',cladding,(u,x,t)=>[u,x,t?sill:m*x],-w,w,f,back,0,1);
 for(const l of [-w,.59])g.box('reveal',cladding,xyz,l,l+.21,f,back,sill,head);
 g.rim('frame',trim,face,.59,sill,head,.055,f,back);
 g.box('glass',glass,face,-.535,.535,sill+.055,head-.055,f+.035,f+.06);
 for(const [l,r] of gabled?[[-w,0],[0,w]]:[[-w,w]]){
  g.box('lintel',cladding,(u,x,t)=>[u,x,t?roof(u,x):head],l,r,f,back,0,1);
  // Both skin surfaces terminate exactly on y=m*x, at different x.
  const tile=u=>[0,t].flatMap((lift,i)=>{
   const x=meet(u,lift),row=[[u,f,height(u)+lift],[u,x,m*x]];
   return i?row.reverse():row;
  });
  g.loft('roof',trim,tile(l),tile(r));
 }
 const cheek=u=>[[u,back,m*back],[u,meet(u,0),m*meet(u,0)],[u,back,roof(u,back)]];
 for(const l of [-w,w-.08])g.loft('cheek',cladding,cheek(l),cheek(l+.08));
 return {w,f,b:meet(w,t),peak:gabled?meet(0,t):null};
}

function applicable(h,id){
 const {c,pts,planes}=h,{width:w,depth:d,ridgeAt,roof}=c;
 if(!planes.every(p=>p.length===3&&p.every(Number.isFinite)))return false;
 if(h.blocks?.length||c.wings?.length||c.fold||h.walls.some(w=>w.join))return false;
 if(pts.length!==4||![[0,0],[w,0],[w,d],[0,d]].every(([x,z],i)=>pts[i][0]===x&&pts[i][1]===z))return false;
 if(roof==='flat')return (id===131||id===132)&&planes.length===1&&planes[0][0]===0&&planes[0][1]===0&&planes[0][2]===h.eaves;
 if(roof!=='gable'||id===132||planes.length!==2)return false;
 const [[m,a,e],[n,b,k]]=planes;
 if(a!==0||b!==0||m<=0||n>=0||e!==h.eaves||Math.abs(k+n*w-e)>1e-8||
    Math.abs((m-n)*w*ridgeAt+e-k)>1e-8)return false;
 return id===131||m>=Math.tan((id===124?15:25)*Math.PI/180);
}

export function roofFeature(h,id,opts={}){
 const {scale=1,color=null,material=null}=opts;
 if(!ids.includes(id)||!Number.isFinite(scale)||scale<.5||scale>2||!applicable(h,id))return null;
 if(color!==null&&(typeof color!=='string'||!/^#[a-f0-9]{6}$/i.test(color)))return null;
 if(material!==null&&(typeof material!=='string'||!Object.hasOwn(materials,material)))return null;
 const {width,depth,roof,ridgeAt}=h.c,flat=roof==='flat',m=h.planes[0][0];
 const end=flat?width:width*ridgeAt,center=end/(2*scale);
 const world=([u,x,y])=>[x*scale,h.eaves+y*scale,u*scale-depth/2];
 const viewSlope=id===126?1/3:id===125?0:m;
 const g=builder(world,viewSlope,flat),palette=h.colors??h.c.colors;
 const trim=color??materials[material]??palette.roof??materials.metal;
 const glass=palette.glass??h.r.glass;
 let hole=null;
 if(id===124)hole=roofWindow(g,m,trim,glass);
 if(id===125||id===126){
  if(1.2-.09-(m*.39+.09)<.4)return null;
  hole=dormer(g,m,id===125,trim,glass,palette.main??'#decfb8');
 }
 if(id===131)panel(g,m,center,trim);
 if(id===132)hole=lantern(g,center,trim,glass);
 for(const {triangles} of g.solids)for(const tri of triangles)for(const [x,y,z] of tri){
  if(x<.2||x>end-.2||z>-.5||z<.5-depth||(!flat&&y>h.eaves+m*end-.1))return null;
 }
 return {triangles:hole?cutRoof(h,hole,scale,world):null,solids:g.solids,projection:g.projection(depth,width)};
}
