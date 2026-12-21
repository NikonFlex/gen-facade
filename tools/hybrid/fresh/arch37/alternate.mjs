import {makePlan as assemble} from '../arch34/plan.mjs';
import {makePlan as baseline} from './rooms.mjs';

// Keep the rear rooms flush with the shoulders of the same outline. The living
// space links the front hall to the passage without crossing a bedroom.
function layout(c,base,seed){
 const {floor}=base,up=floor===2,w=c.width,rooms=[];
 const rear=base.rooms.find(r=>r.box[3]===c.depth);
 const back=rear.box[1],t=back-1.25;
 const a=w/2-1.05,b=w/2+1.05,l=a-1.3;
 function add(name,use,box,front=false){
  if(front&&seed%2===0)box=[w-box[2],box[1],w-box[0],box[3]];
  const [x,y,u,v]=box;
  rooms.push({id:floor+'-'+(rooms.length+1),name,use,box,area:(u-x)*(v-y),center:[(x+u)/2,(y+v)/2]});
 }
 const stairs=c.floors===2?1.8:0;
 if(stairs)add('Лестница','storage',[0,0,l,stairs],true);
 add(up?'Семейная':'Гостиная','living',[0,stairs,l,t],true);
 add('Холл','storage',[l,0,a,t],true);
 add(up?'Гардеробная':'Прихожая','storage',[a,0,b,t],true);
 add('Санузел','bath',[b,0,b+1.7,t],true);
 add('Спальня','bedroom',[b+1.7,0,w,t],true);
 add('Коридор','storage',[0,t,w,back]);
 add(up?'Спальня':'Кухня',up?'bedroom':'kitchen',rear.box);
 for(const room of base.rooms)if(room!==rear&&room.box[1]===back)add(room.name,room.use,room.box);
 return rooms;
}

export function alternate(input,seed){
 const base=baseline(input,seed);
 const rooms=(c,pts,floor)=>layout(c,base.floors[floor-1],seed);
 const access=(a,b)=>[a,b].some(r=>r.name==='Холл'||r.name==='Коридор');
 const plan=assemble(input,seed,rooms,access);
 return {...plan,alternate:true,scheme:'Боковой холл и кухня в выступе'};
}
