"""Автономный клиент WebGL 2. Геометрия GLB уже в метрах, вертикаль Y."""

import json

from lume.contracts import detailing
from lume.contracts.enums import RefusalCode
from lume.contracts.yard import YardZoneKind

# Роли деталей CAD дополняют публичные типы отделки и зон участка.
_CATEGORY_TYPES = (
    detailing.WallZoneRole,
    detailing.DoorKind,
    detailing.TrimKind,
    detailing.ShutterKind,
    detailing.PedimentKind,
    detailing.DecorElementKind,
    detailing.AttachedKind,
    detailing.RailingKind,
    detailing.ColumnKind,
    YardZoneKind,
)
_CATEGORIES = {item.value for enum in _CATEGORY_TYPES for item in enum if item.value != "none"}
_CATEGORIES.update(
    """
    wall roof stack window door detail light glass sidelight transom shine
    frame handle sill threshold panel muntin molding crest keystone
    gable cheek mullion cap flashing fascia gutter snow_guard drain clamp funnel
    brace glint order rafter relief rust step support terrain tread shrub stone paving
    """.split()
)
_GEOMETRY = (
    f"const categories=new Set({json.dumps(sorted(_CATEGORIES))})\n"
    f"const invalidSpec={json.dumps(RefusalCode.INVALID_SPEC)}\n"
    + r"""
const phase=['day','evening','night'].indexOf(mode)
const up=[0,1,0], dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2]
const add=(a,b,k=1)=>a.map((x,i)=>x+k*b[i])
const unit=a=>{const length=Math.hypot(...a)||1;return a.map(x=>x/length)}
const cross=([x,y,z],[u,v,w])=>[y*w-z*v,z*u-x*w,x*v-y*u]
const clamp=(v,lo,hi)=>Math.max(lo,Math.min(v,hi))
const materials={
 plaster:0,stucco:0,lime_wash:0,concrete:12,fiber_cement:13,composite_panel:13,brick:1,clinker_tile:1,timber_cladding:2,wood:2,
 log:3,standing_seam:4,metal_panel:4,ceramic_tile:5,slate:5,bitumen_shingle:5,
 natural_stone:6,artificial_stone:6,glass:7,light:8,terrain:9,lawn:9,paving:10,foliage:11
}
const layerIndex={wall:0,roof:1,opening:2,decor:3,yard:4}
const glazing=new Set(['glass','window','sidelight','transom'])
const paving=new Set(['walkway','apron','parking_pad','patio','driveway','paving','garden_steps'])
function invalidMetadata(field){
 const error=new Error('GLB: неизвестное или отсутствующее поле extras.'+field)
 error.code=invalidSpec
 error.field=field
 throw error
}
function appearance({extras}){
 const {layer,category,material}=extras??{}
 if(typeof layer!=='string'||!Object.hasOwn(layerIndex,layer))invalidMetadata('layer')
 if(!categories.has(category))invalidMetadata('category')
 if(typeof material!=='string'||!Object.hasOwn(materials,material))invalidMetadata('material')
 let matId=materials[material]
 if(category==='light')matId=8
 else if(category==='shine'||glazing.has(category))matId=7
 else if(category==='roof'&&material==='concrete')matId=14
 else if(category==='lawn'||category==='terrain')matId=9
 else if(paving.has(category))matId=10
 const emits=matId===8||(matId===7&&glazing.has(category))
 return {layer:layerIndex[layer],matId,emits}
}
function bounds(){
 const lo=[Infinity,Infinity,Infinity],hi=lo.map(x=>-x)
 return {
  lo,hi,
  extend(a,b){
   for(let i=0;i<3;i++){lo[i]=Math.min(lo[i],a[i]);hi[i]=Math.max(hi[i],b[i])}
  },
  center:()=>lo.map((x,i)=>(x+hi[i])/2),
  size:()=>add(hi,lo,-1)
 }
}
function parse(buffer){
 const header=new DataView(buffer),n=header.getUint32(12,true)
 if(header.getUint32(0,true)!==0x46546c67||header.getUint32(4,true)!==2)throw Error('glTF')
 const doc=JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,20,n)))
 function read(a,Type,width){
  const v=doc.bufferViews[a.bufferView]
  return new Type(buffer,28+n+v.byteOffset+(a.byteOffset||0),a.count*width)
 }
 const scene={house:bounds(),all:bounds(),parts:[],lights:[],paths:[]}
 for(const node of doc.nodes){
  const a=doc.meshes[node.mesh].primitives[0].attributes
  const p=doc.accessors[a.POSITION],{layer,matId,emits}=appearance(node)
  const box=bounds()
  box.extend(p.min,p.max)
  scene.all.extend(p.min,p.max)
  if(layer!==4)scene.house.extend(p.min,p.max)
  if(emits)scene.lights.push({box,layer,matId})
  if(matId===10)scene.paths.push(box)
  scene.parts.push({layer,matId,id:names.push(node.name)-1,p:read(p,Float32Array,3),
                    color:read(doc.accessors[a.COLOR_0],Uint8Array,4)})
 }
 return scene
}
// Shared coplanar edges are triangulation, not an architectural crease.
function triangles(p){
 const edges=Object.create(null),faces=[]
 for(let i=0;i<p.length;i+=9){
  const points=[0,3,6].map(k=>p.subarray(i+k,i+k+3))
  const [a,b,c]=points
  const normal=unit(cross(add(b,a,-1),add(c,a,-1)))
  const mask=[0,0,0]
  const labels=points.map(String)
  for(let j=0;j<3;j++){
   const key=[labels[(j+1)%3],labels[(j+2)%3]].sort().join('|')
   const other=edges[key]
   if(other&&Math.abs(dot(normal,other.normal))>.9999)mask[j]=other.mask[other.j]=1
   edges[key]={normal,mask,j}
  }
  faces.push({points,normal,mask})
 }
 return faces
}
function batches(parts){
 const buffers=layers.map(()=>[])
 for(const {layer,matId,id,p,color} of parts){
  let offset=0
  for(const {points,normal,mask} of triangles(p)){
   points.forEach((v,i)=>{
    const rgb=[0,1,2].map(j=>color[offset+j]/255)
    buffers[layer].push(...v,...normal,...rgb,matId,id,...mask.map((m,j)=>i===j?1:m))
    offset+=4
   })
  }
 }
 return buffers
}
"""
)

