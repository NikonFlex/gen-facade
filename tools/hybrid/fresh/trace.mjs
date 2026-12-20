// F26. Размеры чертежа в мм, точки на растре в пикселях. Изображение не сохраняется.
import {capture,restore} from './workshop_file.mjs';
import {base,span,th} from './workshop.mjs';
import {geometry} from './drawing.mjs';
const directions='NESW';
const demo='89848137407feb5c40184618be99bc4a718d646671052f9db11c22960e4081a1';
export const defaults={mode:'given',step:3,width:1.2,rule:'fixed'};
export const traceStorageName='gf783-trace-v1';
function check(ok,msg){
 if(!ok)throw Error(msg);
}
function fields(item,names){
 const keys=names.split(' ');
 check(item&&Object.keys(item).length===keys.length&&keys.every(k=>Object.hasOwn(item,k)),
       'Неверный состав данных');
}
const ints=(v,n)=>Array.isArray(v)&&v.length===n&&v.every(Number.isSafeInteger);
function pixel(t,x,y){
 check(Number.isFinite(x)&&Number.isFinite(y)&&x>=0&&y>=0&&x<=t.pixels[0]&&y<=t.pixels[1],
       'Точка вне изображения');
}
export function calibrate(t){
 const extra=Object.hasOwn(t,'dimensions');
 fields(t,'version image pixels frame size top roof eave rise gaps'+(extra?' dimensions':''));
 check(t.version===1&&typeof t.image==='string'&&/^[a-f0-9]{64}$/.test(t.image),'Нужен отпечаток изображения');
 check(ints(t.pixels,2)&&t.pixels.every(x=>x>0&&x<=16000)&&t.pixels[0]*t.pixels[1]<=32000000,'Размер изображения');
 check(ints(t.size,2)&&t.size.every(x=>x>=3000&&x<=18000),'Размеры плана от 3 до 18 м');
 check(ints(t.frame,4),'Укажите два угла');
 const [l,u,r,b]=t.frame;
 pixel(t,l,u);pixel(t,r,b);
 check(r-l>=100&&b-u>=100,'Нужны верхний левый и нижний правый углы. Минимум 100 пикселей на сторону.');
 const scales=[t.size[0]/(r-l),t.size[1]/(b-u)];
 check(Math.max(...scales)/Math.min(...scales)<=1.05,'Масштабы по осям расходятся более чем на 5 %. Проверьте углы и размеры.');
 check([...directions].includes(t.top),'Неизвестная ориентация');
 check(['hip','horizontal','vertical'].includes(t.roof),'Неизвестная крыша');
 check(ints([t.eave,t.rise],2)&&t.eave>=2400&&t.eave<=5000&&t.rise>=100&&t.rise<=4000,'Карниз 2400–5000 мм, подъём 100–4000 мм');
 check(Array.isArray(t.gaps)&&t.gaps.length<=64,'Не более 64 проёмов');
 if(extra)check(Array.isArray(t.dimensions)&&t.dimensions.length===t.gaps.length&&
  t.dimensions.every(x=>x===null||(Number.isSafeInteger(x)&&x>0)),'Проверьте размеры проёмов в мм');
 return scales;
}
export function sideAt(t,[x,y]){
 pixel(t,x,y);
 const [l,u,r,b]=t.frame;
 const d=[y-u,x-r,y-b,x-l].map(Math.abs);
 const limit=.04*Math.min(b-u,r-l);
 const near=d.map((v,i)=>v<=limit?i:-1).filter(i=>i>=0);
 check(near.length===1,near.length?'Точка в углу. Выберите край вдали от стыка стен.':'Выберите точку на наружной стене.');
 return near[0];
}
export function gapAt(t,gap,dimension=null){
 const scales=calibrate(t);
 check(Array.isArray(gap)&&ints(gap.slice(1),4),'Нужны две точки');
 const [role,x,y,a,b]=gap;
 check(['window','door','glazed_door'].includes(role),'Неизвестный тип проёма');
 const edge=sideAt(t,[x,y]),axis=edge%2;
 check(sideAt(t,[a,b])===edge,'Обе границы должны лежать на одной стене');
 const side=directions[(directions.indexOf(t.top)+edge)%4];
 const along=p=>(p-t.frame[axis])*scales[axis];
 const left=along(axis?y:x),right=along(axis?b:a);
 const center=(left+right)/2;
 const offset=(edge<2?t.size[axis]-center:center)/1000;
 const fromPixels=Math.abs(right-left)/1000;
 const width=dimension===null?fromPixels:dimension/1000;
 check(width>=(role==='window'?.1:.3),'Слишком узкий проём');
 const [lo,hi]=span({offset,width});
 check(lo>=th-1e-8&&hi<=t.size[axis]/1000-th+1e-8,'Проём вышел за край стены');
 return {side,edge,role,width,offset,fromPixels};
}
function wall(t,i,marks){
 const side=directions[(directions.indexOf(t.top)+i)%4];
 const pitch=t.eave/1000,length=t.size[i%2]/1000;
 const front=['vertical','horizontal'][i%2]===t.roof;
 const peak=pitch+(front?t.rise/1000:0);
 const openings=marks.filter(m=>m.edge===i).sort((a,b)=>a.offset-b.offset);
 const windows=[],doors=[];
 let end=0;
 for(const {role,width,offset} of openings){
  const [a,b]=span({width,offset});
  check(a>=end-1e-8,'Проёмы на стене пересекаются');
  end=b;
  if(role==='window')windows.push({width,offset});else doors.push({width,offset,role});
 }
 return {side,length,level:0,pitch,edge:pitch,peak,windows,doors};
}
export function project(t,allowEmpty=false){
 const scales=calibrate(t),marks=t.gaps.map((gap,i)=>gapAt(t,gap,t.dimensions?.[i]));
 check(allowEmpty||marks.some(o=>o.role==='window'),'Для мастерской нужно хотя бы одно окно');
 const rows=[0,1,2,3].map(i=>wall(t,i,marks));
 const known=t.image===demo;
 const info={hip:t.roof==='hip'?t.rise/1000:0,title:'Обмер по плану',
             author:known?'Jiri Lev, architect · обмер Cottage':'Локальный чертёж',
             url:known?'https://lev.au/go/tasmanian-house-3':'trace.html'};
 geometry(base(rows,defaults),info.hip);
 return {info,rows,marks,scales};
}
export async function sum(bytes){
 const hash=await crypto.subtle.digest('SHA-256',bytes);
 return Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,'0')).join('');
}
export async function prepare(trace,options){
 fields(options,'mode step width rule');
 check(options.mode==='given'&&options.step===3&&options.width===1.2,'Для обмера сохраняются все заданные оси');
 const {rows,info}=project(trace);
 const hash=await sum(new TextEncoder().encode(JSON.stringify(Object.fromEntries(Object.keys(trace).sort().map(k=>[k,trace[k]])))));
 const source={key:'trace',options,hash,author:info.author,url:info.url};
 return {rows,info,source,trace};
}
export function encode({rows,source,trace},record){
 return {version:2,trace:structuredClone(trace),project:capture(source,rows,record)};
}
export async function decode(file){
 fields(file,'version trace project');
 check(file.version===2,'Неверная версия');
 const data=await prepare(file.trace,file.project.options);
 const record=restore(data.source,data.rows,file.project);
 return {...data,record};
}
