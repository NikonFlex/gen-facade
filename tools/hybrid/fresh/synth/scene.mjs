function geometry(T,triangles,uv){
 const g=new T.BufferGeometry();
 g.setAttribute('position',new T.Float32BufferAttribute(triangles.flat(2),3));
 if(uv)g.setAttribute('uv',new T.Float32BufferAttribute(uv,2));
 g.computeVertexNormals();
 return g;
}
function facade(T,h,w,texture){
 const {length:L,top,start:[x,z],ground:g}=w,[dx,dz]=delta(w.end,w.start);
 const polygon=[...wallBase(w,true),...top.slice().reverse()];
 const indices=T.ShapeUtils.triangulateShape(polygon.map(p=>new T.Vector2(...p)),[]);
 const {height,min}=bounds(w),uv=[];
 const verts=indices.map(tri=>tri.map(i=>{
  const [u,y]=polygon[i];
  uv.push(u/L,(y-min)/height);
  return [x+dx*u/L,y,-z-dz*u/L];
 }));
 texture.colorSpace=T.SRGBColorSpace;
 texture.anisotropy=4;
 const mesh=new T.Mesh(geometry(T,verts,uv),new T.MeshStandardMaterial({map:texture,side:T.DoubleSide}));
 mesh.castShadow=mesh.receiveShadow=true;
 return mesh;
}
function terrain(T,h){
 const {base:b,grade:g}=h.c,{left,right:w,depth:d}=h.extent;
 const p=(x,z)=>[x,-b-Math.max(0,z)*g/100,-z],triangles=[];
 for(const [a,f] of [[-Math.max(8,(h.c.site?.depth??0)+1),0],[0,d+5]]){
  const A=p(left-6,a),B=p(w+6,a),C=p(w+6,f),D=p(left-6,f);
  triangles.push([A,B,C],[A,C,D]);
 }
 return geometry(T,triangles);
}
function solid(T,group,color){
 return function addBox(center,size,angle=0,feet=null){
  const shape=new T.BoxGeometry(...size),mesh=new T.Mesh(shape,new T.MeshStandardMaterial({color}));
  if(feet){
   const p=shape.getAttribute('position');
   for(let i=0;i<p.count;i++)if(p.getY(i)<0){
    const j=(p.getX(i)>0?2:0)+(p.getZ(i)>0?1:0);
    p.setY(i,feet[j][1]-center[1]);
   }
   shape.computeVertexNormals();
  }
  mesh.position.set(...center);mesh.rotation.y=angle;
  mesh.castShadow=mesh.receiveShadow=true;group.add(mesh);
 };
}
function details(T,group,h,w){
 const [dx,dz]=delta(w.end,w.start),a=Math.atan2(dz,dx),cs=Math.cos(a),sn=Math.sin(a);
 const project=(u,y,v)=>[w.start[0]+cs*u+sn*v,y,-w.start[1]-sn*u+cs*v];
 const trim=solid(T,group,h.colors.trim);
 for(const item of h.metrics.details[w.index].items)for(const p of item.parts){
  const pos=project(p.x+p.width/2,p.y+p.height/2,p.depth/2);
  trim(pos,[p.width,p.height,p.depth],a);
  group.children.at(-1).name='window-'+w.index+'-'+p.layer;
 }
 for(let i=1;i<w.top.length;i++){
  const [u,y]=w.top[i-1],[v,t]=w.top[i];
  if(v-u<eps)continue;
  const strip=new T.Group();
  solid(T,strip,h.colors.roof)([0,0,0],[Math.hypot(v-u,t-y),.14,.20]);
  strip.rotation.order='YXZ';strip.rotation.y=a;strip.rotation.z=Math.atan2(t-y,v-u);
  strip.position.set(...project((u+v)/2,(y+t)/2,0));group.add(strip);
 }
}
async function model(T,h){
 const group=new T.Group(),loader=new T.TextureLoader();
 const images=await Promise.all(h.walls.map(w=>loader.loadAsync('data:image/svg+xml;charset=utf-8,'+encodeURIComponent(wallImage(h,w)))));
 const roof=new T.Mesh(geometry(T,roofTriangles(h,T)),new T.MeshStandardMaterial({color:h.colors.roof,side:T.DoubleSide}));
 roof.castShadow=roof.receiveShadow=true;
 const land=new T.Mesh(terrain(T,h),new T.MeshStandardMaterial({color:h.r.ground,side:T.DoubleSide}));
 land.receiveShadow=true;
 group.add(roof,land);
 h.walls.forEach((w,i)=>{group.add(facade(T,h,w,images[i]));details(T,group,h,w)});
 for(const box of h.platforms)solid(T,group,h.colors[box.role])(box.center,box.size,box.angle,box.feet);
 if(h.metrics.approach)addApproach(T,h,group);
 group.position.set(-(h.extent.left+h.extent.right)/2,0,(h.extent.depth-(h.c.site?.depth??0))/2);
 return group;
}
function release(group){
 group.traverse(o=>{if(o.isMesh){o.geometry.dispose();o.material.map?.dispose();o.material.dispose()}});
}
function addApproach(T,h,group){
 const {site,paving}=h.metrics.approach,{gate,gateWidth,depth,obstacles}=site,ground=-h.c.base;
 const triangles=[];
 for(const points of paving){
  const vertices=points.map(([x,v])=>[x,ground+.007,v]);
  for(let i=2;i<vertices.length;i++)triangles.push([vertices[0],vertices[i],vertices[i-1]]);
 }
 const path=new T.Mesh(geometry(T,triangles),new T.MeshStandardMaterial({color:'#ded5c0',side:T.DoubleSide}));
 path.name='site-path';path.receiveShadow=true;group.add(path);
 const post=solid(T,group,'#514b43'),screen=solid(T,group,'#426655');
 for(const sign of [-1,1]){
  post([gate+sign*(gateWidth/2+.05),ground+.65,depth+.05],[.1,1.3,.1]);
  group.children.at(-1).name='gate-post';
 }
 for(const [x,z,u,v,height] of obstacles){
  screen([(x+u)/2,ground+height/2,(z+v)/2],[u-x,height,v-z]);
  group.children.at(-1).name='site-obstacle';
 }
}
