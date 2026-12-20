// F29. Тела F5 даны в координатах плана на листе. В GLB север по видам вдоль −Z.
export function orient(home,[x,y,z]){
 if(home.id==='lev2')return [x,z,-y];
 if(home.id==='lev3')return [home.roof.depth-y,z,-x];
 throw Error('Нет привязки к сторонам');
}
export function cover(home){
 const {width:w,depth:d,ridge:r,eave:e}=home.roof;
 const a=[0,0,e],b=[w,0,e],c=[w,d,e],f=[0,d,e],u=[d/2,d/2,r],v=[w-d/2,d/2,r];
 return [[a,b,v,u],[b,c,v],[c,f,u,v],[f,a,u]].map(face=>face.map(p=>orient(home,p)));
}
function pane(draw,l,r,b,t,split,kind){
 const k=52;
 draw('frame',l,l+k,b,t);draw('frame',r-k,r,b,t);
 draw('frame',l+k,r-k,b,b+k);draw('frame',l+k,r-k,t-k,t);
 if(!split)return draw(kind,l+k,r-k,b+k,t-k);
 const mid=(t+b)/2;
 draw('frame',l+k,r-k,mid-22,mid+22);
 draw(kind,l+k,r-k,b+k,mid-22);draw(kind,l+k,r-k,mid+22,t-k);
}
function door(o,draw,a,b,z,t){
 const [width,height]=o.leaf,L=-width/2,R=width/2,meet=z+height;
 draw('jamb',a,L,z,meet);draw('jamb',R,b,z,meet);
 if(o.kind==='glazed_door'){
  pane(draw,L,0,z,meet,false,'glass');pane(draw,0,R,z,meet,false,'glass');
 }else draw('leaf',L,R,z,meet);
 pane(draw,a,b,meet,t,false,'transom');
}
export function infill(o){
 const shapes=[],[width,height]=o.unit,z=o.sill??o.assumed_sill;
 if(!Number.isFinite(z)||width>o.width)throw Error('Размер блока или порог');
 const draw=(kind,l,r,bottom,top)=>{
  if(!(l<r&&bottom<top))throw Error('Вырожденная деталь');
  shapes.push({kind,l,r,bottom,top,w:r-l,h:top-bottom});
 };
 const a=-width/2,b=width/2;
 if(o.kind==='window')pane(draw,a,b,z,z+height,width===900,'glass');
 else door(o,draw,a,b,z,z+height);
 return shapes;
}
export function panel(home,o,p){
 const {width:w,depth:d}=home.roof;
 const [W,D]=home.id==='lev3'?[d,w]:[w,d];
 const x=(o.offset+(p.l+p.r)/2)/1000,y=(p.top+p.bottom)/2000;
 const t=({glass:.012,transom:.012,leaf:.044})[p.kind]||.065;
 const c=.045,span=p.w/1000,h=p.h/1000;
 return {
  S:[[x,y,-c],[span,h,t]],E:[[W-c,y,-x],[t,h,span]],
  N:[[W-x,y,c-D],[span,h,t]],W:[[c,y,x-D],[t,h,span]]
 }[o.side];
}