_PROJECTION = """
const tanFov=Math.tan(19*Math.PI/180)
function basis(az,el){
 const right=[Math.cos(az),0,-Math.sin(az)]
 const back=[Math.sin(az)*Math.cos(el),Math.sin(el),Math.cos(az)*Math.cos(el)]
 return {right,back,vertical:cross(back,right)}
}
// Rows of projection * view, uploaded in column-major order.
function matrix(axes,eye,half,aspect){
 const {right,back,vertical}=axes
 const near=.055,far=600
 const row=(v,k,t=0)=>[...v.map(x=>x*k),t-dot(eye,v)*k]
 const z=half?row(back,-2/(far-near),-(far+near)/(far-near)):
              row(back,-(far+near)/(far-near),-2*near*far/(far-near))
 const w=half?[0,0,0,1]:row(back,-1)
 const scale=1/(half||tanFov)
 const rows=[row(right,scale/aspect),row(vertical,scale),z,w]
 return new Float32Array([0,1,2,3].flatMap(i=>rows.map(r=>r[i])))
}
// Project only architecture. A distant tree should never make the building smaller.
function housePoints(parts,visit){
 for(const {layer,p} of parts){
  if(layer===layerIndex.yard)continue
  for(let i=0;i<p.length;i+=3)visit([p[i],p[i+1],p[i+2]])
 }
}
function frameHouse(parts,{right,vertical,back}){
 const frame=bounds()
 housePoints(parts,point=>{
  const local=[dot(point,right),dot(point,vertical),dot(point,back)]
  frame.extend(local,local)
 })
 const [x,y,z]=frame.center(),[w,h]=frame.size()
 const center=add(add(add([0,0,0],right,x),vertical,y),back,z)
 const half=Math.max(w*canvas.height/canvas.width/.81,h/.73)*.5
 return {center,half}
}
// Fit the actual projected house, including the porch nearest to the eye.
function fit(parts,home,{right,vertical,back}){
 const aspect=canvas.width/canvas.height
 let distance=0
 housePoints(parts,point=>{
  const v=add(point,home,-1)
  const half=Math.max(Math.abs(dot(v,right))/aspect,Math.abs(dot(v,vertical)))
  distance=Math.max(distance,dot(v,back)+half/(tanFov*.87))
 })
 return distance
}
"""

_POINTERS = """
function pointers(canvas,cam,pickAt,wheel=()=>true){
 let start,last,pan,moved
 canvas.oncontextmenu=e=>e.preventDefault()
 canvas.onpointerdown=e=>{
  if(!e.isPrimary)return
  canvas.setPointerCapture(e.pointerId)
  canvas.focus({preventScroll:true})
  start=last=e
  pan=e.button!==0||e.shiftKey
  moved=false
 }
 canvas.onpointermove=e=>{
  if(!start||e.pointerId!==start.pointerId)return
  if(!moved&&Math.hypot(e.clientX-start.clientX,e.clientY-start.clientY)<5)return
  moved=true
  cam.drag(e.clientX-last.clientX,e.clientY-last.clientY,pan||e.shiftKey)
  last=e
 }
 canvas.onpointerup=e=>{
  if(!start||e.pointerId!==start.pointerId)return
  const click=!pan&&!moved&&Math.hypot(e.clientX-start.clientX,e.clientY-start.clientY)<5
  start=null
  if(click)pickAt(e.offsetX,e.offsetY)
 }
 canvas.onlostpointercapture=canvas.onpointercancel=()=>{start=null}
 canvas.onwheel=e=>{
  if(!wheel(e))return
  e.preventDefault()
  cam.zoom(e.deltaY*(e.deltaMode?16:1))
 }
}
"""

