import * as previous from '../arch34/plan.mjs';
export {planSvg} from '../arch34/plan.mjs';

function roomBuilder(floor){
 const rooms=[];
 function add(name,use,box){
  const [x,y,a,b]=box;
  rooms.push({id:floor+'-'+(rooms.length+1),name,use,box,center:[(x+a)/2,(y+b)/2],area:(a-x)*(b-y)});
 }
 return {rooms,add};
}

// The living room keeps the left rear wall for a door to the terrace.
function garden(c,_pts,floor,seed){
 const {rooms,add}=roomBuilder(floor),w=c.width,d=c.depth,up=floor===2;
 const a=w/2-1.4,b=w/2+1.4,y=d*(.59+.02*(seed%3));
 if(!up)add('Прихожая','storage',[a,0,b,2]);
 add('Холл','storage',[a,up?0:2,b,y]);
 add('Спальня','bedroom',[0,0,a,y-2.1]);
 add('Санузел','bath',[0,y-2.1,a,y]);
 if(c.floors===2)add('Лестница','storage',[b,0,w,2]);
 add('Спальня','bedroom',[b,c.floors===2?2:0,w,y]);
 add(up?'Семейная':'Гостиная','living',[0,y,w/2,d]);
 add(up?'Спальня':'Кухня',up?'bedroom':'kitchen',[w/2,y,w,d]);
 return rooms;
}

// Stop the corridor before the left wall. The free strip joins kitchen and living room.
function elbow(c,pts,floor,seed){
 const {rooms,add}=roomBuilder(floor),w=c.width,d=c.depth,up=floor===2;
 const [left,y]=pts[c.plan==='wing'?3:5];
 const a=w/2-1.1,b=w/2+1.1,k=c.floors===2?2:0,t=y-1.35;
 const end=Math.min(left-1.35,a-1.9)-.05*(seed%3);
 add(up?'Спальня':'Кухня',up?'bedroom':'kitchen',[0,0,end,y]);
 add('Санузел','bath',[end,0,a,t]);
 add(up?'Гардеробная':'Прихожая','storage',[a,0,b,t]);
 if(k)add('Лестница','storage',[b,0,b+k,t]);
 add('Спальня','bedroom',[b+k,0,w,t]);
 add('Коридор','storage',[end,t,w,y]);
 add(up?'Семейная':'Гостиная','living',[0,y,left,d]);
 if(c.plan==='court')add('Спальня','bedroom',[pts[3][0],y,w,d]);
 return rooms;
}

function passage(rect,a,b){
 const names=[a.name,b.name];
 return names.includes('Холл')||names.includes('Коридор')||
  (rect&&names.includes('Прихожая')&&names.includes('Лестница'))||
  (names.includes('Кухня')&&names.includes('Гостиная'));
}

export function makePlan(input,seed,alternate=true){
 const rect=input.plan==='bar';
 if(!alternate)return {...previous.makePlan(input,seed),alternate,scheme:rect?'Продольный холл':'Поперечный коридор'};
 const plan=previous.makePlan(input,seed,rect?garden:elbow,passage.bind(null,rect));
 return {...plan,alternate,scheme:rect?'Кухня у сада и тамбур':'Кухня у поворота крыла'};
}

export function checkPlan(plan,h){
 previous.checkPlan(plan,h,plan.alternate?passage.bind(null,h.c.plan==='bar'):undefined);
 for(const w of h.walls)for(const o of w.openings){
  if(o.kind!=='exit')continue;
  const zone=plan.zones.find(z=>z.wall===w.index&&z.floor===1&&o.u>z.from&&o.u<z.to);
  if(zone?.use!=='living'||o.b>=h.c.level)throw Error('План · выход вне гостиной');
 }
}
