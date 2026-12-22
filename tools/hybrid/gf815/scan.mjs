import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {generate} from '../fresh/synth/core.mjs';
import {peakOf} from '../fresh/synth/pediment.mjs';
import {findRoom} from '../gf5/geometry.mjs';
import {loadHouse} from '../gf5/measure.mjs';
import {createContext} from '../gf8/engine.mjs';
import {save} from '../gf82/run.mjs';
import {dataset,lib,read,evaluate} from '../gf88/scan.mjs';
import {reserve} from '../gf89/scan.mjs';
import {reporter} from '../gf89/detail.mjs';
import {screen} from '../gf810/menu.mjs';
import {menu} from '../gf811/menu.mjs';
import {decorFlags} from '../gf811/decor.mjs';
import {series} from '../gf813/render.mjs';

export const root='outputs/gf815/';
const near=(x,y,tol=0)=>Math.abs(x-y)<=tol+1e-7;
export function topology(nodes,tol){
 const edges={axis:[],mirror:[],neighbour:[],room:[],size:[],wall:[]};
 for(const [i,a] of nodes.entries())for(let j=i+1;j<nodes.length;j++){
  const b=nodes[j],pair=[i,j];
  if(a.room===b.room)edges.room.push(pair);
  if(near(a.width,b.width)&&near(a.height,b.height))edges.size.push(pair);
  if(a.wall!==b.wall)continue;
  edges.wall.push(pair);
  if(a.floor!==b.floor){
   if(near(a.u,b.u,tol))edges.axis.push(pair);
   continue;
  }
  if(a.axes.some(x=>near(x,(a.u+b.u)/2,tol)))edges.mirror.push(pair);
  const between=n=>n.wall===a.wall&&n.floor===a.floor&&(a.u-n.u)*(b.u-n.u)<0;
  if(!nodes.some(between))edges.neighbour.push(pair);
 }
 return edges;
}

function describe(item,h){
 const {rooms,level,fixed,roles}=item.project.input;
 const nodes=fixed.flatMap((xs,wall)=>xs.flatMap((o,index)=>{
  if(o.kind!=='window')return [];
  const w=h.walls[wall],r=findRoom(rooms,level,wall,o);
  const axes=[w.length/2,xs.find(x=>x.kind==='entry')?.u,peakOf(w)].filter(Number.isFinite);
  return [{...o,wall,index,room:r.id,use:r.use,floor:r.floor,length:w.length,role:roles[wall],
   area:r.floorArea,from:r.from,to:r.to,height:o.t-o.b,axes}];
 }));
 return {nodes,edges:topology(nodes,h.r.axisTolerance)};
}

export function guard(base,result,flags){
 if(!result.ok){assert.ok(result.reason);return result}
 assert.equal(result.flags.length,base.flags.length);
 if(flags.length)return {ok:false,reason:'декор',flags};
 const lost=result.flags.flatMap((f,i)=>f===false&&base.flags[i]!==false?[i]:[]);
 return lost.length?{ok:false,reason:'рекомендации',lost}:result;
}

export function selectFresh(items,seen){
 return items.filter(({key})=>{
  if(seen.has(key))return false;
  seen.add(key);
  return true;
 });
}

function houses(n){
 return Array.from({length:48},(_,i)=>{
  const name='h'+String(i+1).padStart(2,'0');
  const dir='outputs/gf'+(n===521?'814':'815')+'/series/source/houses/'+name;
  const house=loadHouse({id:name,dir});
  const pts=house.plan.pts.map(pt=>pt.map(x=>+x.toFixed(6)));
  const widths=pts.map(([x,y],j)=>{
   const [u,v]=pts[(j+1)%pts.length];
   return Math.hypot(u-x,v-y);
  });
  return {id:n+'-'+name,key:JSON.stringify(pts),project:house.project,house,widths,split:'test'};
 });
}

export function items(mode){
 if(mode==='learn')return dataset().filter(item=>['train','dev'].includes(item.split));
 assert.equal(mode,'test');
 const seen=new Set([...dataset(true),...reserve(),...series(501),...series(511),...houses(521)].map(d=>d.key));
 return selectFresh(houses(531),seen);
}

export function judge(ctx,option,before,notes){
 const result=notes(option.project,evaluate(ctx,option.project));
 const flags=[];
 if(result.ok){
  const h=generate(lib,structuredClone(option.project.input));
  assert.deepEqual(screen(before,{input:{fixed:h.walls.map(w=>w.openings)}}),[]);
  flags.push(...decorFlags(before,h));
 }
 return guard(ctx.base,result,flags);
}

export function prepare(item){
 const before=generate(lib,structuredClone(item.project.input));
 const {options,rejected}=menu(item);
 const ctx=createContext(lib,item.house);
 const base=evaluate(ctx,item.project);
 assert.ok(base.ok&&base.hash===ctx.base.hash&&base.lux>0);
 const notes=reporter(item.project);
 const actions=[...options.values()].filter(o=>o.modes.includes('linked'));
 assert.ok(actions.length);
 const check=opt=>judge({...ctx,base:{...ctx.base,flags:base.flags}},opt,before,notes);
 return {actions,check,base,before,rejected};
}

function scan(item){
 const {id,key,split}=item;
 const {actions,check,base,before,rejected}=prepare(item);
 const graph=describe(item,before);
 const results=actions.map(opt=>{
  const {project,...preview}=opt;
  return {...preview,result:check(opt)};
 });
 return {id,key,split,base,...graph,rejected,actions:results};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [mode,part=0,total=1]=process.argv.slice(2);
 for(const [i,item] of items(mode).entries()){
  if(i%Number(total)!==Number(part))continue;
  const dir=root+item.split,file=dir+'/'+item.id+'.json';
  mkdirSync(dir,{recursive:true});
  if(existsSync(file)){assert.equal(read(file).key,item.key);continue}
  const doc=scan(item);
  save(file,doc);
  console.log(item.id,doc.actions.length,doc.actions.filter(a=>a.result.ok).length);
 }
}
