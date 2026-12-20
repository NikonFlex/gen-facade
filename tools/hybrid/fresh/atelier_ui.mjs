import * as T from './three.module.js';
import {build} from './atelier_mesh.mjs';
const $=id=>document.getElementById(id);
const homes=await (await fetch('./homes.json')).json();
const labels=['Северная доска','Кирпичная усадьба','Дом прерий','Светлый модернизм'];
const text=[
 'Вертикальные рейки, светлые рамы и высокий фронтон. На широких участках стены окна собраны попарно. Узкий козырёк отмечает вход.',
 'Вальмовая крыша, светлые углы, карниз и переплёты. Сравните равновесие окон справа и слева от входа при смещении холла.',
 'Низкие скаты и глубокие свесы. Горизонтальные пояса соединяют широкие трёхчастные окна. Со стороны сада открывается терраса с перголой.',
 'Плоская кровля и светлые плоскости. Деревянные рейки выделяют вход. Окна гостиной опущены ближе к полу, хозяйственное окно поднято.'
];
import {audit,rules,decisions} from './atelier_rules.mjs';
const results=new Map(homes.map(v=>[v.id,audit(v,homes.filter(o=>o.plan===v.plan))]));
const codes=Object.keys(rules).sort();
const variable=new Set(codes.filter(c=>[...results.values()].some(r=>r[c][0]===false)));
let selected=0;
function explain(){
 $('ideas').hidden=!!pair;
 if(pair)return;
 const cards=decisions(h);
 $('topics').replaceChildren();
 function select(i,turn){
   const c=cards[i];
   [...$('topics').children].forEach((el,k)=>el.setAttribute('aria-pressed',k===i));
   $('topic').textContent=c.kind+' · '+['Объём','Улица','Справа','Сад'][c.view];
   $('decision').textContent=c.text;
   $('source').href='../library.html#'+c.code;
   $('source').textContent='Исходный вопрос № '+c.code+' ↗';
   if(turn){
     if(plain){plain=false;show()}
     $('cameras').children[c.view].click();
   }
 }
 cards.forEach((c,i)=>{
   const b=document.createElement('button');
   b.textContent=c.code+' · '+c.title;
   b.onclick=()=>{selected=i;select(i,true)};
   $('topics').append(b);
 });
 select(selected,false);
}
function checks(){
 $('checks').hidden=!!pair;
 if(pair){$('checks').open=false;return}
 const r=results.get(h.id),count=x=>codes.filter(c=>r[c][0]===x).length;
 const summary=count(true)+' из '+(codes.length-count(null))+' признаков совпали';
 $('rules').innerHTML='<strong>'+summary+'</strong><br>Иначе — '+count(false)+' · неприменимо — '+count(null)+'<br>Это описание геометрии, не оценка красоты.<br><a href="#checks">Разобрать по карточкам ↓</a>';
 $('rules').querySelector('a').onclick=e=>{e.preventDefault();$('checks').open=true;$('checks').scrollIntoView()};
 $('checkTitle').textContent=h.id+' · '+summary+' · Все условия и замеры';
 for(const id of ['differences','common','absent'])$(id).replaceChildren();
 for(const c of codes){
   const [ok,detail]=r[c],el=document.createElement('article');
   el.dataset.state=String(ok);
   el.innerHTML='<b><a href="../library.html#'+c+'" target="_blank" rel="noopener">'+c+'</a> · '+(ok===null?'Нет условий':ok?'Да':'Иначе')+'</b><div>'+rules[c]+'<small>'+detail+'</small></div>';
   $(ok===null?'absent':variable.has(c)?'differences':'common').append(el);
 }
 $('absent').previousElementSibling.hidden=!count(null);
}
let [index,style]=location.hash.slice(1).split('-').map(x=>Number(x)-1);
if(!Number.isInteger(index)||index<0||index>=80)index=1;
if(!Number.isInteger(style)||style<0||style>=4)style=0;
let pair=null,seen=new Set();
let theta=.55,phi=.29,zoom=1,plain=false,model,h;
for(let i=0;i<80;i++){
 const a=homes[i*4];$('number').add(new Option('План '+a.id.slice(0,2)+' · '+(a.levels===1?'1 этаж':'2 этажа'),i));
}
labels.forEach((v,i)=>{
 const b=document.createElement('button');b.innerHTML='<img alt="" src="./thumb'+i+'.jpg"><span>'+v+'</span>';b.onclick=()=>{style=i;show()};$('styles').append(b);
});
const canvas=$('view'),scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.1,140);
const renderer=new T.WebGLRenderer({canvas,antialias:true,preserveDrawingBuffer:true});
renderer.setPixelRatio(Math.min(window.devicePixelRatio,2));
renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;
scene.background=new T.Color('#e3ebe9');scene.fog=new T.FogExp2('#e3ebe9',.009);
const sun=new T.DirectionalLight('#fff0d6',2.45);
sun.position.set(12,21,16);sun.castShadow=true;
Object.assign(sun.shadow.camera,{left:-14,right:14,top:14,bottom:-14,near:1,far:65});
sun.shadow.mapSize.set(2048,2048);sun.shadow.normalBias=.012;sun.shadow.bias=-.00015;
scene.add(sun,new T.HemisphereLight('#e5f4ff','#f8e6d3',1.72));
const site=new T.Group();scene.add(site);
function add(geo,c,x,y,z,shade=true){
 const m=new T.Mesh(geo,new T.MeshStandardMaterial({color:c,roughness:1}));
 m.position.set(x,y,z);m.receiveShadow=true;m.castShadow=shade;site.add(m);return m
}
function yard(){
 while(site.children.length){const a=site.children[0];a.geometry.dispose();a.material.dispose();site.remove(a)}
 add(new T.BoxGeometry(130,.1,130),'#c4cdb9',0,-.40,0,false);
 const door=h.center-h.w/2;
 for(let i=0;i<13;i++)add(new T.BoxGeometry(1.86,.05,.52),'#d9d3c4',door,-.32,h.d/2+2.42+.58*i);
 for(const q of [-1,1]){
   const w=h.w*.31,x=q*h.w*.325;
   add(new T.BoxGeometry(w,.065,.95),'#797955',x,-.313,h.d/2+.63);
   for(let j=0;j<10;j++){
     const a=add(new T.DodecahedronGeometry(.34+.054*Math.sin(j*8),0),['#788950','#617854','#839660'][j%3],x+(j-4.5)*(w-.28)/10,-.04,h.d/2+.64+.1*Math.sin(j*3));
     a.rotation.y=j;a.scale.y=.8+.24*Math.cos(j*2);
   }
 }
}
function draw(){
 const w=canvas.clientWidth,d=canvas.clientHeight,aspect=w/d;
 renderer.setSize(w,d,false);
 const extent=Math.max(16.6,Math.hypot(h.w+2,h.d+4)*1.13/aspect,(h.levels*h.pitch+h.w*.3+6.6),Math.sin(phi)*(h.d+5)+Math.cos(phi)*9)/zoom;
 camera.left=-extent*aspect/2;camera.right=-camera.left;camera.top=extent/2;camera.bottom=-extent/2;
 const y=h.levels*h.pitch*.5+h.w*.052;
 camera.position.set(35*Math.sin(theta)*Math.cos(phi),y+35*Math.sin(phi),35*Math.cos(theta)*Math.cos(phi));
 camera.lookAt(0,y,0);camera.updateProjectionMatrix();renderer.render(scene,camera);
}
function plan(){
 const k=Math.min(285/h.w,180/h.d),X=(300-h.w*k)/2,Y=(200-h.d*k)/2;
 const path=(x,y,a,b,c,w)=>'<path d="M'+x+' '+y+'L'+a+' '+b+'" stroke="'+c+'" stroke-width="'+w+'"/>';
 let v='<rect x="'+X+'" y="'+Y+'" width="'+h.w*k+'" height="'+h.d*k+'" fill="#e2e4d7" stroke="#1b433e" stroke-width="3"/>';
 const y=Y+(h.d-h.cross)*k;
 v+=path(X,y,X+h.w*k,y,'#8e998a',2);
 for(const q of [-1,1])v+=path(X+(h.center+q*h.hall/2)*k,Y,X+(h.center+q*h.hall/2)*k,Y+h.d*k,'#8e998a',2);
 for(const o of h.openings.filter(o=>!o.level)){
   const coord=x=>({S:[x,h.d],E:[h.w,h.d-x],N:[h.w-x,0],W:[0,x]})[o.side];
   const [a,b]=coord(o.x-o.width/2),[c,d]=coord(o.x+o.width/2);
   v+=path(X+a*k,Y+b*k,X+c*k,Y+d*k,o.kind==='window'?'#009e91':'#ce742b',7);
 }
 $('plan').innerHTML=v;
}
function show(){
 h=homes[4*index+style];$('number').value=index;
 if(model){scene.remove(model);for(const m of model.children){m.geometry.dispose();m.material.dispose()}}
 model=build(h,plain);scene.add(model);yard();plan();
 $('name').textContent=h.id+'　'+labels[style];$('description').textContent=text[style];
 $('stats').textContent=h.w+' × '+h.d+' м　·　Окон '+(h.openings.length-2)+'　·　Этаж '+h.pitch+' м';
 explain();checks();
 $('download').href='glb/'+h.id+'.glb';if(!pair)history.replaceState(null,'','#'+h.id);
 else{
   seen.add(style);
   [...$('switch').querySelectorAll('button')].forEach((el,k)=>el.setAttribute('aria-pressed',pair[k]===style));
 }
 [...$('styles').children].forEach((el,i)=>el.setAttribute('aria-pressed',i===style));
 $('neutral').setAttribute('aria-pressed',plain);
 $('neutral').textContent=plain?'Вернуть отделку и навесы':'Скрыть отделку и навесы';
 draw();
}
$('prev').onclick=()=>{index=(index+79)%80;show()};$('next').onclick=()=>{index=(index+1)%80;show()};
$('number').onchange=e=>{index=+e.target.value;show()};$('neutral').onclick=()=>{plain=!plain;show()};
for(const [name,t,p] of [['Объём',.55,.29],['Улица',0,.015],['Справа',Math.PI/2,.015],['Сад',Math.PI,.015],['Слева',-Math.PI/2,.015],['Сверху',0,1.565]]){
 const b=document.createElement('button');b.textContent=name;b.onclick=()=>{theta=t;phi=p;zoom=1;draw()};$('cameras').append(b);
}
function scale(k){zoom=Math.max(.56,Math.min(3,zoom*k));draw()}
$('in').onclick=()=>scale(1.18);$('out').onclick=()=>scale(1/1.18);
let last;
canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);last=e};
canvas.onpointermove=e=>{if(!last||last.pointerId!==e.pointerId)return;theta-=(e.clientX-last.clientX)*.009;phi=Math.min(1.565,Math.max(.015,phi+(e.clientY-last.clientY)*.007));last=e;draw()};
canvas.onlostpointercapture=()=>{last=null};canvas.onwheel=e=>{e.preventDefault();scale(Math.exp(-e.deltaY*.001))};
show();new ResizeObserver(draw).observe(canvas);
const questions=[['proportion','Пропорции окон и стен'],['unity','Согласованность четырёх видов'],['entry','Понятность главного входа'],['own','Какой дом выбрали бы вы?']];
for(const [id,title] of questions){
 const label=document.createElement('label');label.textContent=title;
 const input=document.createElement('select');input.name=id;input.required=true;
 for(const [code,value] of [['','Выберите ответ'],['a','А'],['b','Б'],['equal','Оба равноценны'],['reject','Оба не подходят'],['skip','Не могу оценить']])
   input.add(new Option(value,code));
 label.append(input);$('vote').append(label);
}
const submit=document.createElement('button');submit.textContent='Сохранить и показать названия';$('vote').append(submit);
const storage='atelier-1';
function compare(on){
 const k=crypto.getRandomValues(new Uint32Array(1))[0]%12;
 pair=on?[Math.floor(k/3),(Math.floor(k/3)+1+k%3)%4]:null;
 for(const id of ['prev','number','next','styles','info','download'])$(id).hidden=on;
 $('pair').textContent=on?'Выйти из сравнения':'Сравнить А / Б';
 $('review').hidden=$('switch').hidden=!on;
 if(on){
   seen.clear();plain=false;style=pair[0];$('vote').reset();$('vote').hidden=false;
   $('verdict').textContent='Ответ останется в этом браузере.';
   history.replaceState(null,'',location.pathname+'#pair');
 }
 show();
}
$('pair').onclick=()=>compare(!pair);
[...$('switch').querySelectorAll('button')].forEach((el,k)=>el.onclick=()=>{style=pair[k];show()});
$('vote').onsubmit=e=>{
 e.preventDefault();
 if(seen.size!==2){$('verdict').textContent='Сначала осмотрите обе версии.';return}
 const record={plan:index+1,versions:pair.map(i=>labels[i]),answers:Object.fromEntries(new FormData(e.target)),version:1};
 const answers=JSON.parse(localStorage.getItem(storage)||'[]');
 localStorage.setItem(storage,JSON.stringify([...answers,record]));
 $('vote').hidden=true;$('verdict').textContent='Сохранено. А — '+labels[pair[0]]+'. Б — '+labels[pair[1]]+'.';
};
$('save').onclick=()=>{
 const answersFile=new Blob([localStorage.getItem(storage)||'[]'],{type:'application/json'});
 const link=document.createElement('a');
 link.href=URL.createObjectURL(answersFile);
 link.download='atelier-answers.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),3000);
};
