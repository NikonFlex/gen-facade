import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {generate} from '../fresh/synth/core.mjs';
import {save} from '../gf82/run.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {items} from '../gf815/scan.mjs';
import {raster} from '../gf815/eyes.mjs';
import {fresh,root} from './scan.mjs';
import {FIRST} from './menu.mjs';

export function changed(nodes,a){
 const out=new Set();
 for(const o of nodes){
  const [u,b,t,w]=a.x.coords[o.wall][o.index];
  if(Math.abs(o.u-u)+Math.abs(o.b-b)+Math.abs(o.t-t)+Math.abs(o.width-w)>1e-7)out.add(o.wall);
 }
 return [...out];
}

export function reconstruct(project,a){
 const p=structuredClone(project);
 p.yard.garden='3';
 p.input.fixed.forEach((xs,i)=>xs.forEach((o,j)=>{
  [o.u,o.b,o.t,o.width]=a.x.coords[i][j];
 }));
 return p;
}

function sample(doc){
 // Prefer an admissible sill edit, otherwise a top edit. Do not rank by lux.
 const options=doc.actions.filter(a=>a.result.ok&&changed(doc.nodes,a).length);
 const weight=a=>4*Number(a.x.down!==0)+2*Number(a.x.up!==0)+Number(a.code>=FIRST);
 return options.sort((a,b)=>weight(b)-weight(a)).slice(0,1);
}

function frames(item,selected){
 const {id,split,project}=item;
 const doc=read(root+split+'/'+id+'.json');
 const codes=selected&&new Set(selected.flatMap(j=>Object.values(j.methods).map(r=>r.pick)));
 const actions=codes?doc.actions.filter(a=>codes.has(a.code)):sample(doc);
 const before=generate(lib,structuredClone(project.input));
 const walls={},shots={};
 const primary=new Set(selected?.map(j=>j.methods.graph.pick));
 function source(i){
  if(walls[i])return walls[i];
  const box=[40+Math.ceil(before.walls[i].length*40),40+Math.ceil(before.c.level*before.c.floors*40)];
  return walls[i]={box,left:raster(before,i,box)};
 }
 for(const a of actions){
  assert(a.result.ok);
  const keys=changed(doc.nodes,a);
  if(!keys.length)continue;
  const after=generate(lib,reconstruct(project,a).input);
  shots[a.code]={};
  const shown=selected?(primary.has(a.code)?keys:keys.slice(0,1)):keys.slice(0,2);
  for(const w of shown){
   const f=source(w);
   shots[a.code][w]=raster(after,w,f.box);
   assert.notEqual(f.left,shots[a.code][w]);
  }
 }
 if(selected)source(doc.nodes.find(o=>o.use==='living').wall);
 return {id,split,walls,shots};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [mode,shard=0,count=1]=process.argv.slice(2);
 assert(['learn','test'].includes(mode));
 const test=mode==='test',jobs=test?read(root+'jobs.json'):null;
 for(const [index,item] of (test?fresh():items(mode)).entries()){
  if(index%+count!==+shard)continue;
  const dir=root+'images/'+item.split,file=dir+'/'+item.id+'.json';
  if(existsSync(file))continue;
  mkdirSync(dir,{recursive:true});
  const data=frames(item,jobs?.filter(j=>j.id===item.id));
  save(file,data);
  console.log(item.id,Object.keys(data.walls).length);
 }
}
