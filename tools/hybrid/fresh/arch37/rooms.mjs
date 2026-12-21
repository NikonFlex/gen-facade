import {makePlan as assemble} from '../arch34/plan.mjs';

function rear(c,pts){
 if(pts.length!==8)throw Error('План · ожидается контур из восьми вершин');
 const [w,d]=[c.width,c.depth],y=pts[2][1],l=pts[5][0],r=pts[3][0];
 const outline=[[0,0],[w,0],[w,y],[r,y],[r,d],[l,d],[l,y],[0,y]];
 if(!(0<l&&l<r&&r<w&&0<y&&y<d)||
    outline.some(([x,z],i)=>x!==pts[i][0]||z!==pts[i][1]))throw Error('План · неверный контур выступа');
 // A shallow bay extends the living room into the garden. Keep the two shoulders habitable.
 const back=d-y<2?y-2.8:y;
 return {l,r,y,back};
}

function layout(c,pts,floor,seed){
 const {l,r,y,back}=rear(c,pts);
 const rooms=[],w=c.width,up=floor===2,t=back-1.3;
 function add(name,use,box){
  if(seed%2===0&&box[3]<=t)box=[w-box[2],box[1],w-box[0],box[3]];
  const [x,z,u,v]=box;
  rooms.push({id:floor+'-'+(rooms.length+1),name,use,box,center:[(x+u)/2,(z+v)/2],area:(u-x)*(v-z)});
 }
 const a=w/2-1.1,b=w/2+1.1,k=c.floors===2?2:0;
 add(up?'Спальня':'Кухня',up?'bedroom':'kitchen',[0,0,a-1.8,t]);
 add('Санузел','bath',[a-1.8,0,a,t]);
 add(up?'Холл':'Прихожая','storage',[a,0,b,t]);
 if(k)add('Лестница','storage',[b,0,b+k,t]);
 add('Спальня','bedroom',[b+k,0,w,t]);
 add('Коридор','storage',[0,t,w,back]);
 add(up?'Семейная':'Гостиная','living',[l,back,r,c.depth]);
 if(back<y){
  add('Спальня','bedroom',[0,back,l,y]);
  add('Спальня','bedroom',[r,back,w,y]);
 }
 return rooms;
}

export function makePlan(input,seed){
 const plan=assemble(input,seed,layout);
 return {...plan,alternate:false,scheme:'Поперечный коридор и гостиная в выступе'};
}
