import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdirSync,writeFileSync,renameSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual} from 'node:util';
import {generate,elevation21,Constraint} from '../fresh/synth/core.mjs';
import {loadHouse} from '../gf5/measure.mjs';
import {lib,dataset,proposals,read} from '../gf88/scan.mjs';
import {reserve} from '../gf89/scan.mjs';
import {sample,root as prior} from '../gf810/run.mjs';
import {compareWall} from '../gf810/composition.mjs';

export const root='outputs/gf813/';
const round=n=>+n.toFixed(7);
const edges=o=>[round(100*(o.u-o.width/2)),round(100*(o.u+o.width/2))];
export function lines(input){
 return input.fixed.flatMap((xs,w)=>{
  const windows=xs.flatMap((o,i)=>o.kind==='window'?[i]:[]);
  const floors=Object.groupBy(windows,i=>1+Math.floor((xs[i].b+1e-7)/input.level));
  return Object.entries(floors).filter(([,ids])=>ids.length>=3).map(([floor,ids])=>({
   w,floor:+floor,ids:ids.sort((a,b)=>xs[a].u-xs[b].u)
  }));
 });
}

export function variants(base,{w,ids},extra){
 const out=[],mid=Math.floor(ids.length/2);
 function add(name,fn){
  const input=structuredClone(base);
  fn(ids.map(i=>input.fixed[w][i]),input);
  out.push({name,input});
 }
 for(const cm of [10,-10,20,-20]){
  add('move'+cm,xs=>{xs[mid].u+=cm/100});
  add('width'+cm,xs=>{xs[0].width+=cm/100});
 }
 add('row10',xs=>xs.forEach(x=>{x.u+=.1}));
 add('wideAll',xs=>xs.forEach(x=>{x.width+=.2}));
 add('height',xs=>{xs[mid].t+=.1});
 add('palette',(xs,p)=>{p.theme=p.theme===7?8:7;p.colors={}});
 add('decor',(xs,p)=>{p.decor={...p.decor,items:[]}});
 if(extra)for(const cm of [5,-5,15,-15]){
  add('joint'+cm,xs=>{xs[mid].u+=cm/100;xs[mid].width+=.1});
  if(Math.abs(cm)===5)add('small'+cm,xs=>{xs[mid].u+=cm/100});
 }
 return out;
}

// Clip every tile to its own viewport. Both images always use the source positions.
export function atlas(svg,windows){
 const body=svg.slice(svg.indexOf('>')+1,svg.lastIndexOf('</svg>'));
 const boxes=windows.flatMap(o=>edges(o).map(x=>[x/100-.6,-(o.t+o.b)/2-.6,1.2,1.2].join(' ')));
 const tiles=boxes.map((v,i)=>'<svg x="'+48*i+'" width="48" height="48" overflow="hidden" viewBox="'+v+'"><use xlink:href="#facade"/></svg>');
 return '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="'+48*boxes.length+'" height="48"><defs><g id="facade">'+body+'</g></defs>'+tiles.join('')+'</svg>';
}

function image(h,w,windows){
 const input=atlas(elevation21(h,h.walls[w]),windows);
 return execFileSync('rsvg-convert',['-b','white'],{input}).toString('base64');
}

function issues(base,line,xs){
 const wall=base.walls[line.w];
 const all=compareWall(wall.openings,xs,wall,{level:base.c.level,floors:base.c.floors,tolerance:base.r.axisTolerance});
 assert.ok(!all.some(x=>x.rule==='состав проёмов'));
 return all.filter(x=>x.floor===line.floor&&['шаг осей','простенки'].includes(x.rule));
}

function measure(base,line,windows,{name,input}){
 let h;
 try{h=generate(lib,structuredClone(input))}
 catch(e){
  if(!(e instanceof Constraint)||name.startsWith('action'))throw e;
  return {name,skip:e.message};
 }
 const xs=h.walls[line.w].openings;
 const after=line.ids.map(i=>{
  assert.equal(xs[i].kind,'window');
  assert.deepEqual(edges(xs[i]),edges(input.fixed[line.w][i]));
  return edges(xs[i]);
 });
 return {name,after,issues:issues(base,line,xs),image:image(h,line.w,windows)};
}

function actions(item,{w,ids}){
 const options=proposals(item.project,item.widths);
 const bank=read(prior+'menu/'+item.id+'.json');
 return bank.actions.flatMap(({code,result,x})=>{
  if(!result?.ok||!options.has(code))return [];
  const {input}=options.get(code);
  if(ids.every(i=>isDeepStrictEqual(input.fixed[w][i],item.project.input.fixed[w][i])))return [];
  assert.deepEqual(x.coords,input.fixed.map(xs=>xs.map(o=>[o.u,o.b,o.t,o.width])));
  return [{name:'action'+code,input}];
 });
}

export function choices(item,line){
 if(item.split==='menu')return actions(item,line);
 return variants(item.project.input,line,item.split==='hold');
}

export function draw(item,select=choices){
 const {id,key,split,project:{input}}=item;
 const base=generate(lib,structuredClone(input));
 const all=lines(input);
 const chosen=["train","dev"].includes(split)?all.slice(0,1):all;
 const samples=chosen.map(line=>{
  const windows=line.ids.map(i=>input.fixed[line.w][i]);
  const source=image(base,line.w,windows);
  const rows=select(item,line).map(opt=>measure(base,line,windows,opt));
  return {...line,before:windows.map(edges),source,rows};
 });
 return {id,key,split,samples};
}

export function series(code){
 return Array.from({length:48},(_,i)=>{
  const name='h'+String(i+1).padStart(2,'0');
  const dir=(code===511?root:'outputs/gf811/')+'series/source/houses/'+name;
  const {plan,project}=loadHouse({id:name,dir});
  const key=JSON.stringify(plan.pts.map(pt=>pt.map(x=>+x.toFixed(6))));
  return {id:code+'-'+name,key,project,split:'hold'};
 });
}

export function plan(mode){
 const old=dataset(true);
 if(mode==='learn')return old.filter(v=>['train','dev'].includes(v.split));
 if(mode==='menu')return sample().filter(x=>/^(461|481|491)-/.test(x.id)).map(x=>({...x,split:mode}));
 assert.equal(mode,'hold');
 const seen=new Set([...old,...reserve(),...series(501)].map(v=>v.key));
 return series(511).filter(({key,id})=>{
  if(seen.has(key)){console.log('duplicate',id);return false}
  seen.add(key);
  return true;
 });
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [mode,part=0,total=1]=process.argv.slice(2);
 for(const [i,item] of plan(mode).entries()){
  if(i%Number(total)!==Number(part))continue;
  const folder=root+item.split,file=folder+'/'+item.id+'.json';
  mkdirSync(folder,{recursive:true});
  const doc=draw(item);
  writeFileSync(file+'.tmp',JSON.stringify(doc));
  renameSync(file+'.tmp',file);
  console.log(item.id,doc.samples.length,doc.samples.flatMap(s=>s.rows).length);
 }
}