_CAMERA = """
function camera(scene,render){
 const home=scene.house.center(),[w,h,d]=scene.house.size()
 const radius=Math.max(w,d,h)
 const views={iso:[Math.PI/4,Math.asin(1/Math.sqrt(3))],front:[0,0],right:[Math.PI/2,0],
              back:[Math.PI,0],left:[-Math.PI/2,0],top:[0,Math.PI/2],reset:[.57,.35]}
 const toggle=document.querySelector('#proj-toggle')
 const buttons=[...document.querySelectorAll('#layers [data-preset]')]
 let az,el,target,distance,projection,preset
 function setPreset(name){
  if(!Object.hasOwn(views,name))return
  preset=name
  ;[az,el]=views[name]
  target=home.slice()
  distance=Math.max(radius*1.55,fit(scene.parts,home,basis(az,el)))
  if(name==='top'){
   const [x,y,z]=scene.all.size()
   target=scene.all.center()
   distance=Math.max(x*canvas.height/canvas.width,z)*.54/tanFov+y*.5
  }
  if(name==='reset')setProjection('perspective')
  else render()
 }
 function setProjection(value){
  projection=value==='ortho'||value==='orthographic'?'ortho':'perspective'
  toggle.textContent=projection==='ortho'?'Орто':'Перспектива'
  render()
 }
 function state(){
  const axes=basis(az,el),eye=add(target,axes.back,distance)
  const half=projection==='ortho'?distance*tanFov:0
  const vp=matrix(axes,eye,half,canvas.width/canvas.height)
  return {projection,preset,azimuth:az,elevation:el,target:[...target],distance,eye,axes,vp}
 }
 function move(x,y,z,lift){
  const {right,vertical,back}=basis(az,el)
  target=add(add(add(add(target,right,x),vertical,y),back,z),up,lift)
 }
 function drag(x,y,pan){
  preset=null
  const k=2*distance*tanFov/canvas.clientHeight
  if(pan)move(-x*k,y*k,0,0)
  else {az-=x*.008;el=clamp(el+y*.007,-Math.PI/2,Math.PI/2)}
  render(true)
 }
 function zoom(delta){
  distance=clamp(distance*Math.exp(delta*.001),.35,radius*6)
  render(true)
 }
 buttons.forEach(b=>b.onclick=()=>setPreset(b.dataset.preset))
 document.querySelector('#reset').onclick=()=>setPreset('reset')
 toggle.onclick=()=>setProjection(projection==='ortho'?'perspective':'ortho')
 function mark(){
  buttons.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.preset===preset)))
 }
 return {state,move,drag,zoom,setPreset,setProjection,mark}
}
function flight(render){
 const held=new Set()
 const keys={KeyW:0,ArrowUp:0,KeyS:1,ArrowDown:1,KeyA:2,ArrowLeft:2,
             KeyD:3,ArrowRight:3,KeyQ:4,KeyE:5}
 const typing=()=>document.activeElement?.matches('input,textarea,select,[contenteditable]')
 window.addEventListener('keydown',e=>{
  if(typing()||e.altKey||e.ctrlKey||e.metaKey||!Object.hasOwn(keys,e.code))return
  e.preventDefault()
  held.add(e.code)
  render(true)
 })
 window.addEventListener('keyup',e=>held.delete(e.code))
 window.addEventListener('blur',()=>held.clear())
 return (cam,dt)=>{
  if(typing())held.clear()
  if(!held.size)return
  const active=[0,0,0,0,0,0]
  held.forEach(code=>active[keys[code]]=dt*6)
  const [w,s,a,d,q,e]=active
  cam.move(d-a,0,s-w,e-q)
  render(true)
 }
}
function navigate(scene,engine){
 let pending=false,last=0,interactive=false,slow=false,settle
 function render(moving=false){
  if(moving===true){
   interactive=true
   clearTimeout(settle)
   settle=setTimeout(()=>{interactive=false;render()},140)
  }
  if(!pending)requestAnimationFrame(frame)
  pending=true
 }
 const cam=camera(scene,render),fly=flight(render)
 function frame(time){
  pending=false
  fly(cam,last?Math.min(.08,(time-last)/1000):1/60)
  last=pending?time:0
  const preview=interactive&&slow
  resizeBuffer(preview)
  cam.mark()
  engine.draw(cam.state(),preview)
  // Probe completion once per full frame. No recurring timer while idle.
  if(!preview)requestAnimationFrame(next=>{slow=next-time>34})
 }
 function pickAt(x,y){
  const rect=canvas.getBoundingClientRect()
  if(x<0||y<0||x>=rect.width||y>=rect.height)return null
  const id=engine.pick(cam.state(),Math.floor(x*canvas.width/rect.width),
                       Math.floor(y*canvas.height/rect.height))
  if(id)inspect(names[id])
  return names[id]||null
 }
 function resizeBuffer(preview){
  const rect=canvas.getBoundingClientRect()
  const ratio=preview?Math.min(1,420/rect.width):Math.min(devicePixelRatio,2)
  const width=Math.max(1,Math.round(rect.width*ratio))
  const height=Math.max(1,Math.round(rect.height*ratio))
  if(canvas.width===width&&canvas.height===height)return
  canvas.width=width
  canvas.height=height
 }
 pointers(canvas,cam,pickAt)
 layers.forEach(input=>input.onchange=render)
 new ResizeObserver(()=>render()).observe(canvas)
 window.addEventListener('resize',()=>render())
 resizeBuffer(false)
 cam.setPreset('reset')
 window.__lumeViewer={pickAt,setPreset:cam.setPreset,setProjection:cam.setProjection,
                      getState:cam.state}
}
"""

