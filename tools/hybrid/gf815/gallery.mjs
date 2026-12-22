import assert from 'node:assert/strict';
import {writeFileSync,readFileSync} from 'node:fs';
import {catalog21} from '../fresh/synth/registry21.mjs';
import {generate} from '../fresh/synth/core.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {menu} from '../gf811/menu.mjs';
import {items,root} from './scan.mjs';
import {raster} from './eyes.mjs';

function pictures(before,h,wall){
 const box=[Math.ceil(before.walls[wall].length*40)+40,Math.ceil(before.c.level*before.c.floors*40)+40];
 return {wall,box,left:raster(before,wall,box),right:raster(h,wall,box)};
}

function change(o,coords){
 const [u,b,t,width]=coords[o.wall][o.index];
 return [u-o.u,b-o.b,t-o.t,width-o.width].map(v=>+(100*v).toFixed(3));
}

function view(item,jobs){
 const doc=read(root+'test/'+item.id+'.json');
 const before=generate(lib,structuredClone(item.project.input));
 const {options}=menu(item);
 const picks=new Set(jobs.flatMap(j=>Object.values(j.methods).map(r=>r.pick)));
 const actions={};
 for(const a of doc.actions){
  const deltas=doc.nodes.map(o=>change(o,a.x.coords));
  const affected=deltas.flatMap((v,i)=>v.some(n=>n!==0)?[i]:[]);
  actions[a.code]={affected,deltas,lux:a.result.lux,garden:a.result.garden,outside:a.outside};
 }
 actions[0]={affected:[],deltas:[],lux:doc.base.lux,garden:doc.base.garden,outside:[]};
 for(const code of picks){
  const a=actions[code];
  const h=code?generate(lib,structuredClone(options.get(code).project.input)):before;
  const wall=doc.nodes[a.affected[0]??0].wall;
  a.frame=pictures(before,h,wall);
 }
 return {id:doc.id,nodes:doc.nodes,edges:doc.edges,actions,base:doc.base};
}

const jobs=read(root+'jobs.json'),report=read(root+'results.json'),probe=read(root+'probe.json');
const houses={};
if(process.argv.includes('--reuse'))Object.assign(houses,read(root+'views.json'));
else{
 for(const item of items('test')){
  houses[item.id]=view(item,jobs.filter(j=>j.id===item.id));
  console.log(item.id);
 }
 writeFileSync(root+'views.json',JSON.stringify(houses));
}
assert.equal(Object.keys(houses).length,48);
if(process.argv.includes('--views'))process.exit(0);
const labels=new Map(catalog21.map(([id,,,label])=>[id,label]));
const changes={lost:'Убрано',added:'Добавлено',shutter:'Близко к углу'};
for(const h of Object.values(houses)){
 const doc=read(root+'test/'+h.id+'.json');
 for(const a of doc.actions){
  if(a.result.reason!=='декор')continue;
  const details=a.result.flags.map(({kind,id,wall})=>{
   assert(labels.has(id)&&changes[kind]);
   return changes[kind]+' · '+labels.get(id)+' (стена '+wall+')';
  });
  h.actions[a.code].details=[...new Set(details)].join(', ');
 }
}
const data=JSON.stringify({jobs,houses,report,probe:probe.summary}).replaceAll('<','\\u003c');
const page=readFileSync(new URL('./page.html',import.meta.url),'utf8');
writeFileSync(root+'index.html',page.replace('/*DATA*/',()=>data));
