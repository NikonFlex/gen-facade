import assert from 'node:assert/strict';
import {existsSync,readFileSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {loadHouse,DEFAULT_SITE} from '../gf5/measure.mjs';
import {load} from '../fresh/world33/cases.mjs';
import {generate} from '../fresh/synth/core.mjs';
import {findRoom} from '../gf5/geometry.mjs';
import {checkGrid} from '../fresh/arch37/catalogue.mjs';
import {rules} from '../fresh/arch35/facade.mjs';
import {createContext} from '../gf8/engine.mjs';
import {measure} from '../gf82/inspect.mjs';
import {score} from '../gf82/choice.mjs';
import {save} from '../gf82/run.mjs';
import {diagnostics,recommendations} from '../gf85/quality.mjs';
import {adjustRhythm,lift} from '../gf87/windows.mjs';

export const root='outputs/gf88/';
export const lib=load(DEFAULT_SITE).lib;
export const read=file=>JSON.parse(readFileSync(file));
const sets=[['train','series441',48],['train','series451',48],['dev','gf7/series471',24],
 ['test','gf6/series461',36],['test','gf82/series481',36]];
export function dataset(extended=false){
 const extra=extended?sets.slice(2).map(([,path,n])=>['extra',path,48,n+1]):[];
 const seen=new Set(),out=[];
 for(const [split,path,n,first=1] of [...sets,...extra])for(let i=first;i<=n;i++){
  const name='h'+String(i).padStart(2,'0'),dir='outputs/'+path+'/source/houses/'+name;
  const house=loadHouse({id:name,dir});
  const pts=house.plan.pts.map(pt=>pt.map(x=>+x.toFixed(6)));
  const key=JSON.stringify(pts);
  if(seen.has(key))continue;
  seen.add(key);
  const widths=pts.map(([x,y],j)=>{
   const [u,v]=pts[(j+1)%pts.length];
   return Math.hypot(u-x,v-y);
  });
  out.push({house,split,id:path.slice(-3)+'-'+name,key,project:house.project,widths});
 }
 return out;
}

// IDs 1, 5, 7, 8 retain the four actions and order of GF8.6's expanded queue.
const changes={1:[30,0],2:[20,0],3:[10,0],4:[0,0,10],5:[0,0],
 7:[0,20],8:[0,10],9:[0,30],10:[10,20],11:[10,10]};
function eachWindow(base,p,fn) {
 const {fixed,rooms,level}=base.input;
 fixed.forEach((xs,i)=>xs.forEach((o,j)=>{
  if(o.kind==='window')fn(o,p.input.fixed[i][j],i,findRoom(rooms,level,i,o));
 }));
}
export function proposals(base,widths){
 const menu=new Map(),seen=new Set();
 function offer(id,p){
  const key=JSON.stringify(p.input.fixed);
  if(!seen.has(key)){menu.set(id,p);seen.add(key);}
 }
 for(const [id,[width,top,sill=0]] of Object.entries(changes)){
  const p=structuredClone(base);
  p.yard.garden='3';
  eachWindow(base,p,(o,v,i,room)=>{
   if(room.use!=='living')return;
   v.width=+(o.width+width/100).toFixed(9);
   v.t=+(o.t+top/100).toFixed(9);
   v.b=+(o.b-sill/100).toFixed(9);
  });
  offer(+id,p);
 }
 const first=menu.get(8);
 assert.ok(first);
 offer(12,lift(first));
 offer(13,adjustRhythm(first,widths,0));
 offer(14,adjustRhythm(menu.get(7),widths,0));
 offer(15,lift(menu.get(7)));
 return menu;
}

export function preview(base,p,widths,id){
 const {level,floors,fixed}=p.input;
 const areas=new Map();
 let edge=Infinity,clear=Infinity,lintel=Infinity,aspect=Infinity,delta=0,shift=0;
 let count=0,width=0,height=0,heads=0,gap=Infinity,glass=0;
 eachWindow(base,p,(o,v,i,r)=>{
  const left=v.u-v.width/2,right=v.u+v.width/2;
  edge=Math.min(edge,left,widths[i]-right);
  clear=Math.min(clear,left-r.from,r.to-right);
  lintel=Math.min(lintel,r.floor*level-v.t);
  const ratio=(v.t-v.b)/v.width,lim=rules.window_vertical_ru;
  aspect=Math.min(aspect,ratio-lim.min,lim.max-ratio);
  shift+=Math.abs(v.u-o.u);
  delta+=Math.abs(v.width-o.width)+Math.abs(v.t-o.t)+Math.abs(v.b-o.b);
  if(r.use!=='living')return;
  count++;width+=o.width;height+=o.t-o.b;
  const pair=areas.get(r.id)??[0,0];
  pair[0]+=o.width*(o.t-o.b);
  pair[1]+=v.width*(v.t-v.b);
  areas.set(r.id,pair);
 });
 for(const [i,xs] of fixed.entries()){
  const wins=xs.filter(x=>x.kind==='window');
  const g=wins.reduce((s,x)=>s+x.width*(x.t-x.b),0)/(widths[i]*level*floors);
  const [lo,hi]=recommendations[2][2];
  if(wins.length&&(g<lo-1e-8||g>hi+1e-8))glass++;
  for(const row of Object.values(Object.groupBy(xs,o=>Math.floor((o.b+1e-6)/level)))){
   const tops=row.filter(x=>x.kind==='window').map(x=>x.t);
   if(tops.length)heads=Math.max(heads,Math.max(...tops)-Math.min(...tops));
   const sorted=row.toSorted((a,b)=>a.u-b.u);
   sorted.slice(1).forEach((v,j)=>{const a=sorted[j];gap=Math.min(gap,v.u-a.u-(v.width+a.width)/2);});
  }
 }
 let grid=1;
 try{checkGrid(fixed);}catch(e){if(e.constructor!==Error)throw e;grid=0;}
 const [dw,up,down=0]=changes[id]??changes[id===12||id===13?8:7];
 const projected=100*Math.min(...Array.from(areas.values(),([a,b])=>b/a-1));
 const x={projected,dw,up,down,delta,shift,grid,heads,glass,edge,clear,lintel,aspect,
  gap:Number.isFinite(gap)?gap:3,width:width/count,height:height/count,count,rooms:areas.size,floors,level};
 assert.ok(Object.values(x).every(Number.isFinite));
 return x;
}

export function evaluate(ctx,p){
 const row=measure(ctx,p,'garden');
 if(!row.ok){assert.ok(row.reason);return {ok:false,reason:row.reason};}
 const {facts,signals,hash}=row;
 const h=generate(lib,structuredClone(p.input));
 const quality=diagnostics(score('garden',row,ctx.base.signals).rules,h);
 assert.ok(signals.privateRays<=ctx.base.signals.privateRays&&facts.belt);
 assert.ok(signals.living>=ctx.base.signals.living*.95-1e-6);
 return {ok:true,hash,lux:signals.living,garden:facts.japanese,a:quality.a,
  flags:quality.rules.map(r=>r.pass)};
}

function scan(item){
 const {id,key,split,project,widths,house}=item;
 const ctx=createContext(lib,house);
 const base=evaluate(ctx,project);
 assert.ok(base.ok&&base.hash===ctx.base.hash&&base.lux>0);
 const menu=proposals(project,widths);
 const actions=Array.from(menu,([code,p])=>({code,x:preview(project,p,widths,code),result:evaluate(ctx,p)}));
 return {id,key,split,base,actions};
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [part='0',count='1',limit='192']=process.argv.slice(2);
 const extra=process.argv[5]==='extra';
 const out=root+(extra?'extra/':'rows/');
 mkdirSync(out,{recursive:true});
 for(const [i,item] of dataset(extra).slice(0,+limit).entries()){
  if(i%+count!==+part||extra&&item.split!=='extra')continue;
  const file=out+item.id+'.json';
  if(existsSync(file)){assert.equal(read(file).key,item.key);continue;}
  const row=scan(item);
  save(file,row);
  console.log(item.id,row.actions.length);
 }
}