_SHADERS = """
const depthVS=`#version 300 es
layout(location=0) in vec3 position;
uniform mat4 vp;
void main(){gl_Position=vp*vec4(position,1.);}
`
const depthFS=`#version 300 es
precision highp float;
void main(){return;}
`
const idVS=`#version 300 es
layout(location=0) in vec3 position;
layout(location=4) in float nodeId;
uniform mat4 vp;
flat out highp uint id;
void main(){
 id=uint(nodeId);
 gl_Position=vp*vec4(position,1.);
}
`
const idFS=`#version 300 es
precision highp float;
flat in highp uint id;
out vec4 pixel;
void main(){
 pixel=vec4(uvec4(id&255u,(id>>8u)&255u,(id>>16u)&255u,255u))/255.;
}
`
const skyVS=`#version 300 es
out vec2 uv;
void main(){
 uv=vec2(gl_VertexID==1?2.:0.,gl_VertexID==2?2.:0.);
 gl_Position=vec4(uv*2.-1.,1.,1.);
}
`
const skyFS=`#version 300 es
precision highp float;
in vec2 uv;
uniform int phase;
out vec4 pixel;
void main(){
 float h=smoothstep(.15,1.1,uv.y);
 vec3 c=mix(vec3(.91,.934,.92),vec3(.835,.887,.905),h);
 if(phase==1)c=mix(vec3(1.,.72,.44),vec3(.25,.26,.51),h);
 if(phase==2){
  c=mix(vec3(.19,.28,.45),vec3(.025,.046,.13),h);
  vec2 p=gl_FragCoord.xy/9.;
  float star=fract(sin(dot(floor(p),vec2(12.1,77.3)))*4167.);
  c+=h*step(.971,star)*.7*(1.-smoothstep(.02,.13,length(fract(p)-.5)));
 }
 pixel=vec4(c,1.);
}
`
const mainVS=`#version 300 es
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec3 color;
layout(location=3) in float matId;
layout(location=5) in vec3 edges;
uniform mat4 vp;
out vec3 world,base,bary;
flat out vec3 face;
flat out int kind;
void main(){
 world=position;
 base=color;
 bary=edges;
 face=normal;
 kind=int(matId);
 gl_Position=vp*vec4(position,1.);
}
`
// The motion pass reuses the same VAOs on devices missing the frame budget.
const motionFS=`#version 300 es
precision highp float;
precision highp int;
in vec3 base;
flat in vec3 face;
flat in int kind;
uniform vec3 sun;
uniform int phase;
out vec4 pixel;
void main(){
 vec3 c=base*(.65+.43*abs(dot(face,sun)));
 if(phase>0&&(kind==7||kind==8))c=vec3(1.,.84,.52);
 pixel=vec4(c,1.);
}
`
const mainFS=`#version 300 es
precision highp float;
precision highp int;
in vec3 world,base,bary;
flat in vec3 face;
flat in int kind;
uniform vec3 eye,sun,orthoView;
uniform mat4 lightVP,skyVP;
uniform highp sampler2DShadow shadowMap,skyMap;
uniform int phase,lightCount,pathCount;
uniform vec4 lamps[48],paths[16];
out vec4 pixel;

float hash(vec2 p){
 vec3 a=fract(p.xyx*vec3(.1031,.103,.0973));
 a+=dot(a,a.yzx+33.33);
 return fract((a.x+a.y)*a.z);
}
float noise(vec2 p){
 vec2 a=floor(p),b=fract(p);
 b=b*b*(3.-2.*b);
 return mix(mix(hash(a),hash(a+vec2(1,0)),b.x),
            mix(hash(a+vec2(0,1)),hash(a+1.),b.x),b.y);
}
float pcf(vec3 n){
 vec3 q=(lightVP*vec4(world+n*.009,1.)).xyz*.5+.5;
 if(any(greaterThan(abs(q-.5),vec3(.5))))return 1.;
 float vis=0.;
 for(int i=-1;i<=1;i++)for(int j=-1;j<=1;j++){
  vis+=texture(shadowMap,vec3(q.xy+vec2(i,j)/float(textureSize(shadowMap,0).x),q.z-.000012));
 }
 return vis/9.;
}
// Fraction of open sky around a receiver. Sample a spiral in metres,
// so the soft contact along the base survives camera and zoom changes.
float skylight(vec3 n){
 float visible=0.;
 for(int i=0;i<12;i++){
  float a=float(i)*2.399963;
  float r=.048+.003*float(i*i);
  vec3 ray=vec3(cos(a),.73,sin(a));
  ray+=n*max(0.,.16-dot(n,ray));
  vec3 q=(skyVP*vec4(world+r*ray,1.)).xyz*.5+.5;
  visible+=texture(skyMap,q);
 }
 return .50+.50*visible/12.;
}
// Filter the recessed joint in metres. The nearest edge supplies its bevel.
float masonry(vec2 uv,vec2 size,float width,inout vec2 slope,out float jointMask){
 vec2 q=uv/size;
 q.x+=.5*mod(floor(q.y),2.);
 vec2 r=fract(q)-.5;
 vec2 d=(.5-abs(r))*size;
 float dist=min(d.x,d.y);
 vec2 footprint=fwidth(uv);
 float aa=.5*min(.04,d.x<d.y?footprint.x:footprint.y);
 float detail=1.-smoothstep(.42,1.3,fwidth(uv.y)/size.y);
 float joint=.5*width;
 float body=mix(.88,smoothstep(joint-aa-.002,joint+aa+.002,dist),detail);
 vec2 axis=d.x<d.y?vec2(1,0):vec2(0,1);
 jointMask=1.-body;
 slope-=axis*sign(r)*body*jointMask*(kind==1?.58:1.05)*detail;
 float tone=1.+.18*(hash(floor(q))-.5)*detail;
 return mix(kind==1?.84:.68,tone,body);
}
float wood(vec2 uv,bool logWall,inout vec2 slope){
 float course=uv.y/(logWall?.26:.15);
 float rim=fract(course)-.5;
 float fiber=uv.y*95.+2.4*noise(uv*2.)+.5*noise(uv*6.);
 float grain=mix(.5,noise(vec2(uv.x*1.6,fiber)),1.-smoothstep(.006,.026,fwidth(uv.y)));
 float streak=noise(vec2(uv.x*.82,uv.y*19.+noise(uv*.82)));
 float rings=sin(fiber*3.14+grain*5.)*(1.-smoothstep(.004,.024,fwidth(uv.y)));
 slope.y+=.045*rings;
 grain+=.22*rings;
 float aa=min(.25,.5*fwidth(course));
 float detail=1.-smoothstep(.38,1.,fwidth(course));
 float bevel=smoothstep(.41-aa,.5+aa,abs(rim))*detail;
 slope.y+=logWall?rim*1.6*detail:sign(rim)*bevel*.29;
 float board=(hash(vec2(floor(course),3.))-.5)*detail;
 return (.86+.10*grain+.18*streak+.20*board)*(1.-.35*bevel);
}
float metalSeam(float x,inout vec2 slope){
 float t=fract(x/.52+.5)-.5;
 float footprint=min(.45,fwidth(x)/.52);
 float rib=(1.-smoothstep(.004,.023+.52*footprint,abs(t)))*(.023/(.023+.32*footprint));
 slope.x+=sign(t)*rib*.56;
 return 1.-rib*.34;
}
float roofTile(vec2 uv,inout vec2 slope){
 float row=uv.y/.31;
 float wave=6.283185*(uv.x/.22+.5*floor(row));
 float detail=1.-smoothstep(.32,1.,max(fwidth(row),fwidth(uv.x)/.22));
 slope+=vec2(.21*sin(wave),.09*fract(row))*detail;
 return mix(.9,(.94+.06*cos(wave))*(.74+.26*smoothstep(.0,.19,fract(row))),detail);
}
float lawn(vec2 p){
 float dist=5.;
 for(int i=0;i<16;i++){
  if(i>=pathCount)break;
  vec4 box=paths[i];
  dist=min(dist,length(max(abs(p-box.xy)-box.zw,vec2(0))));
 }
 float grass=.57+.12*noise(p*.39)+.045*noise(p*4.);
 return grass*mix(.72,1.,smoothstep(0.,.56,dist));
}
float finish(vec2 uv,inout vec2 slope,out float jointMask){
 jointMask=0.;
 float detail=1.-smoothstep(.003,.035,length(fwidth(uv)));
 float fleck=(hash(floor(uv*170.))-.5)*detail;
 vec2 pores=vec2(noise(uv*87.),noise(uv*87.+41.))-.5;
 if(kind==0||kind==1||kind==12)slope+=pores*detail*.19;
 if(kind==0){
  float wash=.58*noise(uv*1.7)+.42*noise(uv*5.2);
  return 1.+.12*(wash-.5)+.055*fleck;
 }
 if(kind==12||kind==14)return .94+.12*noise(uv*2.)+.1*fleck;
 if(kind==13){
  vec2 panel=fract(uv/vec2(1.2,.6));
  vec2 edge=min(panel,1.-panel)*vec2(1.2,.6);
  return mix(.61,1.,smoothstep(.0,.009,min(edge.x,edge.y)));
 }
 if(kind==1)return masonry(uv,vec2(.25,.075),.009,slope,jointMask)+.09*fleck; // brick
 if(kind==2||kind==3)return wood(uv,kind==3,slope);
 if(kind==4)return metalSeam(uv.x,slope);
 if(kind==5)return roofTile(uv,slope);
 if(kind==6){ // split stone
  slope+=.23*vec2(fleck,noise(uv*26.)-.5);
  return masonry(uv,vec2(.49,.23),.019,slope,jointMask)*(.8+.34*noise(uv*14.))+.18*fleck;
 }
 if(kind==9)return lawn(world.xz);
 if(kind==10)return masonry(world.xz,vec2(.32,.19),.012,slope,jointMask)+.07*fleck;
 if(kind==11)return .87+.2*noise(uv*2.)+.07*fleck;
 return 1.+.085*fleck+.036*(noise(uv*6.)-.5);
}
vec3 glass(vec3 n,vec3 view){
 float fresnel=.14+.86*pow(1.-clamp(dot(n,view),0.,1.),5.);
 vec3 ray=reflect(-view,n);
 vec3 sky=mix(vec3(.92,.9,.76),vec3(.19,.49,.79),smoothstep(-.03,.62,ray.y));
 vec3 env=mix(vec3(.05,.083,.073),sky,smoothstep(-.27,.12,ray.y));
 if(phase==0){
  // A finite-distance horizon gives panes parallax even in an orthographic view.
  vec2 pane=vec2(world.x+world.z,world.y);
  float canopy=noise(pane*vec2(.52,.14)+ray.xz*2.);
  float horizon=ray.y+(world.y-2.)/11.+(canopy-.5)*.24;
  float skyAmount=smoothstep(-.58,.20,horizon);
  vec3 reflected=mix(vec3(.072,.095,.086),sky*vec3(.55,.74,.96),skyAmount);
  float depth=.56+.44*noise(pane*vec2(1.7,.45)+ray.xy);
  vec3 room=vec3(.047,.089,.115)*depth;
  return mix(room,reflected,.12+.46*fresnel)*mix(.64,1.,skylight(n));
 }
 float room=.64+.36*noise(vec2(world.x+world.z,world.y)*1.5+ray.xy);
 return mix(vec3(2.4,1.02,.29)*room,env*.4,fresnel*.63);
}
vec3 localLight(){
 float sum=0.;
 for(int i=0;i<48;i++){
  if(i>=lightCount)break;
  vec3 delta=world-lamps[i].xyz;
  sum+=max(0.,1.-dot(delta,delta)*.18)*lamps[i].w/(.5+dot(delta,delta));
 }
 return vec3(1.,.46,.13)*min(sum,.84);
}
vec3 aces(vec3 c){
 return pow(clamp(c*(2.51*c+.03)/(c*(2.43*c+.59)+.14),0.,1.),vec3(.4545));
}
float crease(){
 vec3 px=max(abs(dFdx(bary))+abs(dFdy(bary)),vec3(.00001));
 vec3 edge=smoothstep(vec3(0.),px*.87,bary);
 return min(edge.x,min(edge.y,edge.z));
}
vec3 shade(vec3 n,vec3 view,float albedo,float jointMask){
 float light=dot(n,sun);
 float direct=kind==11?.35+.65*abs(light):max(0.,light);
 vec3 ambient=mix(vec3(.19,.155,.13),vec3(.41,.456,.51),n.y*.5+.5);
 vec3 beam=vec3(1.06,.94,.775);
 if(phase==1){ambient*=vec3(.85,.76,.95);beam=vec3(1.8,.85,.39);}
 if(phase==2){ambient*=vec3(.46,.67,1.);beam=vec3(.52,.74,1.3);}
 // Decode the sRGB palette before applying diffuse and reflected light.
 vec3 c=mix(base/12.92,pow((base+.055)/1.055,vec3(2.4)),step(.04045,base))*albedo;
 if(kind==1){
  c=mix(c,vec3(.32,.288,.245),.34*jointMask);
 }
 if(kind==4)c*=.81+.045*noise(world.xz*.7);
 if(kind==5||kind==14){
  float value=dot(c,vec3(.213,.715,.072));
  c=mix(c,vec3(value),kind==14?.68:.14)*(kind==14?.62:.76);
 }
 if(kind==9)c=mix(c,vec3(.23,.323,.142),.48);
 if(kind==11)c=mix(c,vec3(dot(c,vec3(.3,.6,.1))),.11);
 if(kind==1||kind==2||kind==6){
  float warmth=noise(vec2(world.x+world.z,world.y)*1.6)-.5;
  c*=1.+warmth*vec3(.14,.035,-.095);
 }
 float vis=pcf(normalize(face)*sign(dot(face,view)));
 float openSky=skylight(dot(face,view)<0.?-face:face);
 vec3 lit=c*(ambient*openSky+beam*direct*vis*mix(.80,1.,openSky));
 // GGX direct reflection with Schlick Fresnel and Smith visibility.
 float rough=kind==4?.68:kind==13?.7:kind==2||kind==5?.76:.87;
 float a2=rough*rough*rough*rough,k=(rough+1.)*(rough+1.)/8.;
 vec3 halfDir=normalize(view+sun);
 float nh=max(dot(n,halfDir),0.),nv=clamp(dot(n,view),.001,1.);
 float den=nh*nh*(a2-1.)+1.;
 float distribution=a2/(3.14159*den*den);
 float smith=direct/(direct*(1.-k)+k)/(nv*(1.-k)+k);
 vec3 f0=kind==4?mix(vec3(.045),c,.16):vec3(.04);
 vec3 fresnel=f0+(1.-f0)*pow(1.-clamp(dot(view,halfDir),0.,1.),5.);
 lit+=beam*vis*fresnel*distribution*smith*.25;
 if(kind==2||kind==3){
  // Rough wood scatters sky light across the grain even away from the specular lobe.
  vec3 scatter=mix(ambient,vec3(.43,.45,.48),phase==0?.45:0.);
  lit+=scatter*sqrt(openSky)*f0*albedo*(1.32+.44*n.y);
 }
 float sky=smoothstep(-.25,.78,reflect(-view,n).y);
 lit+=ambient*mix(.18,1.,sky)*(f0+vec3(.35*pow(1.-nv,5.)))*(1.-rough);
 if(kind==9)lit*=vec3(.8,.85,.77);
 if(phase>0){
  float bounce=kind==4||kind==5||kind==14?.15:1.;
  lit+=bounce*localLight()*(c+.22);
 }
 return lit;
}
void main(){
 vec3 view=length(orthoView)>.5?orthoView:normalize(eye-world);
 vec3 n=dot(face,view)<0.?-face:face;
 vec3 across=abs(n.y)>.9999?vec3(1,0,0):normalize(cross(vec3(0,1,0),n));
 vec3 along=cross(n,across);
 vec2 uv=vec2(dot(world,across),dot(world,along)),slope=vec2(0.);
 float jointMask;
 float albedo=finish(uv,slope,jointMask);
 vec3 bumped=normalize(n+slope.x*across+slope.y*along);
 vec3 c;
 if(kind==7)c=glass(n,view);
 else if(kind==8&&phase>0)c=vec3(4.,1.65,.38);
 else c=shade(bumped,view,albedo,jointMask);
 pixel=vec4(aces(c)*mix(.96,1.,crease()),1.);
}
`
"""

