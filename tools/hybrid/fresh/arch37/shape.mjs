import {createHash} from 'node:crypto';
import {slots} from '../arch35/series.mjs';
import {schedule as shift} from '../arch35/schedule.mjs';

export const types=['bar','wing','court','t','bay','annex'];

export function schedule(start,rotation=0,final=false){
 if(!Number.isInteger(rotation)||rotation<0||rotation>=types.length)throw Error('Сдвиг 0…5');
 return shift(slots,start).map(slot=>{
  const k=slot.style-1,outline=types[(k+3*(slot.floors-1)+rotation)%6];
  const plan=types.indexOf(outline)<3?outline:'wing';
  const extra=final?{small:outline==='bar'&&Math.floor(k/6)>=2}:{};
  return {...slot,...extra,outline,plan,alternate:Boolean(Math.floor(k/6)%2)};
 });
}

// Integer counts of 5 cm. Each seed has its own stream, independent of style selection.
function stream(seed){
 const bytes=createHash('sha256').update('plan37/'+seed).digest();
 let offset=0;
 return (lo,hi)=>lo+Math.floor(bytes.readUInt16LE((offset++)*2)*(hi-lo+1)/65536);
}

function projection(name,w,pick){
 const shallow=name==='bay',y=shallow?pick(170,180):pick(104,130);
 const extra=shallow?pick(14,24):name==='t'?pick(70,100):pick(60,80);
 let l,r;
 if(name==='annex'){
  const span=pick(80,100),edge=pick(36,50);
  l=pick(0,1)?edge:w-edge-span;
  r=l+span;
 }else{
  const min=shallow?54:85,max=shallow?60:120;
  l=pick(Math.ceil((w-max)/2),Math.floor((w-min)/2));
  r=w-l;
 }
 const d=y+extra;
 return [[w,y],[r,y],[r,d],[l,d],[l,y],[0,y]];
}

function rear(name,w,pick){
 if(name==='bar'){
  const d=pick(180,260);
  return [[w,d],[0,d]];
 }
 if(name==='wing'||name==='court'){
  const y=pick(102,130),d=y+pick(70,100);
  if(name==='wing'){
   const x=pick(80,140);
   return [[w,y],[x,y],[x,d],[0,d]];
  }
  const l=pick(70,100),r=w-pick(70,100);
  return [[w,d],[r,d],[r,y],[l,y],[l,d],[0,d]];
 }
 return projection(name,w,pick);
}

export function dimensions(name,seed,small=false){
 if(small){
  if(name!=='bar')throw Error('Компактная схема требует прямоугольника');
  const pick=stream(seed);
  return {width:pick(140,160)/20,depth:pick(140,160)/20,points:[[0,0],[1,0],[1,1],[0,1]]};
 }
 if(!types.includes(name))throw Error('Неизвестный тип плана');
 const pick=stream(seed),w=name==='bar'?pick(180,270):pick(240,['wing','court'].includes(name)?320:300);
 const pts=[[0,0],[w,0],...rear(name,w,pick)];
 const d=Math.max(...pts.map(p=>p[1]));
 return {width:w/20,depth:d/20,points:pts.map(([x,y])=>[x/w,y/d])};
}

// Studio order starts with the entire street edge, then the right side.
export function classify(pts){
 if(pts.length===4)return 'bar';
 if(pts.length===6)return 'wing';
 if(pts.length!==8)throw Error('Неверное число вершин');
 if(pts[2][1]>pts[4][1])return 'court';
 if(pts[4][1]-pts[2][1]<2)return 'bay';
 return Math.abs(pts[3][0]+pts[5][0]-pts[1][0])<1e-7?'t':'annex';
}
