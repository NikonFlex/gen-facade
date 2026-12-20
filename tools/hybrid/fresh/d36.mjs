import {validate} from './volumes.mjs';

export const labels={
 source:'Общий верх',center:'Общий центр',bottom:'Общий низ',free:'Два уровня',
 sparse:'Крупные секции',dense:'Мелкие секции',chalk:'Светлая гамма',timber:'Тёмная гамма'
};
const tones={chalk:['#eee8d8','#ccbca5'],timber:['#4c413a','#343c3e']};
const round=x=>Math.round(x*1e6)/1e6;
const mean=a=>a.reduce((s,x)=>s+x,0)/a.length;
const span=a=>round(Math.max(...a)-Math.min(...a));
const position=(a,b)=>a[0]-b[0]||a[2]-b[2];
const ordered=row=>row.slice().sort(position);

// D35 has just one two-storey shell. All other volumes have their own floor.
function floor(p,o){return p.Y-p.y>6&&o[2]>=3.2?3.2:0}
function windows(h){
 return h.parts.flatMap(p=>p.rows.flatMap(row=>ordered(row)
  .filter(o=>o[5]==='window').map(o=>({o,base:floor(p,o),level:p.y+floor(p,o)}))));
}
function change({o,base},key,i,h){
 const height=round(o[3]-o[2]);
 if(key==='sparse')o[4]=Math.ceil(o[1]/2.4);
 if(key==='dense')o[4]=Math.max(o[4]+1,Math.ceil(o[1]/.72),h.id===4?4:2);
 if(o[2]-base>1)return;
 const low={center:1.5-height/2,bottom:.32,free:(i%2?2.8:2.45)-height}[key];
 if(low!==undefined){
  o[2]=round(base+low);
  o[3]=round(base+low+height);
 }
}
export function variants(h){
 return Object.fromEntries(Object.keys(labels).map(key=>{
  const x=structuredClone(h);
  delete x.cards;
  delete x.idea;
  if(tones[key]){
   const materials=[...new Set(h.parts.map(p=>p.finish))].sort();
   x.tone=Object.fromEntries(materials.map((name,i)=>[name,tones[key][i]]));
  }
  for(const part of x.parts)windows({parts:[part]}).forEach((w,i)=>change(w,key,i,h));
  return [key,x];
 }));
}
function checkOpening(p,a,b){
 if(!b.slice(0,5).every(Number.isFinite))throw Error('число');
 if(a[1]!==b[1])throw Error('ширина');
 if(a[5]!==b[5])throw Error('роль');
 if(!Number.isInteger(b[4])||b[4]<1)throw Error('деление');
 if(a[5]!=='window'&&a.some((x,i)=>x!==b[i]))throw Error('дверь');
 const y=floor(p,a),top=p.Y-p.y>6?y+3.2:p.Y-p.y;
 if(b[2]<y||b[3]>top-.2||b[3]<=b[2])throw Error('этаж');
}
export function review(h,x){
 if(x.tone!==undefined&&(!x.tone||x.parts.some(p=>!/^#[0-9a-f]{6}$/i.test(x.tone[p.finish]))))throw Error('цвет');
 const shell=({rows,...rest})=>rest;
 if(h.id!==x.id||JSON.stringify(h.parts.map(shell))!==JSON.stringify(x.parts.map(shell))
  ||JSON.stringify(h.forecourt)!==JSON.stringify(x.forecourt))throw Error('объём');
 h.parts.forEach((p,i)=>{
  const rows=x.parts[i].rows;
  if(rows.length!==p.rows.length)throw Error('грань');
  p.rows.forEach((row,j)=>{
   const current=ordered(rows[j]);
   if(row.length!==current.length)throw Error('количество');
   const initial=ordered(row);
   if(initial.some((o,k)=>o[0]!==current[k][0]))throw Error('ось');
   initial.forEach((o,k)=>checkOpening(p,o,current[k]));
  });
 });
 validate(x);
}
function ranges(group){
 const lows=group.map(({o,base})=>o[2]-base);
 const highs=group.map(({o,base})=>o[3]-base);
 const mid=lows.map((y,i)=>(y+highs[i])/2);
 const values=[span(highs),span(mid),span(lows)];
 return [...values,Math.min(...values)];
}
export function profile(h,x){
 const a=windows(h),b=windows(x);
 const levels=Object.values(Object.groupBy(b,w=>w.level)).filter(g=>g.length>1);
 const groups=levels.map(ranges);
 const aggregate=i=>Math.round(mean(groups.map(g=>g[i]))*1000);
 const total=f=>b.reduce((s,w,i)=>s+f(w.o,i),0);
 const shift=total((o,i)=>Math.abs(o[2]-a[i].o[2])+Math.abs(o[3]-a[i].o[3]));
 const divisions=total(o=>o[4]-1+(h.id===4&&o[4]%2===1?1:0));
 return {
  top:aggregate(0),center:aggregate(1),bottom:aggregate(2),best:aggregate(3),
  levels:groups.length,varying:levels.filter(g=>span(g.map(w=>w.o[3]-w.o[2]))>0).length,
  area:round(total(o=>o[1]*(o[3]-o[2]))),shift:Math.round(500*shift/b.length),
  divisions,density:round(divisions/total(o=>o[1])),
  finishes:new Set(x.parts.map(p=>p.finish)).size,tone:x.tone?Object.values(x.tone).join('/'):'original'
 };
}
export function controls(h){
 const cases=[];
 function add(name,error,edit){
  const bad=structuredClone(h),row=bad.parts.flatMap(p=>p.rows).find(r=>r.some(o=>o[5]==='window'));
  const entry=bad.parts.flatMap(p=>p.rows.flat()).find(o=>o[5]==='entry');
  edit(row.find(o=>o[5]==='window'),row,entry,bad);
  cases.push({name,error,bad});
 }
 add('axis','ось',o=>o[0]+=.05);
 add('width','ширина',o=>o[1]-=.1);
 add('role','роль',o=>o[5]='exit');
 add('count','количество',(o,row)=>row.splice(row.indexOf(o),1));
 add('threshold','дверь',(_,r,e)=>e[2]=.25);
 add('ceiling','этаж',o=>o[3]=9);
 add('below','этаж',o=>o[2]=-.1);
 if(h.parts.some(p=>p.rows.flat().some(o=>o[5]==='exit')))
  add('exit','дверь',(_,r,e,b)=>b.parts.flatMap(p=>p.rows.flat()).find(o=>o[5]==='exit')[2]=.12);
 add('height','этаж',o=>o[3]=o[2]);
 add('edge','ось',o=>o[0]=0);
 add('division','деление',o=>o[4]=0);
 if(h.id===4){
  add('slab','этаж',(_,r,e,b)=>b.parts[0].rows[1][0][3]=3.45);
  add('storey','этаж',(_,r,e,b)=>b.parts[0].rows[2][0].splice(2,2,.65,2.55));
 }
 return cases;
}

// Reproduce the first alignment-only run, including relocation of high windows.
export function calibration(h,key){
 const x=structuredClone(h);
 windows(x).forEach((w,i)=>{
  const height=round(w.o[3]-w.o[2]);
  const low={center:1.5-height/2,bottom:.32,free:(i%2?2.8:2.45)-height}[key];
  if(low!==undefined)w.o.splice(2,2,round(w.base+low),round(w.base+low+height));
 });
 return x;
}
function grouped(x,scope,regular){
 const groups=new Map();
 x.parts.forEach((p,i)=>p.rows.forEach((row,j)=>{
  for(const w of windows({parts:[{...p,rows:[row]}]})){
   if(regular&&w.o[2]-w.base>1)continue;
   const key=[w.level,i,j].slice(0,{level:1,block:2,face:3}[scope]).join('/');
   if(!groups.has(key))groups.set(key,[]);
   groups.get(key).push(w);
  }
 }));
 return [...groups.values()];
}
export function alignment(x,scope,regular){
 const groups=grouped(x,scope,regular);
 const usable=groups.filter(g=>g.length>1);
 const varied=usable.filter(g=>span(g.map(w=>w.o[3]-w.o[2]))>0);
 const result={
  scope,regular:Number(regular),windows:groups.flat().length,used:varied.flat().length,
  singleton:groups.length-usable.length,equal:usable.length-varied.length,informative:varied.length,
  source:0,center:0,bottom:0,mixed:0,residual:null
 };
 for(const g of varied){
  const values=ranges(g);
  const match=values.slice(0,3).findIndex(v=>v===0);
  result[['source','center','bottom'][match]??'mixed']++;
 }
 if(varied.length)result.residual=Math.round(1000*mean(varied.map(g=>ranges(g)[3])));
 return result;
}
