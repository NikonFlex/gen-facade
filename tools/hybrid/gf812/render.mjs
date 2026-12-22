import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdirSync,writeFileSync,renameSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {Constraint,generate,elevation21} from '../fresh/synth/core.mjs';
import {loadHouse} from '../gf5/measure.mjs';
import {dataset,lib,proposals,read} from '../gf88/scan.mjs';
import {reserve} from '../gf89/scan.mjs';
import {fresh} from '../gf811/worker.mjs';

const root='outputs/gf812/';
export function aligned(xs,level){
 const out=[];
 for(const [i,a] of xs.entries())for(const [j,b] of xs.entries()){
  if(j<=i||a.kind!=='window'||b.kind!=='window')continue;
  if(Math.floor(a.b/level)===Math.floor(b.b/level)&&Math.abs(a.t-b.t)<1e-6)out.push([i,j]);
 }
 return out;
}

export function crop(svg,o){
 const box=/viewBox="[^"]+"/;
 assert.match(svg,box);
 // Include the left jamb even on wide windows. Only the original opening sets the frame.
 return svg.replace(box,'viewBox="'+[o.u-o.width/2-.35,-o.t-.6,1.2,1.2].join(' ')+'"');
}

function frames(h,w,source,pair){
 const svg=elevation21(h,h.walls[w]);
 return pair.map(i=>execFileSync('rsvg-convert',['-w','48','-h','48','-b','white'],{
  input:crop(svg,source[i])
 }).toString('base64'));
}

export function edits(base,w,[a,b]){
 const out=[];
 function add(name,fn){
  const input=structuredClone(base);
  fn(input.fixed[w][a],input.fixed[w][b],input);
  out.push({name,input});
 }
 for(const cm of [10,-10,20,-20]){
  add('single'+cm,(x,y)=>{(Math.abs(cm)===10?x:y).t+=cm/100});
  add('both'+cm,(x,y)=>{x.t+=cm/100;y.t+=cm/100});
 }
 add('width',x=>{x.width+=.1});
 add('palette',(x,y,p)=>{p.theme=p.theme===7?8:7;p.colors={}});
 add('decor',(x,y,p)=>{p.decor={...p.decor,items:[]}});
 return out;
}

export function stress(base,w,[a,b]){
 const out=[];
 for(const cm of [15,30])for(const indices of [[b],[a,b]]){
  const input=structuredClone(base);
  for(const i of indices){
   input.fixed[w][i].width+=.1;
   input.fixed[w][i].t+=cm/100;
  }
  out.push({name:'joint'+cm+'-'+indices.length,input});
 }
 return out;
}

function example(source,variant,where,pair){
 const {w,xs}=where;
 const {name,input}=variant;
 let h;
 try{h=generate(lib,structuredClone(input))}
 catch(e){
  if(!(e instanceof Constraint)||name==='replay')throw e;
  return {name,skip:e.message};
 }
 const ys=h.walls[w].openings;
 assert.equal(xs.length,ys.length);
 const target=pair.map(i=>{
  assert.equal(ys[i].kind,'window');
  assert.equal(ys[i].t,input.fixed[w][i].t);
  return Math.round((ys[i].t-xs[i].t)*100);
 });
 const after=frames(h,w,xs,pair);
 if(name!=='replay'&&source.every((v,i)=>v===after[i])&&target.every(x=>x===0))
  return {name,skip:'unchanged'};
 return {name,target,after};
}

function draw(item,replay){
 const {project:{input},key,id}=item;
 const base=generate(lib,structuredClone(input));
 const samples=[];
 for(const [w,xs] of input.fixed.entries()){
  if(replay&&w!==replay.wall-1)continue;
  const pairs=aligned(xs,input.level);
  for(const pair of replay?pairs:pairs.slice(0,1)){
   const source=frames(base,w,xs,pair);
   const options=replay?[{name:'replay',input:proposals(item.project,item.widths).get(replay.code).input}]:edits(input,w,pair);
   if(id.startsWith('501-'))options.push(...stress(input,w,pair));
   const rows=options.map(v=>example(source,v,{w,xs},pair));
   samples.push({wall:w+1,pair:pair.map(i=>i+1),source,rows});
  }
  if(!replay&&samples.length===2)break;
 }
 return {id,key,samples,group:replay?.group};
}

function holdout(items){
 const seen=new Set([...items,...fresh()].map(x=>x.key)),out=[];
 for(let i=25;i<=48;i++){
  const name='h'+i;
  const house=loadHouse({id:name,dir:'outputs/gf811/series/source/houses/'+name});
  const key=JSON.stringify(house.plan.pts.map(pt=>pt.map(x=>+x.toFixed(6))));
  if(seen.has(key)){console.log('duplicate',name);continue}
  seen.add(key);
  out.push({id:'501-'+name,key,project:house.project});
 }
 return out;
}

function plan(mode){
 const items=[...dataset(true),...reserve()];
 const replay=read('outputs/gf811/blind/key.json');
 if(mode==='exam')return [
  ...holdout(items).map(item=>({item,split:'hold'})),
  ...replay.map(r=>({item:items.find(x=>x.id===r.id),split:'replay',replay:r}))
 ];
 assert.equal(mode,'learn');
 return items.filter(x=>['train','dev'].includes(x.split)&&!replay.some(r=>r.id===x.id))
  .map(item=>({item,split:item.split}));
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [mode,part='0',total='1']=process.argv.slice(2);
 for(const [i,{item,split,replay}] of plan(mode).entries()){
  if(i%Number(total)!==Number(part))continue;
  const dir=root+split, file=dir+'/'+item.id+'.json';
  mkdirSync(dir,{recursive:true});
  const data={split,...draw(item,replay)};
  writeFileSync(file+'.tmp',JSON.stringify(data));
  renameSync(file+'.tmp',file);
  console.log(item.id,data.samples.length);
 }
}
export {draw};
