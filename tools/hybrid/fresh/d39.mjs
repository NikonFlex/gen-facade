import * as T from './three.module.js';
/*UV*/
const extended=data.version==='D40';
const files=/*FILES*/{};
const $=id=>document.getElementById(id);
const {styles,kinds,groups,assets}=data;
const options=(id,map)=>Object.entries(map).forEach(([v,t])=>$(id).add(new Option(t,v)));
options('style',{classic:'Классический',modern:'Современный',scandinavian:'Скандинавский',barnhouse:'Барнхаус',chalet:'Шале',russian:'Русский',russian_timber:'Русский деревянный',american:'Американский',craftsman:'Крафтсман',prairie:'Прерии',mediterranean:'Средиземноморский',english:'Английский'});
options('rail',{balusters:'Балясины',glass:'Стекло',cross:'Перекрестия',vertical:'Вертикальные рейки'});
const names=['Кирпич','Штукатурка','Бетон','Доски','Скальная порода','Сланцевая кровля'];
options('surface',{plain:'Цвета палитры',...Object.fromEntries(assets.slice(0,5).map((a,i)=>[a,names[i]]))});
function photo(key){const file=key+'.jpg';return files[file]||file}
assets.forEach((a,i)=>{
 const item=document.createElement('article');
 item.innerHTML='<button><img alt="" src="'+photo(a+'-Color')+'">'+names[i]+'</button><br><a href="https://ambientcg.com/view?id='+a+'">'+a+' ↗</a>';
 item.querySelector('button').onclick=()=>{$(i===5?'roof':'surface').value=a;swapped=false;build();$('stage').scrollIntoView()};
 $('photos').append(item);
});
const titles='Штукатурка|Кирпич|Сайдинг|Дерево|Камень|Бетон|Металл|Фальцевая кровля|Черепица|Бревно|Доска с планкой|Клинкер|Полуторный кирпич|Длинный кирпич|Узкий сайдинг|Широкий сайдинг|Голландский сайдинг|Узкая доска с планкой|Тёсаный камень|Блок-хаус|Имитация бруса|Профлист|Металлочерепица|Гибкая черепица|Ондулин'.split('|');
Object.entries(kinds).forEach(([k,m],i)=>{
 if(m.title)titles[i]=m.title;
 const fill=m.svg?'url(#hatch-'+k+'-'+m.color.slice(1)+')':m.color;
 $('library').insertAdjacentHTML('beforeend','<article><svg viewBox="0 0 2 1" preserveAspectRatio="xMidYMid meet"><defs>'+m.svg+'</defs><rect width="2" height="1" fill="'+fill+'"/></svg><b>'+titles[i]+'</b><small>'+m.color+' · '+m.grain+'</small>'+(m.size?m.size.map(x=>Math.round(x*1000)).join(' × ')+' мм':'Сплошной цвет')+'</article>');
});

Object.entries(kinds).forEach(([k,m],i)=>{
 const btn=document.createElement('button');
 btn.textContent='На стену';
 btn.onclick=()=>{$('surface').value='svg-'+k;build();stage.scrollIntoView()};
 const card=$('library').children[i];
 if(m.title)card.style.order=-1;
 card.append(document.createElement('br'),btn);
 $('surface').add(new Option('SVG · '+titles[i],'svg-'+k));

});
const groupTitles='Крыши|Слуховые окна|Навесы|Сторона ступеней|Опоры|Ограждения|Настилы|Переплёты|Подоконники|Наличники|Ставни|Козырьки|Двери|Декор стен'.split('|');
Object.values(groups).forEach((a,i)=>$('elements').insertAdjacentHTML('beforeend','<article><b>'+groupTitles[i]+'</b><br>'+a.join(' · ')+'</article>'));

