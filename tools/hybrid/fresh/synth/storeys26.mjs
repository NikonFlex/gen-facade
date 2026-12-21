import {requireRule as check} from './rules.mjs';
import {signedArea} from './wings.mjs';

const eps=1e-8;
export function upperPlan(c,validate){
 const pts=c.upper;
 check(c.floors===2,'Отдельный верх требует двух этажей');
 check(Array.isArray(pts)&&pts.length>=3&&pts.length<=64,'Верхний план требует 3–64 вершины');
 for(const p of pts)check(Array.isArray(p)&&p.length===2&&p.every(Number.isFinite)&&
  Math.abs(p[0])<=48&&Math.abs(p[1])<=36,'Координаты верхнего плана в метрах');
 validate(pts);
 check(signedArea(pts)>eps,'Нужен положительный обход верхнего плана');
 check(!c.gableForm&&!c.ridgeLock&&!c.roofView&&!c.decor,'Для разных этажей нужна обычная крыша без декора и привязок');
 check([c.decks,c.screens,c.wings,c.bands].every(Array.isArray),'Проверьте массивы пристроек и отделки');
 check(['none','terrace'].includes(c.deck)&&!c.decks.length&&!c.screens.length,'Оставьте вход или террасу первого этажа');
 check(c.wings.every(z=>z?.roof==='flat'),'Для разных этажей нужна плоская крыша крыла');
 check(c.finish==='plain'&&!c.bands.length,'Для разных этажей нужна сплошная отделка');
 const xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1]),x=Math.min(...xs),y=Math.min(...ys);
 return {pts,x,y,width:Math.max(...xs)-x,depth:Math.max(...ys)-y};
}
export function upperPlanes(plan,c,eaves,roofPlanes){
 const {pts,x,y,width,depth}=plan;
 const local=pts.map(([u,v])=>[u-x,v-y]);
 return roofPlanes(local,{...c,width,depth},eaves).map(([a,b,d])=>[a,b,d-a*x-b*y]);
}

// Between consecutive vertices and edge crossings the vertical ordering is constant.
// Sweeping those strips gives disjoint trapezoids even for concave plans.
function edges(pts,mask){
 return pts.flatMap(([x,y],i)=>{
  const [u,v]=pts[(i+1)%pts.length];
  if(x===u)return [];
  const slope=(v-y)/(u-x);
  return [{mask,left:Math.min(x,u),right:Math.max(x,u),slope,at:t=>y+slope*(t-x)}];
 });
}
function cuts(lower,upper){
 const xs=new Set([...lower,...upper].flatMap(e=>[e.left,e.right]));
 for(const a of lower)for(const b of upper){
  const l=Math.max(a.left,b.left),r=Math.min(a.right,b.right);
  if(l>=r||a.slope===b.slope)continue;
  const x=l+(b.at(l)-a.at(l))/(a.slope-b.slope);
  if(x>l&&x<r)xs.add(x);
 }
 return [...xs].sort((a,b)=>a-b);
}
function strip(result,edges,l,r){
 const mid=(l+r)/2;
 const active=edges.filter(e=>e.left<mid&&e.right>mid).sort((a,b)=>a.at(mid)-b.at(mid));
 let mask=0;
 for(let i=1;i<active.length;i++){
  const a=active[i-1],b=active[i];
  mask^=a.mask;
  if(mask!==1&&mask!==2)continue;
  const pts=[[l,a.at(l)],[r,a.at(r)],[r,b.at(r)],[l,b.at(l)]];
  const area=signedArea(pts);
  if(area<=1e-12)continue;
  result[mask===1?'step':'overhang']+=area;
  for(const tri of [[0,1,2],[0,2,3]]){
   const face=tri.map(i=>pts[i]);
   if(signedArea(face)>1e-12)result.triangles.push(mask===1?face:face.reverse());
  }
 }
}
export function joinStoreys(h){
 const [a,b]=h.storeys;
 b.pts=h.c.upper.map(p=>[...p]);
 b.area=signedArea(b.pts);
 const lower=edges(a.pts,1),upper=edges(b.pts,2),xs=cuts(lower,upper);
 const all=[...lower,...upper],result={step:0,overhang:0,triangles:[]};
 for(let i=1;i<xs.length;i++)strip(result,all,xs[i-1],xs[i]);
 result.overlap=a.area-result.step;
 check(result.overlap>eps&&Math.abs(result.overlap+result.overhang-b.area)<eps,'Этажам нужна общая площадь');
 h.interface26=result;
 const e=h.extent;
 for(const [x,y] of b.pts){
  e.left=Math.min(e.left,x);e.right=Math.max(e.right,x);
  e.depth=Math.max(e.depth,y);e.front=Math.min(e.front??0,y);
 }
 e.width=e.right-e.left;
}

function planOpenings(h,floor){
 let marks='';
 for(const w of h.walls){
  const at=u=>w.start.map((x,i)=>x+(w.end[i]-x)*u/w.length);
  for(const o of w.openings){
   if(Math.floor(o.b/h.c.level)+1!==floor)continue;
   const a=at(o.u-o.width/2),b=at(o.u+o.width/2);
   const color=o.kind==='window'?'#0284a8':'#c44c19';
   marks+='<path data-opening26="'+w.index+'" d="M'+a+'L'+b+'" stroke="'+color+'" stroke-width=".22"/>';
  }
 }
 return marks;
}
export function plans26(h){
 const {left,depth,front}=h.extent;
 let content='',y=.5;
 for(const {floor,pts,area} of h.storeys){
  content+='<text x=".5" y="'+y+'" font-size=".32" font-family="sans-serif">План этажа '+floor+' · '+area.toFixed(2)+' м²</text>';
  content+='<g data-plan26="'+floor+'" transform="translate('+(.5-left)+' '+(y+.5+depth)+') scale(1 -1)">';
  content+='<polygon points="'+pts.join(' ')+'" fill="#edf4ef" stroke="#214b43" stroke-width=".12"/>';
  content+=planOpenings(h,floor)+'</g>';
  y+=depth-front+1.5;
 }
 return {content,y};
}
