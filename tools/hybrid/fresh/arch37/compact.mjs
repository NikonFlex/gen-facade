import {makePlan} from '../arch34/plan.mjs';
import library from '../synth/library.json' with {type:'json'};

function rooms(c,_pts,floor,seed){
 const {width:w,depth:d,floors}=c,up=floor===2,list=[];
 function add(name,use,x,y,a,b,hub=false){
  if(seed%2)[x,a]=[w-a,w-x];
  list.push({id:floor+'-'+(list.length+1),name,use,box:[x,y,a,b],hub,
   center:[(x+a)/2,(y+b)/2],area:(a-x)*(b-y)});
 }
 // The hall shares 1.25 m with each rear room, enough for two separate doors.
 const mid=w/2,l=mid-1.25,r=mid+1.25;
 const rear=floors===2?4+(d-7)/2:d/2;
 add(up?'Холл':'Прихожая','storage',l,0,r,rear,true);
 if(floors===2){
  add('Лестница','storage',r,0,w,rear);
  add('Санузел','bath',0,rear-1.5,l,rear);
  add(up?'Кабинет':'Кухня',up?'living':'kitchen',0,0,l,rear-1.5);
 }else{
  add('Санузел','bath',r,0,w,rear);
  add('Кухня','kitchen',0,0,l,rear);
 }
 add(up?'Семейная':'Гостиная','living',0,rear,mid,d);
 add('Спальня','bedroom',mid,rear,w,d);
 return list;
}

export function compact(input,seed){
 const {plan,floors,width,depth,entryAt=.5,deck='none',decks}=input;
 const onGrid=x=>x>=7&&x<=8&&Math.abs(20*x-Math.round(20*x))<1e-7;
 if(plan!=='bar'||![1,2].includes(floors)||![width,depth].every(onGrid)||
    entryAt!==.5||deck!=='none'||decks?.length)throw Error('План · условия компактного дома');
 if(input.points&&JSON.stringify(input.points)!==JSON.stringify(library.plans.bar.points)){
  throw Error('План · нужен прямоугольник');
 }
 const layout=makePlan(input,seed,rooms);
 return {...layout,alternate:false,scheme:'Компактный дом с центральной прихожей'};
}