_RENDER = """
function program(gl,vertex,fragment){
 const handle=gl.createProgram()
 function attach(type,source){
  const shader=gl.createShader(type)
  gl.shaderSource(shader,source)
  gl.compileShader(shader)
  if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(shader))
  gl.attachShader(handle,shader)
  gl.deleteShader(shader)
 }
 attach(gl.VERTEX_SHADER,vertex)
 attach(gl.FRAGMENT_SHADER,fragment)
 gl.linkProgram(handle)
 if(!gl.getProgramParameter(handle,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(handle))
 const uniforms={}
 for(let i=0;i<gl.getProgramParameter(handle,gl.ACTIVE_UNIFORMS);i++){
  const name=gl.getActiveUniform(handle,i).name
  uniforms[name.split('[')[0]]=gl.getUniformLocation(handle,name)
 }
 return {handle,...uniforms}
}
function upload(gl,parts){
 const ranges=batches(parts).map(data=>{
  const vao=gl.createVertexArray()
  gl.bindVertexArray(vao)
  gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer())
  gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(data),gl.STATIC_DRAW)
  let offset=0
  for(const [loc,size] of [3,3,3,1,1,3].entries()){
   gl.enableVertexAttribArray(loc)
   gl.vertexAttribPointer(loc,size,gl.FLOAT,false,56,offset)
   offset+=size*4
  }
  return {vao,count:data.length/14}
 })
 return (pass,vp)=>{
  gl.useProgram(pass.handle)
  gl.uniformMatrix4fv(pass.vp,false,vp)
  ranges.forEach(({vao,count},i)=>{
   if(!layers[i].checked||!count)return
   gl.bindVertexArray(vao)
   gl.drawArrays(gl.TRIANGLES,0,count)
  })
  gl.bindVertexArray(null)
 }
}
function checkTarget(gl){
 if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE){
  throw Error('WebGL framebuffer incomplete')
 }
}
function shadowTarget(gl,unit){
 gl.activeTexture(unit)
 const fbo=gl.createFramebuffer(),depth=gl.createTexture()
 gl.bindFramebuffer(gl.FRAMEBUFFER,fbo)
 gl.bindTexture(gl.TEXTURE_2D,depth)
 gl.texStorage2D(gl.TEXTURE_2D,1,gl.DEPTH_COMPONENT24,shadowSize,shadowSize)
 function param(k,v){gl.texParameteri(gl.TEXTURE_2D,k,v)}
 param(gl.TEXTURE_COMPARE_MODE,gl.COMPARE_REF_TO_TEXTURE)
 param(gl.TEXTURE_MIN_FILTER,gl.LINEAR)
 param(gl.TEXTURE_MAG_FILTER,gl.LINEAR)
 param(gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE)
 param(gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE)
 gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,depth,0)
 gl.drawBuffers([gl.NONE])
 gl.readBuffer(gl.NONE)
 checkTarget(gl)
 return fbo
}
function picker(gl,draw){
 const pass=program(gl,idVS,idFS),fbo=gl.createFramebuffer()
 const color=gl.createRenderbuffer(),depth=gl.createRenderbuffer()
 let w,h
 function attach(buffer,format,point){
  gl.bindRenderbuffer(gl.RENDERBUFFER,buffer)
  gl.renderbufferStorage(gl.RENDERBUFFER,format,w,h)
  gl.framebufferRenderbuffer(gl.FRAMEBUFFER,point,gl.RENDERBUFFER,buffer)
 }
 return ({vp},x,y)=>{
  gl.bindFramebuffer(gl.FRAMEBUFFER,fbo)
  if(w!==canvas.width||h!==canvas.height){
   w=canvas.width;h=canvas.height
   attach(color,gl.RGBA8,gl.COLOR_ATTACHMENT0)
   attach(depth,gl.DEPTH_COMPONENT24,gl.DEPTH_ATTACHMENT)
   checkTarget(gl)
  }
  gl.viewport(0,0,w,h)
  gl.enable(gl.SCISSOR_TEST)
  gl.scissor(x,h-1-y,1,1)
  gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
  draw(pass,vp)
  const pixel=new Uint8Array(4)
  gl.readPixels(x,h-1-y,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel)
  gl.disable(gl.SCISSOR_TEST)
  gl.bindFramebuffer(gl.FRAMEBUFFER,null)
  return pixel[0]+256*pixel[1]+65536*pixel[2]
 }
}
const sun=unit([[-.72,.92,.59],[-.94,.34,.45],[.46,.86,-.38]][phase])
function illumination(gl,main){
 const right=unit(cross(up,sun)),axes={right,back:sun,vertical:cross(sun,right)}
 const pass=program(gl,depthVS,depthFS)
 const fbo=shadowTarget(gl,gl.TEXTURE0),sky=shadowTarget(gl,gl.TEXTURE1)
 gl.activeTexture(gl.TEXTURE0)
 gl.useProgram(main.handle)
 gl.uniform3fv(main.sun,sun)
 gl.uniform1i(main.phase,phase)
 gl.uniform1i(main.shadowMap,0)
 gl.uniform1i(main.skyMap,1)
 let previous,mask
 return (scene,draw)=>{
  const visible=layers.map(l=>Number(l.checked)).join('')
  if(previous===scene&&mask===visible)return
  previous=scene
  mask=visible
  const size=Math.hypot(...scene.all.size())*.51
  const vp=matrix(axes,add(scene.all.center(),sun,size+1),size,1)
  gl.bindFramebuffer(gl.FRAMEBUFFER,fbo)
  gl.viewport(0,0,shadowSize,shadowSize)
  gl.clear(gl.DEPTH_BUFFER_BIT)
  gl.enable(gl.POLYGON_OFFSET_FILL)
  gl.polygonOffset(1.6,3)
  draw(pass,vp)
  gl.disable(gl.POLYGON_OFFSET_FILL)
  const skyVP=matrix(basis(0,Math.PI/2),add(scene.all.center(),up,size+1),size,1)
  gl.bindFramebuffer(gl.FRAMEBUFFER,sky)
  gl.clear(gl.DEPTH_BUFFER_BIT)
  draw(pass,skyVP)
  gl.bindFramebuffer(gl.FRAMEBUFFER,null)
  sources(gl,scene,main)
  gl.uniformMatrix4fv(main.lightVP,false,vp)
  gl.uniformMatrix4fv(main.skyVP,false,skyVP)
 }
}
function sources(gl,scene,main){
 gl.useProgram(main.handle)
 const lights=scene.lights.filter(l=>phase&&layers[l.layer].checked).slice(0,48)
 gl.uniform1i(main.lightCount,lights.length)
 if(lights.length)gl.uniform4fv(main.lamps,lights.flatMap(({box,matId})=>
  [...box.center(),matId===7?.44:.68]))
 const boxes=scene.paths.slice(0,15)
 if(layers[0].checked)boxes.push(scene.house)
 gl.uniform1i(main.pathCount,boxes.length)
 if(boxes.length)gl.uniform4fv(main.paths,boxes.flatMap(box=>{
  const [x,,z]=box.center(),[w,,d]=box.size()
  return [x,z,w*.5,d*.5]
 }))
}
function engine(gl){
 const main=program(gl,mainVS,mainFS),sky=program(gl,skyVS,skyFS)
 const shadows=illumination(gl,main)
 const motion=program(gl,mainVS,motionFS)
 gl.useProgram(motion.handle)
 gl.uniform1i(motion.phase,phase)
 gl.uniform3fv(motion.sun,sun)
 gl.useProgram(sky.handle)
 gl.uniform1i(sky.phase,phase)
 gl.disable(gl.DITHER)
 gl.enable(gl.DEPTH_TEST)
 gl.depthFunc(gl.LEQUAL)
 return (scene,inspectable=false)=>{
  const draw=upload(gl,scene.parts)
  function render({vp,eye,axes,projection},preview){
   if(!preview)shadows(scene,draw)
   gl.viewport(0,0,canvas.width,canvas.height)
   gl.clear(gl.DEPTH_BUFFER_BIT)
   gl.useProgram(sky.handle)
   gl.drawArrays(gl.TRIANGLES,0,3)
   if(preview)return draw(motion,vp)
   gl.useProgram(main.handle)
   gl.uniform3fv(main.eye,eye)
   gl.uniform3fv(main.orthoView,projection==='ortho'?axes.back:[0,0,0])
   draw(main,vp)
  }
  return {pick:inspectable?picker(gl,draw):null,draw:render}
 }
}
"""