const stage=$('stage'),scene=new T.Scene(),camera=new T.OrthographicCamera(-7,7,5,-5,.1,80);
const renderer=new T.WebGLRenderer({canvas:stage.querySelector('canvas'),antialias:true,alpha:true});
renderer.setPixelRatio(Math.min(2,devicePixelRatio));
renderer.shadowMap.enabled=true;
renderer.shadowMap.type=T.PCFSoftShadowMap;
scene.add(new T.HemisphereLight(0xfffaf0,0xe3edea,1.8));
const sun=new T.DirectionalLight(0xfff3dd,2.1);
sun.position.set(-5,10,7);sun.castShadow=true;
Object.assign(sun.shadow.camera,{left:-10,right:10,bottom:-10,top:10});
sun.shadow.mapSize.set(1024,1024);sun.shadow.normalBias=.018;scene.add(sun);
let angle=.48,swapped=false;
const draw=()=>renderer.render(scene,camera);
function view(){
 const w=stage.clientWidth,h=stage.clientHeight,r=w/h,x=Math.max(7.5,4.6*r);
 Object.assign(camera,{left:-x,right:x,top:x/r,bottom:-x/r});
 camera.position.set(20*Math.sin(angle),9,20*Math.cos(angle));camera.lookAt(0,2.15,0);
 camera.updateProjectionMatrix();renderer.setSize(w,h,false);draw();
}
new ResizeObserver(view).observe(stage);
let start;
stage.onpointerdown=e=>{stage.setPointerCapture(e.pointerId);start=e.clientX};
stage.onpointermove=e=>{if(stage.hasPointerCapture(e.pointerId)){angle-=(e.clientX-start)*.012;start=e.clientX;view()}};
const group=new T.Group(),cube=new T.BoxGeometry(),cache=new Map();
scene.add(group);
function texture(id,channel){
 const key=id+'-'+channel;
 if(!cache.has(key)){
  const tex=new T.TextureLoader().load(photo(key),draw,undefined,()=>{$('tip').textContent='Ошибка загрузки '+id});
  tex.wrapS=tex.wrapT=T.RepeatWrapping;
  if(channel==='Color')tex.colorSpace=T.SRGBColorSpace;
  tex.anisotropy=4;cache.set(key,tex);
 }
 return cache.get(key);
}
function surface(id,color){
 if(!id)return color;
 if(id.startsWith('svg-')){
  const k=id.slice(4),m=kinds[k];
  if(!m.svg)return color;
  const key=id+color;
  if(!cache.has(key)){
   const ink='#'+color.slice(1).match(/../g).map(v=>Math.round(parseInt(v,16)*.65).toString(16).padStart(2,'0')).join('');
   const [w,h]=m.size;
   const def=m.svg.replace(/#[0-9a-f]{6}/ig,v=>v===m.color?color:ink);
   const html='<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 '+w+' '+h+'" preserveAspectRatio="none"><defs>'+def+'</defs><rect width="100%" height="100%" fill="url(#hatch-'+k+'-'+m.color.slice(1)+')"/></svg>';
   const tex=new T.TextureLoader().load('data:image/svg+xml;charset=utf-8,'+encodeURIComponent(html),draw);
   tex.wrapS=tex.wrapT=T.RepeatWrapping;tex.colorSpace=T.SRGBColorSpace;tex.anisotropy=4;
   if(cache.size>=30){const old=[...cache.keys()].find(v=>v.startsWith('svg-'));if(old){cache.get(old).dispose();cache.delete(old)}}
   cache.set(key,tex);
  }
  const material=new T.MeshStandardMaterial({map:cache.get(key),roughness:m.rough});
  material.userData.period=m.size;
  return material;
 }
 const m=new T.MeshStandardMaterial({map:texture(id,'Color'),normalMap:texture(id,'NormalGL'),roughnessMap:texture(id,'Roughness')});
 m.userData.period=id==='Bricks105'?[2.4,1.2]:[2,2];
 return m;
}
function box(x,y,z,w,h,d,c){
 const m=c.isMaterial?c:new T.MeshStandardMaterial({color:c});
 let geo=cube;
 if(m.map){
  geo=cube.clone();
  const uv=geo.attributes.uv,[sx,sy]=m.userData.period;
  for(let i=0;i<uv.count;i++){
   const side=i<8,top=i>=8&&i<16;
   const u=uv.getX(i),v=uv.getY(i);
   if(m.userData.wrap && !top)uv.setXY(i,...wallUV(Math.floor(i/4),u,v,w,h,d,sx,sy));
   else uv.setXY(i,u*(side?d:w)/sx,v*(top?d:h)/sy);
  }
 }
 const mesh=new T.Mesh(geo,m);
 mesh.position.set(x,y,z);if(!m.map)mesh.scale.set(w,h,d);else geo.scale(w,h,d);
 mesh.castShadow=mesh.receiveShadow=true;group.add(mesh);return mesh;
}
function porch(s,p){
 const kind=$('rail').value;
 const post=s.column_style,wood='#956b4c',trim=post==='timber'?wood:p.trim;
 box(0,.19,4,5.5,.38,2.25,{wood,stone:'#938c7c',concrete:'#aeaaa4'}[s.deck_material]);
 box(0,.09,5.4,2,.18,.55,p.plinth);
 box(0,3.02,4,5.8,.18,2.65,p.accent);
 for(const sign of [-1,1]){
  const x=sign*2.52;
  const w=post==='steel'?.09:.18;
  box(x,1.65,4.9,w,2.56,w,trim);
  if(post==='classic'||post==='craftsman'){
   box(x,.71,4.9,.33,.68,.33,post==='classic'?trim:p.plinth);
   box(x,2.85,4.9,.32,.16,.32,trim);
  }
  const mid=sign*1.76;
  box(sign, .86,4.9,.09,.96,.09,trim);
  box(mid,1.31,4.9,1.56,.075,.09,trim);
  if(kind==='glass')box(mid,.84,4.9,1.39,.83,.03,new T.MeshStandardMaterial({color:'#86c8d3',transparent:true,opacity:.43}));
  else if(kind==='cross'){
   for(const a of [-1,1])box(mid,.83,4.9,1.65,.075,.065,trim).rotation.z=a*.52;
  }else for(let i=1;i<=8;i++){
   const u=sign*(1+i*.164);
   box(u,.84,4.9,.045,.9,.045,trim);
   if(kind==='balusters')box(u,.76,4.9,.093,.37,.09,trim);
  }
 }
}
function build(){
 for(const mesh of group.children){if(mesh.geometry!==cube)mesh.geometry.dispose();mesh.material.dispose()}
 group.clear();
 const s=styles[$('style').value],t=s.theme[+$('theme').value],p={...t.colors,door:t.accent_trim};
 if(swapped)[p.roof,p.trim]=[p.trim,p.roof];
 const id=$('surface').value,plain=id==='plain',slate=$('roof').value!=='plain';
 const labels={main:'Стена',roof:'Крыша',trim:'Рамы',plinth:'Цоколь',accent:'Навес',door:'Дверь'};
 $('colors').innerHTML=Object.keys(labels).map(k=>'<i style="background:'+p[k]+'" title="'+labels[k]+' '+p[k]+'"></i>').join('');
 $('swatch').innerHTML=Object.entries(labels).map(([k,l])=>'<span>'+l+' '+p[k]+'</span>').join('');
 $('swap').disabled=slate||p.roof===p.trim;
 $('swap').textContent=swapped?'Вернуть цвета':'Обменять цвета крыши и рам';
 $('info').textContent=('Стена — '+$('surface').selectedOptions[0].text+'. Кровля — '+$('roof').selectedOptions[0].text+'.')+' '+(swapped?'Цвета крыши и рам переставлены.':'');
 box(0,-.08,0,16,.16,14,'#bdc9b0');
 box(0,.2,0,9.12,.4,6.12,p.plinth);
 const finish=surface(plain?null:id,p.main);
 const pattern=kinds[id.slice(4)];
 $('joint').hidden=true;
 if(extended && pattern?.svg){
  finish.userData.wrap=true;
  const period=Math.round(pattern.size[0]*1000), remainder=30000%period;
  const note=remainder?'На последнем углу остаток '+remainder+' мм при шаге '+period+' мм.':'На последнем углу рисунок совпадает.';
  $('joint').hidden=false;
  $('joint').innerHTML='<b>Передний правый угол · по 2 м с каждой стороны</b>'+
   '<svg viewBox="7 0 4 0.75"><rect x="7" width="4" height=".75" fill="url(#hatch-'+id.slice(4)+'-'+pattern.color.slice(1)+')"/>'+
   '<path d="M9 0V.75" stroke="white" stroke-width=".024"/><path d="M9 0V.75" stroke="#142c2b" stroke-width=".01" stroke-dasharray=".03 .02"/></svg>'+
   'Развёртка в базовом цвете. Рисунок продолжается через три угла. Периметр 30 м. '+note;
 }
 box(0,1.99,0,9,3.2,6,finish);
 const roof=surface(slate?assets[5]:null,p.roof);
 for(const sign of [-1,1]){
  box(0,4.12,sign*1.8,9.86,.19,3.86,roof).rotation.x=.34*sign;
  const tri=new T.Shape();tri.moveTo(-3,0);tri.lineTo(3,0);tri.lineTo(0,1.06);
  const gable=new T.Mesh(new T.ShapeGeometry(tri),new T.MeshStandardMaterial({color:p.accent,side:T.DoubleSide}));
  gable.position.set(sign*4.5,3.59,0);gable.rotation.y=Math.PI/2;group.add(gable);
  for(const x of [-3.35,3.35]){
   box(x,1.77,sign*3.03,1.85,1.98,.11,p.trim);
   for(const k of [-1,1])box(x+k*.433,1.77,sign*3.095,.795,1.81,.035,'#4a6977');
  }
  box(sign*4.53,1.85,0,.1,1.7,2.6,p.trim);
  box(sign*4.59,1.85,0,.04,1.53,2.44,'#4a6977');
 }
 box(0,1.54,3.05,1.59,2.34,.16,p.trim);box(0,1.5,3.15,1.39,2.24,.08,p.door);
 box(.48,1.45,3.21,.04,.48,.06,'#d7c49c');
 porch(s,p);view();
}
function chooseStyle(){
 const s=styles[$('style').value];
 $('theme').replaceChildren();s.theme.forEach((t,i)=>$('theme').add(new Option(t.name,i)));
 $('rail').value=s.railing_style;swapped=false;build();
}
$('style').onchange=chooseStyle;
for(const k of ['theme','surface','rail','roof'])$(k).onchange=()=>{if(k!=='rail')swapped=false;build()};
$('swap').onclick=()=>{swapped=!swapped;build()};
$('reset').onclick=()=>{angle=.48;$('style').value='classic';$('surface').value='plain';$('roof').value='plain';chooseStyle()};
if(extended){
 const first=Object.keys(kinds).find(k=>kinds[k].title);
 $('reset').onclick=()=>{
  angle=.48;$('roof').value='plain';$('surface').value='svg-'+first;
  $('style').value='modern';chooseStyle();
 };
 $('tip').textContent='12 новых раскладок · поверни дом';
 $('library').previousElementSibling.prepend('Первые 12 — синтетические варианты D40 с условными размерами. ');
}
$('reset').click();
