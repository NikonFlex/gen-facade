import assert from 'node:assert/strict';
import {existsSync,mkdirSync,readFileSync,renameSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {findRoom} from '../gf5/geometry.mjs';
import {preview} from '../gf88/scan.mjs';
import {otherRooms} from '../gf811/menu.mjs';
import {openHouse,row} from '../gf9/data.mjs';
import {livingWalls,projectFor,trial} from './groups.mjs';

export const root='outputs/gf91/';
export const read=file=>JSON.parse(readFileSync(root+file));
const themes={plaster:3,brick:7,wood:17};

export function catalogue(material){
 assert(Object.hasOwn(themes,material));
 return [[10,0],[20,0],[30,0],[0,10],[0,20]].flatMap(([dw,up])=>
  [0,1,2,3].map(scope=>({dw,up,scope,material,theme:themes[material]})));
}

function inventory(state){
 const {fixed,level,rooms}=state.ctx.project.input;
 const lux=state.ctx.baseCtx.rec.lux;
 return fixed.flatMap((xs,w)=>xs.flatMap((o,i)=>{
  if(o.kind!=='window')return [];
  const room=findRoom(rooms,level,w,o);
  const decor=state.before.decor.parts.filter(d=>d.wall===w&&d.opening===i);
  const rel=lux[room.id]/state.base.lux;
  return [{o,w,i,room,rel,decor:new Set(decor.map(d=>d.id))}];
 }));
}

function exposure(windows,project){
 const areas=new Map();
 for(const {o,w,i,room,rel} of windows){
  if(room.use!=='living')continue;
  const v=project.input.fixed[w][i];
  const a=areas.get(room.id)??{rel,before:0,after:0};
  a.before+=o.width*(o.t-o.b);
  a.after+=v.width*(v.t-v.b);
  areas.set(room.id,a);
 }
 const ratios=[...areas.values()].map(({rel,before,after})=>rel*after/before);
 return 100*(Math.min(...ratios)-1);
}

function localFeatures(windows,p){
 const changed=windows.filter(({o,w,i})=>{
  const v=p.input.fixed[w][i];
  return o.t!==v.t||o.width!==v.width;
 });
 assert(changed.length);
 const target=changed.filter(n=>n.room.use==='living');
 const area=nodes=>nodes.reduce((s,{o})=>s+o.width*(o.t-o.b),0);
 const total=area(windows.filter(n=>n.room.use==='living'));
 const decorCount=id=>changed.filter(n=>n.decor.has(id)).length;
 const mixed=changed.filter(n=>windows.some(m=>m.w===n.w&&!changed.includes(m)));
 return [changed.length,target.length,new Set(changed.map(n=>n.w)).size,
  area(target)/total,exposure(windows,p),mixed.length,decorCount(41),decorCount(47),
  Math.max(...changed.map(n=>n.decor.size)),Math.min(...target.map(n=>n.rel)),
  Math.max(...target.map(n=>n.rel)),Math.max(...changed.map(n=>n.o.width)),
  Math.min(...changed.map(n=>n.o.t-n.o.b))];
}

function features(state,windows,a,p){
 const {before,ctx}=state,base=ctx.project;
 const v=preview(base,p,before.walls.map(w=>w.length),5);
 const outside=otherRooms(base,p);
 if(a.scope!==1)assert.equal(outside.length,0);
 const x=[a.dw,a.up,...[0,1,2,3].map(i=>+(i===a.scope)),outside.length,
  v.projected,v.edge,v.clear,v.lintel,v.aspect,v.gap,v.grid,v.heads,v.glass,v.delta,
  Math.min(0,v.clear),Math.min(0,v.lintel-.34),Math.min(0,v.aspect),
  Math.min(0,v.gap-.38),Math.min(0,v.edge-.45),...localFeatures(windows,p)];
 assert(x.every(Number.isFinite));
 return x;
}

export function describe(state){
 const aliases=new Map(),windows=inventory(state);
 const groups=catalogue('plaster').map((a,i)=>{
  const p=projectFor(state,a);
  const key=JSON.stringify(p.input);
  if(!aliases.has(key))aliases.set(key,i);
  return {dw:a.dw,up:a.up,scope:a.scope,alias:aliases.get(key),x:features(state,windows,a,p)};
 });
 const {ctx,before:h,base:b}=state;
 const c=ctx.project.input;
 const context=[c.width,c.depth,c.level,c.floors,h.walls.length,h.decor.parts.length,
  c.neighbours.length,b.lux,b.privateRays,b.mainShare,b.contrast??-1,b.a,
  ...['base','entry','plain'].map(v=>+(c.finish===v)),windows.length];
 assert(context.every(Number.isFinite));
 return {base:row(b),walls:livingWalls(state),context,groups};
}

export function sample(state,material,measure=trial){
 const cache=new Map();
 return catalogue(material).map(a=>{
  const key=JSON.stringify(projectFor(state,a).input);
  if(!cache.has(key))cache.set(key,row(measure(state,a)));
  return cache.get(key);
 });
}

export function write(name,data){
 const path=root+name;
 assert(!existsSync(path));
 writeFileSync(path+'.part',JSON.stringify(data),{flag:'wx'});
 renameSync(path+'.part',path);
}

function scan(item,split){
 const state=openHouse(item),doc=describe(state);
 if(split==='train'){
  const prior=JSON.parse(readFileSync('outputs/gf9/train/'+item.id+'.json'));
  assert.deepEqual(doc.base,prior.base);
  doc.outcomes=Object.fromEntries(Object.keys(themes).map(m=>[m,sample(state,m)]));
 }
 write(split+'/'+item.id+'.json',{id:item.id,key:item.key,...doc});
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [split,part='0',total='1',count='1000']=process.argv.slice(2);
 assert(['train','test'].includes(split));
 mkdirSync(root+split,{recursive:true});
 for(const [i,item] of read(split+'.json').slice(0,+count).entries()){
  if(i%+total!==+part||existsSync(root+split+'/'+item.id+'.json'))continue;
  const start=Date.now();
  scan(item,split);
  console.log(item.id,Date.now()-start);
 }
}
