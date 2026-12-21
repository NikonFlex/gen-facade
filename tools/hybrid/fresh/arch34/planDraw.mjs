import {basis} from '../synth/decks.mjs';
function line(a,b,width,color='#243c3c'){
 return '<line x1="'+a[0]+'" y1="'+a[1]+'" x2="'+b[0]+'" y2="'+b[1]+'" stroke="'+color+'" stroke-width="'+width+'"/>';
}
function text(x,y,size,label){
 return '<text x="'+x+'" y="'+y+'" font-size="'+size+'">'+label+'</text>';
}
function room({box:[x,y,a,b],name,center:[u,v],use,area}){
 const tint={living:'#e9e1c9',storage:'#efece6',bedroom:'#dceae3',kitchen:'#f3ded0',bath:'#dbe9f0'};
 let body=`<rect x="${x}" y="${y}" width="${a-x}" height="${b-y}" fill="${tint[use]}"/>`;
 if(name==='Лестница'){
  for(let i=0;i<10;i++)body+=line([x+.12,y+1+(b-y-1)*i/10],[a-.12,y+1+(b-y-1)*i/10],.03,'#908b80');
  body+=line([u,y+1],[u,b],.04);
  v=y+.6;
 }
 const size=Math.min(.36,1.58*(a-x-.15)/name.length);
 return body+text(u,v-.03,size,name)+text(u,v+.32,.23,area.toFixed(1).replace('.',',')+' м²');
}
function inside({a,b,doors}){
 let out=line(a,b,.12);
 for(const d of doors){
  const at=t=>[a[0]+t,a[1]];
  out+=line(at(d.from),at(d.to),.14,'#faf9f5');
  out+=line(at(d.from),[a[0]+d.from,a[1]+.45],.04);
 }
 return out;
}
function outside(h,w,floor){
 let out=line(w.start,w.end,.2);
 const {point}=basis(w);
 for(const o of w.openings){
  if(1+Math.floor(o.b/h.c.level)!==floor)continue;
  const u=o.u-o.width/2,v=o.u+o.width/2;
  out+=line(point(u,0),point(v,0),.21,'#fff');
  out+=line(point(u,0),point(v,0),.085,o.kind==='window'?'#308399':'#c0511e');
 }
 return out;
}
export function planSvg(plan,h,floor){
 const {width:w,depth:d}=h.c,f=plan.floors[floor-1];
 return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1 -1.35 ${w+2} ${d+2.9}" font-family="sans-serif" text-anchor="middle" fill="#223f3b">
 ${text(w/2,-.55,.42,(floor===1?'Вход ↓':'Со стороны входа')+' · '+w+' м')}
 ${f.rooms.map(room).join('')}${f.partitions.map(inside).join('')}
 ${h.walls.map(v=>outside(h,v,floor)).join('')}
 ${text(w/2,d+.94,.37,'Этаж '+floor+' · глубина '+d+' м · '+h.storeys[floor-1].area.toFixed(1)+' м²')}</svg>`;
}
