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
 const cuts=(h.decor?.parts??[]).filter(p=>p.wall===w.index&&p.cut);
 const ring=points=>points.map(p=>new T.Vector2(...p));
 const indices=T.ShapeUtils.triangulateShape(ring(polygon),cuts.map(p=>ring(p.cut)));
 for(const p of cuts)polygon.push(...p.cut);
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
 mesh.userData.boundaries=h.metrics.boundaries.flatMap(rows=>rows.filter(r=>r.wall===w.index));
 const ped=h.metrics.pediments.find(g=>g.wall===w.index);
 if(ped)mesh.userData.pediment=ped;
 if(w.index===0)mesh.userData.recesses=h.metrics.recesses;
 if(w.index===0)mesh.userData.projection=h.metrics.projection;
 if(w.index===0&&h.metrics.wingLinks)mesh.userData.wingLinks=h.metrics.wingLinks;
 if(w.index===0&&h.metrics.daylight)mesh.userData.daylight=h.metrics.daylight;
 if(h.metrics.casingFit)mesh.userData.casingFit=h.metrics.casingFit.items.filter(i=>i.wall===w.index);
 if(h.metrics.spacing?.index===w.index)mesh.userData.spacing=h.metrics.spacing;
 if(h.metrics.views?.wall===w.index)mesh.userData.views=h.metrics.views;
 if(h.metrics.operable)mesh.userData.operable=h.metrics.operable.walls[w.index];
 return mesh;
}
function terrain(T,h){
 const {base:b,grade:g}=h.c,[left,front,right,rear]=groundBounds(h);
 const p=(x,z)=>[x,-b-Math.max(0,z)*g/100,-z],triangles=[];
 for(const [a,f] of [[front,0],[0,rear]]){
  const A=p(left,a),B=p(right,a),C=p(right,f),D=p(left,f);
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
  mesh.castShadow=mesh.receiveShadow=true;group.add(mesh);return mesh;
 };
}
function details(T,group,h,w){
 const replaced=new Set(h.decor?.parts.filter(p=>p.wall===w.index&&p.cut).map(p=>p.opening));
 const details=h.metrics.details;
 if(replaced.size){
  const copy=details.slice();
  copy[w.index]={...copy[w.index],items:copy[w.index].items.filter((_,i)=>!replaced.has(i))};
  h={...h,metrics:{...h.metrics,details:copy}};
 }
 for(const box of finishBoxes(h,w)){
  const eave=box.layer==='eave',color=eave?h.colors.roof:h.colors.trim;
  solid(T,group,color)(box.center,box.size,box.angle);
  const mesh=group.children.at(-1);
  if(eave)mesh.rotation.set(0,box.angle,box.tilt,'YXZ');
  else mesh.name='window-'+w.index+'-'+box.layer;
 }
}
async function model(T,h,{ground=true}={}){
 const group=new T.Group(),loader=new T.TextureLoader();
 const images=await Promise.all(h.walls.map(w=>loader.loadAsync('data:image/svg+xml;charset=utf-8,'+encodeURIComponent(wallImage(h,w)))));
 const roof=new T.Mesh(geometry(T,roofTriangles(h,T)),new T.MeshStandardMaterial({color:h.colors.roof,side:T.DoubleSide}));
 if(h.decor?.tile)await roofMap21(T,loader,roof,h.decor.tile);
 if(h.decor)group.userData.appearance=h.decor.effects;
 roof.castShadow=roof.receiveShadow=true;
 group.add(roof);
 if(ground){
  const land=new T.Mesh(terrain(T,h),new T.MeshStandardMaterial({color:h.r.ground,side:T.DoubleSide}));
  land.receiveShadow=true;
  group.add(land);
 }
 h.walls.forEach((w,i)=>{group.add(facade(T,h,w,images[i]));details(T,group,h,w)});
 for(const box of h.platforms){
  solid(T,group,h.colors[box.role])(box.center,box.size,box.angle,box.feet);
  if(box.part==='screen'){
   const i=h.screens.findIndex(s=>s.box===box),mesh=group.children.at(-1);
   mesh.name='deck-screen-'+i;mesh.userData.panel=h.metrics.screens[i];
  }
 }
 renderDecor21(T,group,h);
 const feature=h.decor?.rooftop;
 for(const [i,p] of (feature?.solids??[]).entries()){
  const mesh=new T.Mesh(geometry(T,p.triangles),new T.MeshStandardMaterial({color:p.color,side:T.DoubleSide}));
  mesh.name='gf-rooftop-'+feature.id+'-'+i;
  mesh.userData.rooftop={id:feature.id,role:p.role};
  mesh.castShadow=mesh.receiveShadow=true;
  group.add(mesh);
 }
 if(h.metrics.plot){
  for(const [key,line] of Object.entries(plotEdges(h.c.plot))){
   const pts=line.map(([x,z])=>new T.Vector3(x,-h.c.base-Math.max(z,0)*h.c.grade/100+.025,-z));
   const stroke=new T.LineBasicMaterial({color:h.c.plot.streets[key]?'#a34629':'#446555'});
   const edge=new T.Line(new T.BufferGeometry().setFromPoints(pts),stroke);
   edge.name='plot-'+key;group.add(edge);
  }
 }
 if(h.metrics.sightlines){
  const triangles=[];
  for(const {a:[x,y],b:[u,v],low,high} of partitionFaces(h)){
   const a=[x,low,-y],b=[u,low,-v],c=[u,high,-v],d=[x,high,-y];
   triangles.push([a,b,c],[a,c,d]);
  }
  if(triangles.length){
   const walls=new T.Mesh(geometry(T,triangles),new T.MeshStandardMaterial({color:h.colors.main,side:T.DoubleSide}));
   walls.name='sightline-partitions';group.add(walls);
  }
 }
 for(const {box,id} of h.metrics.neighbours?.volumes??[]){
  const mesh=solid(T,group,'#9baabb')(box.center,box.size);
  mesh.name='neighbour';mesh.userData.neighbour=id;
 }
 if(h.metrics.approach)addApproach(T,h,group);
 group.position.set(-(h.extent.left+h.extent.right)/2,0,(h.extent.depth-(h.c.site?.depth??0))/2);
 return group;
}
function release(group){
 group.traverse(o=>{
  if(!o.isMesh)return;
  o.geometry.dispose();
  for(const material of [o.material].flat()){
   material.map?.dispose();
   material.dispose();
  }
 });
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
