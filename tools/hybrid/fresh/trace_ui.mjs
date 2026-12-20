import {project,sideAt,sum,traceStorageName} from './trace.mjs';
import {sides} from './drawing.mjs';
const $=id=>document.getElementById(id);
const fmt=x=>x.toLocaleString('ru-RU',{maximumFractionDigits:1});
const kinds={window:'Окно',door:'Дверь',glazed_door:'Стеклянная дверь'};
let draft,focus=-1,first,mode='window',zoom=1,url,sourceId=0;
const undo=[];
function warn(msg=''){
 $('error').textContent=msg;$('error').hidden=!msg;
}
function readFields(){
 return {size:[$('across').valueAsNumber,$('down').valueAsNumber],top:$('top').value,
  roof:$('roof').value,eave:$('eave').valueAsNumber,rise:$('rise').valueAsNumber};
}
function sync(){
 const [x,y]=draft.size;
 $('across').value=x;$('down').value=y;
 for(const id of ['top','eave','rise','roof'])$(id).value=draft[id];
}
function instructions(){
 const text=!draft.frame?(first?'Теперь нижний правый угол.':'Укажите верхний левый угол наружных стен, затем нижний правый.'):
 (first?'Укажите второй край проёма на этой же стене.':'Для нового проёма выберите его тип и укажите оба края на плане.');
 $('instructions').textContent=text;
 $('build').disabled=!draft.gaps.some(g=>g[0]==='window');
 $('save').disabled=!draft.frame;
 $('undo').disabled=!first&&!undo.length;
}
function overlay(){
 const [w,h]=draft.pixels;
 const board=$('ink'),scale=w/Math.max(1,$('board').clientWidth);
 board.setAttribute('viewBox',`0 0 ${w} ${h}`);
 const ink=[];
 const dot=(x,y)=>`<circle cx="${x}" cy="${y}" r="${scale*4}" fill="#f35d32" stroke="#fff" stroke-width="${scale*1.5}"/>`;
 if(draft.frame){
  const [a,b,c,d]=draft.frame;
  ink.push(`<rect x="${a}" y="${b}" width="${c-a}" height="${d-b}" fill="none" stroke="#216a76" stroke-dasharray="${scale*5}" stroke-width="${scale*1.8}"/>`);
  draft.gaps.forEach(([kind,x,y,u,v],i)=>{
   const color=i===focus?'#ee5020':kind==='window'?'#007873':'#994819';
   ink.push(`<path d="M${x} ${y}L${u} ${v}" stroke="${color}" opacity=".72" stroke-width="${scale*8}"/>`);
   const cx=(x+u)/2,cy=(y+v)/2;
   ink.push(`<circle cx="${cx}" cy="${cy}" r="${scale*9}" fill="${color}"/>
   <text x="${cx}" y="${cy+scale*4}" fill="white" text-anchor="middle" font-size="${scale*11}">${i+1}</text>`);
   if(i===focus)ink.push(dot(x,y),dot(u,v));
  });
 }
 if(first)ink.push(dot(...first));
 board.innerHTML=ink.join('');
}
function update(change,active=-1){
 warn();
 const next=structuredClone(draft);
 try{
  change(next);
  if(next.frame)project(next,true);
  undo.push(draft);
  if(undo.length>150)undo.shift();
  draft=next;focus=active;first=null;
  render();
 }catch(e){warn(e.message);sync();render()}
}
function entry(mark,i){
 const item=document.createElement('div'),changed=draft.dimensions?.[i]!=null;
 item.className='entry'+(i===focus?' active':'');
 const pick=document.createElement('button');
 pick.innerHTML=`<b>${i+1} · ${sides[mark.side]} · ${kinds[mark.role]}</b><br>Ось ${fmt(mark.offset*1000)} мм`;
 pick.onclick=()=>{focus=i;render();center(i)};
 const width=document.createElement('input');
 width.type='number';width.min=100;width.max=18000;width.step=1;
 width.setAttribute('aria-label','Ширина проёма '+(i+1)+' в мм');
 width.placeholder=Math.round(mark.fromPixels*1000);
 width.title='По растру '+fmt(mark.fromPixels*1000)+' мм';
 if(changed){width.value=draft.dimensions[i];width.className='override'}
 width.onchange=()=>update(t=>{
  t.dimensions??=t.gaps.map(()=>null);
  t.dimensions[i]=width.value?width.valueAsNumber:null;
 },i);
 const remove=document.createElement('button');
 remove.textContent='×';remove.setAttribute('aria-label','Удалить '+(i+1));
 remove.onclick=()=>update(t=>{t.gaps.splice(i,1);t.dimensions?.splice(i,1)});
 item.append(pick,width,remove);
 return item;
}
function render(){
 sync();overlay();instructions();
 const info=draft.frame?project(draft,true):null;
 $('density').textContent=info?'1 пиксель ≈ '+info.scales.map(fmt).join(' × ')+' мм':'Проверьте размеры и ориентацию';
 $('count').textContent='Проёмы · '+draft.gaps.length;
 $('marks').replaceChildren(...(info?.marks||[]).map(entry));
 if(focus>=0){
  const p=document.createElement('p');
  p.textContent='Ширина по растру · '+fmt(info.marks[focus].fromPixels*1000)+' мм';
  $('marks').children[focus].after(p);
 }
}
function click(e){
 const rect=$('board').getBoundingClientRect();
 const [w,h]=draft.pixels;
 const p=[Math.round((e.clientX-rect.x)/rect.width*w),Math.round((e.clientY-rect.y)/rect.height*h)];
 warn();
 if(!first){
  if(draft.frame)sideAt(draft,p);
  first=p;overlay();instructions();return;
 }
 update(t=>{
  if(!t.frame)t.frame=[...first,...p];
  else{t.gaps.push([mode,...first,...p]);t.dimensions?.push(null)}
 },draft.frame?draft.gaps.length:-1);
}
function center(i){
 const [,x,y,u,v]=draft.gaps[i],box=$('viewport'),board=$('board');
 box.scrollLeft=board.clientWidth*(x+u)/2/draft.pixels[0]-box.clientWidth/2;
 box.scrollTop=board.clientHeight*(y+v)/2/draft.pixels[1]-box.clientHeight/2;
}
function resize(amount){
 const box=$('viewport');
 const x=(box.scrollLeft+box.clientWidth/2)/box.scrollWidth,y=(box.scrollTop+box.clientHeight/2)/box.scrollHeight;
 zoom=Math.max(1,Math.min(5,amount));
 $('board').style.width=100*zoom+'%';$('fit').textContent=Math.round(100*zoom)+' %';
 box.scrollLeft=x*box.scrollWidth-box.clientWidth/2;
 box.scrollTop=y*box.scrollHeight-box.clientHeight/2;
 overlay();
}
async function load(file){
 const id=++sourceId;
 const image=file||await(await fetch('trace.png')).blob();
 if(!['image/png','image/jpeg'].includes(image.type)||image.size>12000000)throw Error('Нужен PNG или JPEG до 12 МБ');
 const hash=await sum(await image.arrayBuffer());
 const sample=await(await fetch('cottage-trace.json')).json();
 const demo=hash===sample.image;
 const src=URL.createObjectURL(image);
 try{
  const probe=new Image();probe.src=src;await probe.decode();
  if(id!==sourceId){URL.revokeObjectURL(src);return}
  const pixels=[probe.naturalWidth,probe.naturalHeight];
  if(Math.max(...pixels)>16000||pixels[0]*pixels[1]>32000000)throw Error('Изображение крупнее 32 Мп или 16000 пикселей по стороне');
  if(demo)project(sample);
  draft=demo?sample:{version:1,image:hash,pixels,top:'N',gaps:[],frame:null,
   size:[10000,6000],roof:'hip',eave:3000,rise:2000};
  $('image').src=src;
  $('board').style.aspectRatio=pixels.join('/');
  if(url)URL.revokeObjectURL(url);
  url=src;
 }catch(e){URL.revokeObjectURL(src);throw e}
 $('origin').innerHTML=demo?'<a href="https://lev.au/go/tasmanian-house-3">Tasmanian Cottage · Jiri Lev, architect</a> · Фрагмент листа 03, WIP. Запад сверху. Первый обмер по растру. За точными размерами обращайтесь к размерным цепочкам.':'Ваш рисунок · проверьте условные размеры в форме и выберите нужную сторону сверху.';
 undo.length=0;focus=-1;first=null;
 resize(1);$('viewport').scrollTo(0,0);warn();render();
}
function useFile(id,handler){
 $(id).onchange=async e=>{
  const file=e.target.files[0];e.target.value='';
  if(file)try{await handler(file)}catch(err){warn(err.message)}
 };
}
function actions(){
 $('sample').onclick=()=>load().catch(e=>warn(e.message));
 $('open').onclick=()=>$('upload').click();
 useFile('upload',load);
 $('board').onclick=e=>{try{click(e)}catch(err){warn(err.message)}};
 $('kinds').onclick=e=>{
  if(!Object.hasOwn(kinds,e.target.value))return;
  mode=e.target.value;
  for(const b of $('kinds').children)b.setAttribute('aria-pressed',String(b.value===mode));
  first=null;instructions();overlay();
 };
 $('fields').onchange=()=>update(t=>Object.assign(t,readFields()));
 $('undo').onclick=()=>{
  if(first)first=null;else if(undo.length)draft=undo.pop();
  focus=-1;warn();render();
 };
 $('clear').onclick=()=>update(t=>{t.frame=null;t.gaps=[];delete t.dimensions});
 $('more').onclick=()=>resize(zoom+.5);$('less').onclick=()=>resize(zoom-.5);
 $('fit').onclick=()=>resize(1);
 new ResizeObserver(overlay).observe($('board'));
}
function files(){
 $('build').onclick=()=>{
  try{
   project(draft);
   sessionStorage.setItem(traceStorageName,JSON.stringify(draft));
   location.assign('workshop.html?house=trace');
  }catch(e){warn(e.message)}
 };
 $('save').onclick=()=>{
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([JSON.stringify(draft,null,2)],{type:'application/json'}));
  link.download='trace.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),10000);
 };
 $('import').onclick=()=>$('json').click();
 useFile('json',async file=>{
  if(file.size>300000)throw Error('Слишком большой файл');
  const data=JSON.parse(await file.text());
  const t=data.version===2?data.trace:data;
  if(t.image!==draft.image||String(t.pixels)!==String(draft.pixels))throw Error('Выберите исходный рисунок этого обмера');
  project(t,true);
  undo.push(draft);draft=t;focus=-1;first=null;warn();render();
 });
}
try{await load();actions();files()}catch(e){warn(e.message)}
