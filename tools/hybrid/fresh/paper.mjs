// Лист в метрах модели, масштаб 1:100. Все SVG самодостаточны.
import {palette,world,sides} from './drawing.mjs';
import {span} from './workshop.mjs';
const ink='#263c42',subtle='#678184';
const num=n=>Math.round(n*1e6)/1e6;
const esc=s=>s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const points=arr=>arr.map(p=>p.map(num).join(',')).join(' ');
const group=(x,y,s)=>`<g transform="translate(${x} ${y})">${s}</g>`;
const line=(a,b,w=.022,c=ink)=>`<line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}" stroke="${c}" stroke-width="${w}"/>`;
const label=(s,x,y,style='')=>`<text x="${x}" y="${y}" fill="${ink}" ${style}>${esc(s)}</text>`;
const poly=(p,c,w=.012)=>`<polygon points="${points(p)}" fill="${c}" stroke="${ink}" stroke-width="${w}"/>`;
function dim(a,b,y){
 const tick=x=>line([x-.1,y+.14],[x+.1,y-.14]);
 return tick(a)+tick(b)+line([a,y],[b,y],.016,subtle)+label(String(Math.round((b-a)*1000)),(a+b)/2,y-.13,'text-anchor="middle"');
}
function hit(o,selection,p){
 const selected=selection===o.id;
 const attrs=selected?'data-selected="1" stroke-width=".08" stroke="#d65b24"':'stroke="none"';
 return `<polygon data-window="${o.id}" points="${points(p)}" fill="transparent" ${attrs}/>`;
}
function elevationFace(r,colors,selected){
 const layers=[...r.parts].sort((a,b)=>Number(b.kind==='wall')-Number(a.kind==='wall'));
 const body=layers.map(p=>poly(p.points,colors[p.kind],p.kind==='wall'?0:.011)).join('');
 const selection=r.windows.map(w=>{
  const [a,b]=span(w),lo=r.z+w.low,hi=r.z+w.high;
  return hit(w,selected,[[a,lo],[b,lo],[b,hi],[a,hi]]);
 }).join('');
 const edge=r.z+r.edge;
 return body+line([0,r.z],[0,edge])+line([r.length,r.z],[r.length,edge])+selection;
}
function roof(model,side,color){
 const {width:w,depth:d,eave:e,ridge:r,hip}=model;
 const span='SN'.includes(side)?w:d;
 const run=hip?Math.min(w,d)/2:0;
 if(!hip&&(model.rotate?'SN':'EW').includes(side)){
  return line([0,e],[span/2,r],.092,color)+line([span/2,r],[span,e],.092,color);
 }
 const outline=[[0,e],[run,r],[span-run,r],[span,e]];
 return poly(outline,color,.035)+line([0,e],[span,e],.06);
}
export function sideView(model,side,view){
 const colors=palette(view.palette);
 const faces=model.faces.filter(r=>r.side===side);
 const width=faces[0].length;
 const base=faces.map(r=>elevationFace(r,colors,view.selected)).join('');
 const front=base+roof(model,side,colors.roof)+line([-.25,0],[width+.25,0],.035);
 const name=label(sides[side],0,-model.ridge-.57,'font-size=".44" font-weight="bold"');
 return name+`<g transform="scale(1 -1)">${front}</g>`+dim(0,width,.75);
}
export function elevation(model,side,view){
 const w=model.faces.find(r=>r.side===side).length,h=model.ridge;
 const rect=[-.45,-h-1.18,w+.9,h+2.2];
 return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${rect.join(' ')}" font-family="sans-serif" font-size=".33">${sideView(model,side,view)}</svg>`;
}
export function sheet(model,view){
 const {width:w,depth:d}=model;
 const data={...view,selected:null};
 const coords=[[10.65-w/2,13.2],[31.35-d/2,13.2],[10.65-w/2,25.9],[31.35-d/2,25.9]];
 const drawings=[...'SENW'].map((side,i)=>group(...coords[i],sideView(model,side,data))).join('');
 const name=label(view.name,1.4,1.94,'font-size=".69" font-weight="bold"');
 const subtitle=view.mode==='given'?'Проёмы по плану':'Свободные оси';
 const heading=label(subtitle+'   /   Четыре фасада',40.6,1.94,'text-anchor="end" font-size=".40"');
 const foot=label('План — '+view.author,1.4,28.32,'font-size=".30"');
 const caveat=label('Эскиз   /   Без строительной проверки   /   М 1:100   /   Размеры в мм',40.6,28.32,'text-anchor="end"');
 return `<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" viewBox="0 0 42 29.7"
 font-family="Arial, sans-serif" font-size=".3"><rect width="42" height="29.7" fill="white"/>
 ${name}${heading}${line([1.4,2.7],[40.6,2.7])}${drawings}${line([1.4,27.56],[40.6,27.56])}${foot}${caveat}</svg>`;
}
function run(model,r,view){
 const p=(x,z)=>world(model,r.side,[x,0],z).slice(0,2);
 const wall=line(p(0,0),p(r.length,0),.19);
 const mark=r.gaps.map(o=>{
  const [a,b]=span(o);
  const coords=[p(a,-.2),p(b,-.2),p(b,.2),p(a,.2)];
  const color=o.role?'#a35535':'#6aaac0';
  return poly(coords,color,.03)+(o.role?'':hit(o,view.selected,coords));
 });
 return wall+mark.join('');
}
export function diagram(model,view,level){
 const {width:w,depth:d}=model;
 const bands=model.faces.filter(f=>f.level===level).map(r=>run(model,r,view)).join('');
 const arrow=label('С',w+.72,1.01,'font-size=".46" text-anchor="middle"')+line([w+.72,2.42],[w+.72,1.32],.042);
 const head=poly([[w+.72,1.23],[w+.61,1.65],[w+.83,1.65]],ink);
 const text=label('Контур · этаж '+(level+1),0,-.55,'font-size=".5"');
 return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="-.65 -1.35 ${w+2.1} ${d+2.55}" font-size=".4" font-family="sans-serif">
 ${text}${arrow}${head}<g transform="translate(0 ${d}) scale(1 -1)">${bands}</g>${dim(0,w,d+.96)}</svg>`;
}
