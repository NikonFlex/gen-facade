import {homes} from './volumes.mjs';
import {series} from './d36_rows.mjs';
import {variants} from './d36.mjs';
import {studio,cameraView} from './d36_camera.mjs';

const canvas=document.createElement('canvas'),probe=document.createElement('canvas');
const camera=studio(canvas),ctx=probe.getContext('2d',{willReadFrequently:true});
const turns=Math.PI/180;
function difference(a,b){
 let low=0,mid=0,high=0;
 for(let i=0;i<a.length;i+=4){
  const max=Math.max(Math.abs(a[i]-b[i]),Math.abs(a[i+1]-b[i+1]),Math.abs(a[i+2]-b[i+2]));
  if(max>=8)low++;
  if(max>=24)mid++;
  if(max>=48)high++;
 }
 return [low,mid,high];
}
function sample([id,white,w,d,rowsOnly],angles,save){
 const home=homes[id-1],buffers=angles.map(()=>({})),images={};
 probe.width=w;probe.height=d;
 for(const [key,h] of Object.entries(rowsOnly?series(home):variants(home))){
  camera.set(h,white,angles[0][1]===7&&angles[0][0]==='standard');
  angles.forEach(([kind,az,el],index)=>{
   const view=kind==='standard'?cameraView(home,az):[az*turns,el*turns];
   camera.draw(view,w,d);
   ctx.drawImage(canvas,0,0);
   buffers[index][key]=ctx.getImageData(0,0,w,d).data;
   if(save)images[[id,key,Number(white),az].join('-')]=probe.toDataURL('image/webp',.94).split(',')[1];
  });
 }
 const rows=buffers.flatMap((buf,i)=>compare(buf,[id,Number(white),w,d,...angles[i]]));
 return {rows,images};
}
function compare(buf,params){
 const keys=Object.keys(buf),out=[];
 for(const [i,left] of keys.entries())for(const right of keys.slice(i+1)){
  out.push([...params,left,right,...difference(buf[left],buf[right])]);
 }
 return out;
}
window.sample=sample;
