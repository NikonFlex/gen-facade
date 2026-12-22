import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdirSync,writeFileSync,renameSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual} from 'node:util';
import {generate,elevation21,Constraint} from '../fresh/synth/core.mjs';
import {loadHouse} from '../gf5/measure.mjs';
import {lib,dataset,proposals} from '../gf88/scan.mjs';
import {reserve} from '../gf89/scan.mjs';
import {compareWall} from '../gf810/composition.mjs';
import {series,lines} from '../gf813/render.mjs';
import {items} from '../gf813/transfer.mjs';

export const root='outputs/gf814/';
const round=n=>+n.toFixed(7);
const ids=xs=>xs.flatMap((o,i)=>o.kind==='window'?[i]:[]);
const floor=(o,c)=>Math.floor((o.b+1e-7)/c.level);

export function linked(xs,c){
 return ids(xs).flatMap(i=>ids(xs).filter(j=>j>i&&floor(xs[i],c)!==floor(xs[j],c)&&
  Math.abs(xs[i].u-xs[j].u)<=c.tolerance+1e-7).map(j=>[i,j]));
}

export function signals(xs,ys,wall,c){
 const changes=compareWall(xs,ys,wall,c);
 assert.ok(!changes.some(v=>['состав проёмов','порядок окон'].includes(v.rule)));
 const links=linked(xs,c);
 const delta=([i,j])=>Math.abs(ys[i].u-ys[j].u)-Math.abs(xs[i].u-xs[j].u);
 const vertical=links.length?round(100*Math.max(0,...links.map(delta))):null;
 const errors=changes.filter(v=>v.rule==='вертикаль');
 assert.equal(vertical??0,round(100*Math.max(0,...errors.map(v=>v.after-v.before))));
 const mirrors=changes.filter(v=>v.rule==='симметрия').sort((a,b)=>(b.before-b.after)-(a.before-a.after));
 const mirror=round(100*Math.max(0,...mirrors.map(v=>v.before-v.after)));
 return {vertical,mirror,links,axis:mirrors[0]?.axis??null,storey:mirrors[0]?.floor??null,
  other:[...new Set(changes.map(v=>v.rule).filter(k=>!['вертикаль','симметрия'].includes(k)))]};
}

function coherent(xs,first,c){
 return ids(xs).filter(i=>Math.abs(xs[i].u-xs[first].u)<=c.tolerance+1e-7);
}

export function variants(input,w,c){
 const out=[],xs=input.fixed[w],pair=linked(xs,c)[0];
 const first=pair?.[0]??ids(xs)[0],axis=coherent(xs,first,c);
 const row=ids(xs).filter(i=>floor(xs[i],c)===floor(xs[first],c));
 function add(name,fn){
  const next=structuredClone(input);
  fn(next.fixed[w],next);
  out.push({name,input:next});
 }
 for(const cm of [5,10,-10,20,-20,40,-40,80,-80]){
  add('one'+cm,z=>{z[first].u+=cm/100});
  if(pair&&[5,10,-10,20].includes(cm))add('axis'+cm,z=>axis.forEach(i=>{z[i].u+=cm/100}));
 }
 for(const cm of [10,20,-10])add('width'+cm,z=>{z[first].width+=cm/100});
 add('row',z=>row.forEach(i=>{z[i].u+=.1}));
 add('wall',z=>ids(xs).forEach(i=>{z[i].u+=.1}));
 const opposite=row.at(-1);
 if(opposite!==first)add('balanced',z=>{
  axis.forEach(i=>{z[i].u+=.1});
  coherent(xs,opposite,c).forEach(i=>{z[i].u-=.1});
 });
 add('theme',(z,p)=>{p.theme=p.theme===7?8:7;p.colors={}});
 add('decor',(z,p)=>{p.decor={...p.decor,items:[]}});
 return out;
}

function extra(item,w){
 const {project,pts,id}=item;
 const input=project.input;
 if(id==='511-h06'){
  const line=lines(input).find(v=>v.w===w&&v.floor===1);
  const p=structuredClone(input);
  p.fixed[w][line.ids[Math.floor(line.ids.length/2)]].u-=.05;
  return [{name:'small-5',input:p}];
 }
 const widths=pts.map(([x,y],i)=>Math.hypot(x-pts[(i+1)%pts.length][0],y-pts[(i+1)%pts.length][1]));
 return [...proposals(project,widths)].flatMap(([code,p])=>{
  const xs=input.fixed[w],ys=p.input.fixed[w];
  if(isDeepStrictEqual(xs,ys)||xs.some((x,i)=>x.b!==ys[i].b||x.t!==ys[i].t))return [];
  return [{name:'menu'+code,input:p.input}];
 });
}

