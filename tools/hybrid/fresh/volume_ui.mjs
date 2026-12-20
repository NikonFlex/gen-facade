import * as T from './three.module.js';
import {homes,edges} from './volumes.mjs';
import {build} from './volume_mesh.mjs';
const $=id=>document.getElementById(id);
const canvas=$('canvas'),scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.1,140);
const renderer=document.createElement('canvas').getContext('webgl2')?new T.WebGLRenderer({canvas,antialias:true,preserveDrawingBuffer:true}):null;
if(renderer){
 renderer.setPixelRatio(Math.min(window.devicePixelRatio,2));
 renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;
}else{
 $('still').hidden=false;$('scales').hidden=true;$('hint').textContent='Браузер без WebGL 2. Показан сохранённый вид. Дополнительные ракурсы есть в PDF.';
}
scene.background=new T.Color('#e8eadc');
const sun=new T.DirectionalLight('#fff0d6',2.24);
sun.position.set(13,23,16);sun.castShadow=true;
Object.assign(sun.shadow.camera,{left:-15,right:15,top:15,bottom:-15,near:1,far:65});
sun.shadow.mapSize.set(2048,2048);sun.shadow.normalBias=.018;sun.shadow.bias=-.00015;
scene.add(sun,new T.HemisphereLight('#f0f8ff','#b3ac95',1.73));
let h,model,theta,phi,zoom=1,plain=false,last;
function draw(){
 if(!renderer||!model)return;
 const w=canvas.clientWidth,d=canvas.clientHeight,aspect=w/d;
 renderer.setSize(w,d,false);
 const y=[0,2.1,1.14,2.15,3.2,2.6,2][h.id];
 camera.position.set(42*Math.sin(theta)*Math.cos(phi),y+42*Math.sin(phi),42*Math.cos(theta)*Math.cos(phi));
 camera.lookAt(0,y,0);camera.updateMatrixWorld();
 const pts=h.parts.flatMap(p=>p.points.flatMap(([x,z])=>[p.y,p.Y].map(v=>new T.Vector3(x,v,z))));
 for(const p of h.parts){
  const [type,a,b]=p.roof;
  if(type==='ridge'||type==='shed')for(const z of [p.z,p.Z])pts.push(new T.Vector3(type==='ridge'?p.x+(p.X-p.x)*a:a>0?p.X:p.x,p.Y+(b||Math.abs(a)),z));
  if(type==='pyramid')pts.push(new T.Vector3(0,p.Y+a,3));
 }
 const bounds=new T.Box3().setFromPoints(pts.map(p=>p.applyMatrix4(camera.matrixWorldInverse)));
 const center=bounds.getCenter(new T.Vector3()),size=bounds.getSize(new T.Vector3());
 const extent=Math.max((size.x+3.3)/aspect,size.y+3.5)/zoom;
 camera.left=center.x-extent*aspect/2;camera.right=center.x+extent*aspect/2;
 camera.top=center.y+extent/2;camera.bottom=center.y-extent/2;
 camera.updateProjectionMatrix();renderer.render(scene,camera);
}
function button(id,title,fn){
 const b=document.createElement('button');b.textContent=title;b.onclick=fn;$(id).append(b);return b;
}
function plan(level){
 const heights=h.id===3?[0,1.5]:h.id===4||h.id===5?[0,3.2]:[0];
 const lines=[];
 $('levels').replaceChildren();
 for(const y of heights)button('levels',y?'+'+y.toFixed(2).replace('.',',')+' м':'±0,00 м',()=>plan(y)).setAttribute('aria-pressed',level===y);
 const active=p=>h.id===3?level===p.y:level>=p.y&&level<p.Y;
 for(const p of [...h.parts].sort((a,b)=>Number(active(a))-Number(active(b)))){
  const on=active(p);
  lines.push('<polygon points="'+p.points.map(v=>v.join(',')).join(' ')+'" stroke="#2b4b42" stroke-width=".11" '+(on?'fill="#e1e6d4"':'stroke-dasharray=".35 .29" fill="none"')+'/>');
  if(on)for(const e of edges(p))for(const [x,w,b,t,,kind] of e.row){
   if(level+1.6<p.y+b||level+1.6>p.y+t)continue;
   const a=x-w/2,c=x+w/2;
   lines.push('<line x1="'+(e.x+a*e.dx)+'" y1="'+(e.z+a*e.dz)+'" x2="'+(e.x+c*e.dx)+'" y2="'+(e.z+c*e.dz)+'" stroke="'+({entry:'#cf682b',exit:'#009681',window:'#1e383a'}[kind])+'" stroke-width=".44"/>');
  }
 }
 $('plan').innerHTML=lines.join('')+'<path d="M-9 9.5h5m-5 0v-.4m5 0v-.4" stroke="#1b433c" stroke-width=".1"/><text x="-3.6" y="9.75" font-size=".84">5 м</text>';
}
function rebuild(){
 if(model){scene.remove(model);model.traverse(m=>{m.geometry?.dispose();m.material?.dispose()})}
 if(renderer){model=build(h,true,plain);scene.add(model);draw()}
}
function select(home){
 h=home;theta=h.angle;phi=h.id===5?.26:.37;zoom=1;plain=false;
 history.replaceState(null,'','#'+h.id);
 $('name').textContent=h.name;$('tag').textContent='0'+h.id+'　/　'+h.tag;
 $('idea').textContent=h.idea;$('download').href='glb/'+h.id+'.glb';
 if(!renderer)$('still').src=h.id+'.jpg';
 [...$('list').children].forEach((b,i)=>b.setAttribute('aria-pressed',i===h.id-1));
 $('read').innerHTML=h.cards.map(([id,title,body])=>'<article><a target="_blank" rel="noopener" href="../library.html#'+id+'">'+id+' · '+title+' ↗</a><p>'+body+'</p></article>').join('');
 $('views').replaceChildren();
 if(renderer){
  for(const [name,t,p] of [['Объём',h.angle,h.id===5?.26:.37],['Спереди',0,.001],['Справа',Math.PI/2,.001],['Сзади',Math.PI,.001],['Слева',-Math.PI/2,.001],['Сверху',0,1.5707]]){
   button('views',name,()=>{theta=t;phi=p;zoom=1;draw()});
  }
  const b=button('views','Без цвета',()=>{plain=!plain;b.textContent=plain?'Вернуть цвет':'Без цвета';rebuild()});
 }
 plan(0);rebuild();
}
for(const v of homes){
 const b=button('list','',()=>select(v));
 b.innerHTML='<img alt="" src="'+v.id+'.jpg">'+v.name;
}
function scale(k){zoom=Math.max(.6,Math.min(3,zoom*k));draw()}
$('plus').onclick=()=>scale(1.16);$('minus').onclick=()=>scale(1/1.16);
canvas.onwheel=e=>{e.preventDefault();scale(e.deltaY<0?1.09:1/1.09)};
canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);last=e};
canvas.onpointermove=e=>{if(last?.pointerId!==e.pointerId)return;theta-=(e.clientX-last.clientX)*.009;phi=Math.max(.002,Math.min(1.568,phi+(e.clientY-last.clientY)*.008));last=e;draw()};
canvas.onlostpointercapture=()=>{last=null};
select(homes[Number(location.hash.slice(1))-1]||homes[0]);
new ResizeObserver(draw).observe(canvas);
