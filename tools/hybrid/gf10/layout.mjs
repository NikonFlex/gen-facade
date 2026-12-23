import {isDeepStrictEqual as same} from 'node:util';
import {generate} from '../fresh/synth/core.mjs';
import {catalogue,checkGrid} from '../fresh/arch37/catalogue.mjs';
import {findRoom,roundMeters,windowRole} from '../gf5/geometry.mjs';
import {isRefusalError} from '../gf6/engine.mjs';

const win=o=>o.kind==='window';
const doors=fixed=>fixed.map(xs=>xs.filter(o=>!win(o)));
const eps=1e-6;
const modes=['balanced','open','quiet'];
const rhythms=['regular','paired'];
// Width and head increments (cm), and whether all room roles share the head change.
const profiles=[[0,10,1],[20,0,0],[10,10,1],[30,0,0],[0,20,1],[10,0,0],
 [20,10,1],[0,15,1],[0,10,0],[10,15,1],[40,0,0],[0,0,0]];
export const LIMIT=12;

export function blank(source){
 const {fixed,...rest}=source;
 const input=structuredClone({...rest,composition:'balanced',rhythm:'regular',order:'observe',
  fixed:null,decor:null,material:'plaster',theme:3,colors:{}});
 return {input,doors:structuredClone(doors(fixed))};
}

function node(input,o,i){
 const zone=findRoom(input.rooms,input.level,i,o);
 return {o,zone,role:windowRole(zone.use)};
}

// Width is common per room role, and shared across storeys on aligned axes.
function activeRoles(walls){
 const active=new Set(['living']);
 for(let pass=0;pass<2;pass++)for(const row of walls)for(const a of row){
  if(!active.has(a.role))continue;
  for(const b of row)if(Math.abs(a.o.u-b.o.u)<eps)active.add(b.role);
 }
 return active;
}

function apply(input,fixed,[width,raise,all]){
 const result=structuredClone(fixed);
 const walls=result.map((xs,i)=>xs.filter(win).map(o=>node(input,o,i)));
 const active=activeRoles(walls);
 for(const {o,role} of walls.flat()){
  if(active.has(role))o.width=roundMeters(o.width+width/100);
  if(all||role==='living')o.t=roundMeters(o.t+raise/100);
 }
 return result;
}

function traits(input,fixed){
 const {level,rooms}=input;
 const areas=new Map();
 let gap=10,edge=10,clear=10,lintel=10,sum=0;
 const nodes=[];
 for(const [i,xs] of fixed.entries())for(const o of xs.filter(win)){
  const {zone,role}=node(input,o,i);
  const area=o.width*(o.t-o.b);
  if(role==='living')areas.set(zone.id,(areas.get(zone.id)??0)+area);
  sum+=area;
  nodes.push({o,role});
  clear=Math.min(clear,o.u-o.width/2-zone.from,zone.to-o.u-o.width/2);
  const length=Math.max(...rooms.filter(r=>r.wall===i).map(r=>r.to));
  edge=Math.min(edge,o.u-o.width/2,length-o.u-o.width/2);
  lintel=Math.min(lintel,level*zone.floor-o.t);
  for(const p of xs)if(p!==o&&Math.floor(p.b/level)===zone.floor-1)
   gap=Math.min(gap,Math.abs(p.u-o.u)-(p.width+o.width)/2);
 }
 const living=nodes.filter(n=>n.role==='living');
 if(!living.length||gap<.38-eps||lintel<.34-eps)return null;
 const ratios=rooms.filter(r=>r.use==='living').map(r=>(areas.get(r.id)??0)/r.floorArea);
 return [gap,edge,clear,lintel,nodes.length,living.length,sum,Math.min(...ratios),
  living[0].o.width,living[0].o.t-living[0].o.b,level,input.floors??1,rooms.length];
}

function proposal(input,fixed,profile){
 const result=apply(input,fixed,profile);
 try{
  checkGrid(result);
  const x=traits(input,result);
  if(x)return {fixed:result,x:[...x,...profile],profile};
 }catch(error){
  if(!isRefusalError(error))throw error;
 }
}

export function programs(input,fixed){
 return profiles.map(p=>proposal(input,fixed,p)).filter(Boolean);
}

function templates(lib,plan){
 const {input}=plan;
 const order=input.roof==='gable'?'gable':'entry';
 const choices=[input,...modes.flatMap(composition=>rhythms.map(rhythm=>
  ({...input,composition,rhythm,order})))];
 const unique=new Map();
 for(const [index,c] of choices.entries()){
  try{
   const fixed=catalogue(generate(lib,structuredClone(c)));
   if(!same(doors(fixed),plan.doors))continue;
   const key=JSON.stringify(fixed);
   if(!unique.has(key))unique.set(key,{fixed,index});
  }catch(e){
   if(!isRefusalError(e))throw e;
  }
 }
 return [...unique.values()];
}

// A second exposure is possible when a living room spans two walls but
// the grammar omitted one. Try an opening centred on that unused segment.
function extra(input,fixed){
 const {rooms,level}=input;
 for(const z of rooms.filter(r=>r.use==='living')){
  const row=fixed[z.wall],floor=(z.floor-1)*level;
  if(row.some(o=>o.b>=floor&&o.b<floor+level&&o.u>=z.from&&o.u<=z.to))continue;
  const source=fixed.flatMap((xs,i)=>xs.filter(win).filter(o=>
   node(input,o,i).zone.id===z.id))[0];
  if(!source||source.width+.8>z.to-z.from)continue;
  const u=(Math.round(10*(z.from+z.to-source.width))+10*source.width)/20;
  const next=structuredClone(fixed);
  next[z.wall].push({...source,u});
  return next;
 }
}

export function draw(lib,plan){
 const options=new Map(),sets=[];
 for(const {fixed,index} of templates(lib,plan)){
  try{
   const list=programs(plan.input,fixed);
   const more=extra(plan.input,fixed);
   if(more)list.splice(2,0,...programs(plan.input,more).slice(0,2).map(p=>({...p,extra:true})));
   sets.push(list.map(p=>({...p,index})));
  }catch(error){
   if(!isRefusalError(error))throw error;
  }
 }
 for(let i=0;i<Math.max(0,...sets.map(s=>s.length));i++)for(const set of sets){
  const item=set[i];
  if(!item)continue;
  const key=JSON.stringify(item.fixed);
  if(!options.has(key))options.set(key,item);
  if(options.size===LIMIT)return [...options.values()];
 }
 return [...options.values()];
}