_FALLBACK = """
function fallback(scene){
 const ctx=canvas.getContext('2d')
 let W,H,ids,depth,pixels
 function project(vp,v){
  const clip=i=>vp[i]*v[0]+vp[i+4]*v[1]+vp[i+8]*v[2]+vp[i+12]
  const w=clip(3)
  return [(1+clip(0)/w)*W/2,(1-clip(1)/w)*H/2,-clip(2)/w]
 }
 function triangle(pts,rgb,id){
  const [[x,y,z],[a,b,c],[u,v,w]]=pts
  const det=(b-v)*(x-u)+(u-a)*(y-v)
  if(Math.abs(det)<.001)return
  const left=Math.max(0,Math.floor(Math.min(x,a,u)))
  const right=Math.min(W-1,Math.ceil(Math.max(x,a,u)))
  const top=Math.max(0,Math.floor(Math.min(y,b,v)))
  const end=Math.min(H-1,Math.ceil(Math.max(y,b,v)))
  for(let j=top;j<=end;j++) for(let i=left;i<=right;i++){
   const m=((b-v)*(i-u)+(u-a)*(j-v))/det
   const n=((v-y)*(i-u)+(x-u)*(j-v))/det
   if(m<0||n<0||m+n>1.00001)continue
   const h=m*z+n*c+(1-m-n)*w,k=j*W+i
   if(h<depth[k]-.00001)continue
   depth[k]=h;ids[k]=id
   pixels.data.set(rgb,k*4)
  }
 }
 const parts=scene.parts.map(part=>({...part,faces:triangles(part.p)}))
 function draw({vp}){
  W=canvas.width;H=canvas.height
  pixels=ctx.createImageData(W,H)
  depth=new Float32Array(W*H).fill(-Infinity)
  ids=new Uint32Array(W*H)
  for(const {layer,faces,color,id} of parts){
   if(!layers[layer].checked)continue
   for(const {points,normal} of faces){
    const pts=points.map(v=>project(vp,v))
    if(pts.some(v=>Math.abs(v[2])>1))continue
    const f=.64+.5*Math.abs(dot(normal,[.45,.82,.35]))
    triangle(pts,[color[0]*f,color[1]*f,color[2]*f,255],id)
   }
  }
  ctx.putImageData(pixels,0,0)
 }
 return {draw,pick(state,x,y){draw(state);return ids[y*W+x]}}
}
"""

SHARED = _GEOMETRY + _PROJECTION + _POINTERS + _SHADERS + _RENDER
ENGINE = "const shadowSize=2048\n" + SHARED + _CAMERA + _FALLBACK
