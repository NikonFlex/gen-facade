async id=>{
 const {lib,generate,model,T,GLTFExporter,sheet,release,modes21}=window.check21;
 const {example21,reference21}=await import('gf-examples21'),{catalog21}=await import('gf-registry21');
 const input=example21(id);
 if([18,19,45,46,47,48].includes(id))input.decor.color='#345a62';
 if([109,110,113,115,121,127,129,130].includes(id))input.decor.color='#ac8356';
 const h=generate(lib,input),m=await model(T,h);
 const base=generate(lib,reference21(id)),plain=await model(T,base);
 const renderer=window.shotRenderer??=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});
 renderer.setSize(560,360);
 m.updateMatrixWorld(true);
 const focus=id===147||id===148?133:id;
 const part=h.decor.parts.find(p=>p.id===focus);
 const w=h.walls[part?.wall??(h.decor.rooftop?3:0)],dx=(w.end[0]-w.start[0])/w.length,dz=(w.end[1]-w.start[1])/w.length;
 const target=new T.Box3();
 for(const child of m.children){
  if(child.name.startsWith('gf-rooftop-'+id+'-')||child.name.startsWith('gf21-'+focus+'-'+w.index+'-')){
   const p=h.decor.parts.find(q=>q.key===child.name);
   if(p&&part.opening!=null&&p.opening!==part.opening)continue;
   target.expandByObject(child);
  }
 }
 if(target.isEmpty()){
  if([120,122,123].includes(id))target.setFromObject(m.children[0]);
  else target.setFromObject(m);
 }
 const center=target.getCenter(new T.Vector3());
 const pitch=[109,110,114,121,129,138,143].includes(id)?-.12:id>=109&&id<=132?.85:id>=149&&id<175?.65:.22;
 const dir=new T.Vector3(dz+.31*dx,pitch,dx-.31*dz).normalize();
 // A through veranda is visible from the open courtyard, along the gap between wings.
 if(part?.replacesRail!=null&&h.decks.some(d=>d.id===part.replacesRail&&d.across!==undefined))dir.set(.09,.18,-1).normalize();
 const camera=new T.OrthographicCamera(-1,1,1,-1,.1,250);
 camera.position.copy(center).addScaledVector(dir,70);camera.lookAt(center);camera.updateMatrixWorld();
 const span=target.clone().applyMatrix4(camera.matrixWorldInverse).getSize(new T.Vector3());
 const ratio=560/360,size=Math.max(focus===133&&id!==focus?1.6:.37,span.y*.64,span.x*.64/ratio);
 Object.assign(camera,{left:-size*ratio,right:size*ratio,top:size,bottom:-size});camera.updateProjectionMatrix();
 function draw(h,g){
  const scene=new T.Scene(),sky=modes21[h.decor?.effects.time??'day'];
  scene.background=new T.Color(sky.sky);
  const sun=new T.DirectionalLight(0xfff1d8,sky.sun);
  sun.position.set(dz-.55*dx,1.3,dx+.55*dz);
  scene.add(new T.HemisphereLight(0xfffcf7,0xd3dedc,sky.ambient),sun,g);
  renderer.render(scene,camera);
  return renderer.domElement.toDataURL('image/webp',.9).split(',')[1];
 }
 const before=draw(base,plain),after=draw(h,m);
 const data=await new GLTFExporter().parseAsync(m,{binary:true});
 const a=document.createElement('a');
 a.href=URL.createObjectURL(new Blob([data]));a.download='house.glb';a.click();
 setTimeout(()=>URL.revokeObjectURL(a.href),1000);
 release(m);release(plain);
 return [JSON.stringify(h),sheet(h),before,after,catalog21.find(r=>r[0]===id),input];
}
