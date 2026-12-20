// Геометрия листа и 3D из одного набора контуров. Длина в метрах.
import {span,extent,th} from './workshop.mjs';
export const sides={S:'Юг',E:'Восток',N:'Север',W:'Запад'};
export const palettes={
 chalk:{wall:'#f7f0dd',roof:'#485965',shutter:'#416963',door:'#a35535',wood:'#663d2c'},
 ochre:{wall:'#eab77a',roof:'#594444',shutter:'#535b56',door:'#743e2f',wood:'#633b2a'},
 pine:{wall:'#68807a',roof:'#373f4a',shutter:'#9f5139',door:'#b56340',wood:'#64382e'}
};
export function palette(key){
 return {...palettes[key],border:'#344650',glass:'#8fb9cb',frame:'#fffdf3',trim:'#fcf7e9',active:'#f5aa36',adjusted:'#b45536'};
}

export function world({width:w,depth:d},side,[x,z],inset=0){
 return {S:[x,inset,z],E:[w-inset,x,z],N:[w-x,d-inset,z],W:[inset,d-x,z]}[side];
}
function roofs({width:w,depth:d,eave:e,ridge:r,hip,rotate}){
 const a=[0,0,e],b=[w,0,e],c=[w,d,e],f=[0,d,e];
 if(!hip&&rotate)return [[f,a,[w/2,0,r],[w/2,d,r]],[b,c,[w/2,d,r],[w/2,0,r]]];
 if(!hip)return [[a,b,[w,d/2,r],[0,d/2,r]],[c,f,[0,d/2,r],[w,d/2,r]]];
 const k=Math.min(d,w)/2,u=[k,k,r],v=[w-k,d-k,r];
 if(w===d)return [[a,b,u],[b,c,u],[c,f,u],[f,a,u]];
 if(w>d)return [[a,b,v,u],[b,c,v],[c,f,u,v],[f,a,u]];
 return [[a,b,u],[b,c,v,u],[c,f,v],[f,a,u,v]];
}
function rect(parts,kind,coords,layer){
 const [x,y,a,b]=coords;
 if(a-x>1e-8&&b-y>1e-8)parts.push({kind,points:[[x,y],[a,y],[a,b],[x,b]],layer});
}
function panel(parts,region,box,key){
 const [a,b]=span(box),[z,t]=region;
 const frame=Math.min(.066,box.width/6,(t-z)/6),isDoor=!!box.role;
 const solid=box.role==='door',n=Math.max(1,Math.round(box.width/.85));
 rect(parts,'frame',[a,z,b,t],[.011,.036]);
 rect(parts,solid?'door':'glass',[a+frame,z+frame,b-frame,t-frame],[.009,.011]);
 if(solid){
  rect(parts,'wood',[b-.16,z+.84,b-.13,z+1.24],[0,.009]);
 }else{
  for(let i=1;i<n;i++){
   const h=a+i*box.width/n;
   rect(parts,'frame',[h-.023,z+frame,h+.023,t-frame],[.002,.009]);
  }
  if(isDoor)rect(parts,'frame',[a,z+.15,b,z+.2],[.003,.009]);
 }
 for(const p of parts.slice(key))p.id=box.id||null;
}
function dressing(parts,box,z,offset){
 if(!box.trim||box.trim==='bare')return;
 const [a,b]=span(box),[c,d]=span(extent(box,'flat'));
 const [s,t]=z;
 const rim=[-.042,0];
 for(const values of [[c,s,a,t],[b,s,d,t],[c,s-.08,d,s],[c,t,d,t+.08]]){
  rect(parts,'trim',values,rim);
 }
 if(box.trim==='wide'){
  const [lo,hi]=span(extent(box,'wide'));
  for(const [x,y] of [[lo,c],[d,hi]]){
   rect(parts,'shutter',[x,s,y,t],[-.038,-.005]);
   for(const line of [s+.18*(t-s),t-.18*(t-s)]){
    rect(parts,'shutter',[x,line-.02,y,line+.02],[-.055,-.038]);
   }
  }
 }
 for(const p of parts.slice(offset))p.id=box.id;
}
function wallStrip(parts,r,range,bottom){
 const [start,end]=range;
 const height=x=>r.edge+(r.peak-r.edge)*2*Math.min(x,r.length-x)/r.length+r.level*r.pitch;
 const mid=r.length/2;
 const cuts=[start,...(start<mid&&mid<end?[mid]:[]),end];
 for(let i=1;i<cuts.length;i++){
  const a=cuts[i-1],b=cuts[i];
  if(b-a<1e-8)continue;
  const left=height(a),right=height(b);
  if(Math.min(left,right)<bottom-1e-8)throw Error('Выход за кровлю');
  if(Math.max(left,right)-bottom<1e-8)continue;
  const points=[[a,bottom],[b,bottom]];
  if(right>bottom+1e-8)points.push([b,right]);
  if(left>bottom+1e-8)points.push([a,left]);
  parts.push({kind:'wall',points,layer:[0,th]});
 }
}
function surface(r){
 const z=r.level*r.pitch,parts=[];
 const gaps=[...r.windows,...r.doors].sort((a,b)=>a.offset-b.offset);
 let pos=0;
 for(const gap of gaps){
  const [a,b]=span(gap),low=z+gap.low,high=z+gap.high;
  if(a<th-1e-8||b>r.length-th+1e-8)throw Error('Разрыв пересёк торец стены');
  wallStrip(parts,r,[pos,a],z);
  rect(parts,'wall',[a,z,b,low],[0,th]);
  wallStrip(parts,r,[a,b],high);
  panel(parts,[low,high],gap,parts.length);
  dressing(parts,gap,[low,high],parts.length);
  pos=b;
 }
 wallStrip(parts,r,[pos,r.length],z);
 return {...r,parts,gaps,z};
}
export function geometry(state,hip){
 const faces=state.rows.map(surface);
 const get=side=>faces.find(f=>f.side===side);
 const width=get('S').length,depth=get('E').length;
 const eave=Math.max(...faces.map(f=>f.z+f.edge));
 const ridge=hip?eave+hip:Math.max(...faces.map(f=>f.z+f.peak));
 const upper=faces.filter(f=>f.level===faces.length/4-1);
 const rotate=upper.find(f=>f.side==='S').peak>upper[0].edge;
 for(const f of upper){
  const front=(rotate?'SN':'EW').includes(f.side);
  const target=front&&!hip?ridge:eave;
  if(Math.abs(f.z+f.edge-eave)>1e-8||Math.abs(f.z+f.peak-target)>1e-8)throw Error('Несогласованный силуэт крыши');
 }
 if(faces.some(f=>!upper.includes(f)&&(f.peak!==f.pitch||f.edge!==f.pitch)))throw Error('Несогласованный этаж');
 const model={width,depth,eave,ridge,hip,faces,rotate};
 return {...model,roof:roofs(model)};
}
export function skin(front,back){
 const vertices=[];
 for(let i=1;i<front.length-1;i++){
  vertices.push(front[0],front[i],front[i+1],back[0],back[i+1],back[i]);
 }
 for(let i=0;i<front.length;i++){
  const j=(i+1)%front.length;
  vertices.push(front[i],back[i],back[j],front[i],back[j],front[j]);
 }
 return vertices;
}
export function solid(model,row,p){
 function at(inset){
  return p.points.map(([x,z])=>{
   // Встречные скосы стыкуют внутренние грани стен без двойного объёма.
   const corner=x===0?1:x===row.length?-1:0;
   const shift=p.kind==='wall'?corner*inset:0;
   return world(model,row.side,[x+shift,z],inset);
  });
 }
 return skin(...p.layer.map(at));
}
