// Fixed-house experiment. Each requested item is an independent binary objective.
import {isDeepStrictEqual} from 'node:util';
import {createHash} from 'node:crypto';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {Constraint,generate,elevation21} from './synth/core.mjs';
import {profiles21} from './synth/styles21.mjs';
import {applied} from './synth/gallery21.mjs';
import {catalog21} from './synth/registry21.mjs';

export function front(rows,key='ids'){
 const valid=rows.map((r,i)=>i).filter(i=>!rows[i].error);
 return valid.filter(i=>!valid.some(j=>{
  const x=rows[i][key],y=rows[j][key];
  return y.length>x.length&&x.every(id=>y.includes(id));
 }));
}
export function orders(items){
 const variants=new Map();
 for(const list of [items,items.slice().reverse()]){
  for(let i=0;i<list.length;i++){
   const row=list.slice(i).concat(list.slice(0,i));
   variants.set(row.join(),row);
  }
 }
 return [...variants.values()];
}
export function admissible(base,h){
 const layout=x=>x.walls.map(w=>[w.start,w.end,w.top,w.openings]);
 return isDeepStrictEqual(layout(base),layout(h))&&isDeepStrictEqual(base.brief.roles,h.brief.roles);
}
const rounded=x=>Number(x.toFixed(5));
export function describeWall(w,level){
 const floors=new Map();
 for(const o of w.openings.filter(o=>o.kind==='window')){
  const floor=Math.floor(o.b/level)+1;
  if(!floors.has(floor))floors.set(floor,[]);
  floors.get(floor).push(o);
 }
 return [...floors].map(([floor,windows])=>{
  windows.sort((a,b)=>a.u-b.u);
  return {floor,axes:windows.map(o=>rounded(o.u)),heads:windows.map(o=>rounded(o.t)),
   steps:windows.slice(1).map((o,i)=>rounded(o.u-windows[i].u)),
   ratios:windows.map(o=>rounded((o.t-o.b)/o.width))};
 });
}
export function compare(lib,base,items,save=()=>{}){
 const fixed={...base.c,fixed:base.walls.map(w=>w.openings),roles:base.brief.roles};
 const rows=orders(items).map(order=>{
  try{
   const h=generate(lib,{...fixed,decor:{items:order,density:4}});
   if(!admissible(base,h))return {order,error:'Изменились стены, роли или проёмы'};
   const ids=applied(h.decor);
   const missing={};
   for(const id of items)if(!ids.includes(id)){
    const why=h.decor.log.filter(r=>r.id===id&&r.status==='skip').map(r=>r.reason);
    if(!why.length)throw Error('Необъяснённый пропуск '+id);
    missing[id]=[...new Set(why)];
   }
   const views=h.walls.map(w=>{
    const svg=elevation21(h,w),key=createHash('sha256').update(svg).digest('hex');
    save(key,svg);
    return key;
   });
   const targets=[...new Set(h.decor.log.filter(r=>r.status==='applied')
    .map(r=>r.id+'@'+(r.wall??'house')))].sort();
   return {order,ids,targets,missing,views};
  }catch(e){
   if(e instanceof Constraint)return {order,error:e.message};
   throw e;
  }
 });
 const reverse=rows.findIndex(r=>isDeepStrictEqual(r.order,items.slice().reverse()));
 return {rows,reverse,front:front(rows),byWall:front(rows,'targets')};
}

export function literature(text){
 const [head,...lines]=text.trimEnd().split(/\r?\n/);
 const fields=head.split('\t');
 if(lines.length!==profiles21.length)throw Error('Неполный список профилей');
 return lines.map((line,i)=>{
  const cells=line.split('\t'),p=profiles21[i];
  const r=Object.fromEntries(fields.map((f,k)=>[f,cells[k]]));
  if(fields.length!==cells.length||r.id!==String(p.id)||r.label!==p.label||r.items!==p.items.join())
   throw Error('Изменился профиль '+p.id);
  if(!r.url.split(' ').every(u=>new URL(u).protocol==='https:'))throw Error('Неверная ссылка');
  return r;
 });
}

function run(catalog,manifest,out){
 const read=file=>JSON.parse(readFileSync(file,'utf8'));
 const sources=literature(readFileSync(new URL('../../../docs/hybrid/gf21/style-literature.tsv',import.meta.url),'utf8'));
 const lib=read(catalog),source=read(manifest).cards.find(r=>r.groups.includes('styles'));
 const shared={...source.c,decor:null};
 const cases=[shared,{...shared,roof:'flat'},{plan:'cut',deck:'none'}];
 const seen=new Set();
 mkdirSync(out);
 function save(key,svg){
  if(seen.has(key))return;
  writeFileSync(out+'/'+key+'.svg',svg);
  seen.add(key);
 }
 const houses=cases.map(c=>{
  const base=generate(lib,c);
  const input={...base.c,fixed:base.walls.map(w=>w.openings),roles:base.brief.roles};
  const walls=base.walls.map(w=>describeWall(w,base.c.level));
  const profiles=profiles21.map(p=>({...p,...compare(lib,base,p.items,save)}));
  return {input,walls,profiles};
 });
 const names=Object.fromEntries(catalog21.map(([id,,,label])=>[id,label]));
 writeFileSync(out+'/audit.json',JSON.stringify({houses,names,sources}));
 writeFileSync(out+'/index.html',readFileSync(new URL('choice21.html',import.meta.url)));
}
const entrypoint=process.argv[1];
if(entrypoint&&pathToFileURL(entrypoint).href===import.meta.url)run(...process.argv.slice(2));