function raster(h,w,box){
 const svg=elevation21(h,h.walls[w]);
 const [width,height]=box;
 const view=[-.5,.5-height/40,width/40,height/40].join(' ');
 const input=svg.replace(/viewBox="[^"]+"/,'viewBox="'+view+'"');
 return execFileSync('rsvg-convert',['-w',String(width),'-h',String(height),'-b','white'],{input});
}

function measure(base,s,v){
 let h;
 try{h=generate(lib,structuredClone(v.input))}
 catch(e){
  if(!(e instanceof Constraint))throw e;
  return {name:v.name,skip:e.message};
 }
 const xs=base.walls[s.w].openings,ys=h.walls[s.w].openings;
 for(const [i,o] of ys.entries()){
  assert.equal(o.t,xs[i].t);
  assert.equal(o.b,xs[i].b);
  assert.equal(o.u,v.input.fixed[s.w][i].u);
  assert.equal(o.width,v.input.fixed[s.w][i].width);
 }
 const truth=signals(xs,ys,s.wall,s.config);
 const buffer=raster(h,s.w,s.box);
 if(buffer.equals(s.buffer)&&isDeepStrictEqual(xs,ys))return {name:v.name,skip:'identical'};
 return {name:v.name,truth,after:ys,image:buffer.toString('base64')};
}

function wallData(base,item,w,config){
 const {length,top,openings}=base.walls[w];
 const box=[Math.ceil(length*40)+40,Math.ceil(base.c.level*base.c.floors*40)+40];
 const buffer=raster(base,w,box);
 const wall={length,top};
 const options=item.split==='replay'?extra(item,w):variants(item.project.input,w,config);
 const rows=options.map(v=>measure(base,{w,box,wall,config,buffer},v));
 return {w,config,wall,box,before:openings,source:buffer.toString('base64'),rows};
}

function draw(item){
 const {id,key,project,split}=item;
 const base=generate(lib,structuredClone(project.input));
 const config={level:base.c.level,floors:base.c.floors,tolerance:base.r.axisTolerance};
 const walls=project.input.fixed.flatMap((xs,w)=>ids(xs).length>=2?[w]:[]);
 const paired=walls.filter(w=>linked(project.input.fixed[w],config).length);
 let chosen=paired.length?paired.slice(0,split==='hold'?2:1):walls.slice(0,1);
 if(split==='replay')chosen=id==='511-h06'?[3]:walls;
 return {id,key,split,samples:chosen.map(w=>wallData(base,item,w,config))};
}

function hold(){
 const seen=new Set([...dataset(true),...reserve(),...series(501),...series(511)].map(x=>x.key));
 return Array.from({length:48},(_,i)=>{
  const name='h'+String(i+1).padStart(2,'0');
  const {plan,project}=loadHouse({id:name,dir:root+'series/source/houses/'+name});
  const key=JSON.stringify(plan.pts.map(pt=>pt.map(x=>+x.toFixed(6))));
  // Only this prior test contour recurs. Keep all 48 and report 47 separately.
  if(name==='h47')assert.equal(key,dataset(true).find(d=>d.id==='481-h35'&&d.split==='test').key);
  else assert.ok(!seen.has(key),name+' duplicate');
  seen.add(key);
  return {id:'521-'+name,project,key,split:'hold'};
 });
}

export function plan(mode){
 if(mode==='learn')return dataset().filter(x=>['train','dev'].includes(x.split));
 if(mode==='hold')return hold();
 assert.equal(mode,'replay');
 return [...items(),series(511)[5]].map(item=>({...item,split:'replay'}));
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [mode,part=0,total=1]=process.argv.slice(2);
 for(const [i,item] of plan(mode).entries()){
  if(i%Number(total)!==Number(part))continue;
  const dir=root+item.split,file=dir+'/'+item.id+'.json';
  mkdirSync(dir,{recursive:true});
  const doc=draw(item);
  writeFileSync(file+'.tmp',JSON.stringify(doc));
  renameSync(file+'.tmp',file);
  console.log(item.id,doc.samples.length,doc.samples.flatMap(s=>s.rows).length);
 }
}
