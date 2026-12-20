import {targets,observe,diagnose,rowLabels} from './d36_rows.mjs';
import {edges} from './volumes.mjs';

const ink='#20352f',accent='#ae4924',exit='#008977';
const color={entry:accent,exit,window:ink};
const fmt=v=>String(Math.round(v*1000)/1000).replace('.',',');
export function levels(h){
 return [...new Set(h.parts.flatMap(p=>p.Y-p.y>6?[p.y,p.y+3.2]:[p.y]))].sort((a,b)=>a-b);
}
function segment(e,a,b){
 return 'x1="'+(e.x+a*e.dx)+'" y1="'+(e.z+a*e.dz)+'" x2="'+(e.x+b*e.dx)+'" y2="'+(e.z+b*e.dz)+'"';
}
export function plan(h,y,mark=[]){
 const active=p=>y>=p.y&&y<p.Y&&(h.id!==3||p.y===y);
 const lines=[];
 const parts=h.parts.map((p,i)=>({p,i})).sort((a,b)=>Number(active(a.p))-Number(active(b.p)));
 for(const {p,i} of parts){
  const on=active(p);
  lines.push('<polygon points="'+p.points.map(v=>v.join(',')).join(' ')+'" fill="'+(on?'#e1e6d4':'none')+'" stroke="'+ink+'" stroke-width=".08" '+(on?'':'stroke-dasharray=".32 .23"')+'/>');
  if(!on)continue;
  edges(p).forEach((e,j)=>{
   if(i===mark[0]&&j===mark[1])lines.push('<line '+segment(e,0,e.len)+' stroke="#eda658" stroke-width=".72"/>');
   for(const [x,w,b,t,,kind] of e.row){
    if(y+1.6<p.y+b||y+1.6>p.y+t)continue;
    lines.push('<line '+segment(e,x-w/2,x+w/2)+' stroke="'+color[kind]+'" stroke-width=".4"/>');
   }
  });
 }
 return '<svg viewBox="-10 -10 20 21" xmlns="http://www.w3.org/2000/svg">'+lines.join('')+
 '<path d="M-9 9.5h5m-5 0v-.4m5 0v-.4" stroke="'+ink+'" stroke-width=".1"/><text x="-3.6" y="9.75" font-size=".84">5 м</text></svg>';
}
function opening(o,H,id){
 const [x,w,b,t,n,kind]=o,l=x-w/2,y=H-t;
 const out=['<g stroke="'+color[kind]+'" stroke-width=".042" data-role="'+kind+'">',
  '<rect x="'+l+'" y="'+y+'" width="'+w+'" height="'+(t-b)+'" fill="'+(kind==='window'?'#dce8e7':'#f3d9bb')+'"/>'];
 for(let i=1;i<n;i++)out.push('<path d="M'+(l+w*i/n)+' '+y+'v'+(t-b)+'"/>');
 if(kind!=='entry'){
  if(id===4&&n%2)out.push('<path d="M'+x+' '+y+'v'+(t-b)+'"/>');
  if([4,6].includes(id))out.push('<path d="M'+l+' '+(y+.54)+'h'+w+'"/>');
 }
 out.push('</g>');
 return out.join('');
}
function wall(h,p,e,name){
 const height=p.Y-p.y;
 const width=Math.max(e.len,7),left=(width-e.len)/2;
 const svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="-0.5 -1 '+(width+1)+' '+(height+2)+'">'+
  '<g font-family="sans-serif" font-size=".32" fill="'+ink+'"><text y="-.4">'+name+'</text>'+
  '<g transform="translate('+left+' 0)"><rect width="'+e.len+'" height="'+height+'" fill="#efe9da" stroke="'+ink+'" stroke-width=".04"/>'+
  e.row.map(o=>opening(o,height,h.id)).join('')+'</g>'+
  '<text y="'+(height+.6)+'">'+fmt(e.len)+' × '+fmt(height)+' м　 от +'+fmt(p.y)+' м</text></g></svg>';
 return svg;
}
function guide(h,key,i,j){
 const target=targets[h.id];
 if(!rowLabels[key]||!target||i!==target[0]||j!==target[1])return '';
 const row=observe(h,target);
 if(diagnose(row).choice!==key)return '';
 const [b,t]=row[0],value={top:t,middle:(b+t)/2,low:b}[key]+target[2];
 const p=h.parts[i],e=edges(p)[j],y=p.Y-p.y-value;
 const offset=(Math.max(e.len,7)-e.len)/2;
 return '<path data-guide="'+Math.round(value*1000)+'" d="M'+(offset-.18)+' '+y+'h'+(e.len+.36)+
  '" stroke="#c74923" stroke-width=".045" stroke-dasharray=".16 .07"/>';
}
export function sheets(h,key){
 return h.parts.flatMap((p,i)=>edges(p).map((e,j)=>{
  const name='Объём '+(i+1)+' · грань '+(j+1);
  return {i,j,name,svg:wall(h,p,e,name).replace('</svg>',guide(h,key,i,j)+'</svg>'),count:e.row.length};
 }));
}
export function mostChanged(a,b){
 let best=-1,pair;
 a.parts.forEach((p,i)=>p.rows.forEach((row,j)=>{
  const other=b.parts[i].rows[j];
  const diff=row.reduce((s,o,k)=>s+Math.abs(o[2]-other[k][2])+Math.abs(o[3]-other[k][3])+
   Math.abs(o[4]-other[k][4]),0);
  if(row.length&&diff>best){best=diff;pair=[i,j]}
 }));
 return pair;
}
