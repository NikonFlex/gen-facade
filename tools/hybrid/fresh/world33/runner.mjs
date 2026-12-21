import {readFileSync} from 'node:fs';
import {isDeepStrictEqual as same} from 'node:util';
import {createHash} from 'node:crypto';
import {load,cases} from './cases.mjs';
import {scene} from './scene.mjs';

const [command,site]=process.argv.slice(2);
const config=load(site);
const run=(kind,value)=>scene(config.lib,config.cards,kind,value);
const sha=s=>createHash('sha256').update(s).digest('hex');
function audit({id,kind,data,back}){
 if(!same(data,back))throw Error(id+' · подмена входа');
 const a=run(kind,data),b=run(kind,back);
 if(!same(a.observed,b.observed)||a.svg!==b.svg)throw Error(id+' · изменена сцена или лист');
 const {garden,neighbours,house,mode}=a.observed;
 if(id.startsWith('decor-')&&!house.applied.includes(Number(id.slice(6))))throw Error(id+' · код не применён');
 return {id,mode,applied:house.applied,neighbours:neighbours.length,steps:garden?.steps,
  svg:sha(a.svg),scene:sha(serialize(a.observed))};
}
function experiment(){
 const {lib,cards}=config,base=lib.context29['8-4'],p={...base,yard:{...base.yard,row:2}};
 const [withB,withoutB]=[p,{...p,input:{...p.input,neighbours:[]}}].map(
  d=>scene(lib,cards,'G1',d).observed);
 if(!same(withB.plan,withoutB.plan)||!same(withB.geometry.walls,withoutB.geometry.walls)||
  withB.garden.sunWithoutNeighbours!==withoutB.garden.sun||withB.garden.sun>=withoutB.garden.sun)
  throw Error('Разошлись контрольные условия опыта с соседом');
 return {place:withB.garden.row,retreat:withB.plan.zones.retreat,withB:withB.garden.sun,
  withoutB:withoutB.garden.sun,neighbours:withB.neighbours};
}
function serialize(value){
 return JSON.stringify(value,(_,v)=>{
  if(typeof v==='number'&&!Number.isFinite(v))throw Error('Нечисловое значение в результате');
  return v;
 });
}
function output(value){
 process.stdout.write(serialize(value)+'\n');
}
try{
 if(command==='cases')output(cases(site,config));
 else if(command==='experiment')output(experiment());
 else if(command==='single'){
  const {kind,data}=JSON.parse(readFileSync(0,'utf8'));
  output(run(kind,data).observed);
 }else if(command==='audit'){
  for(const item of JSON.parse(readFileSync(0,'utf8'))){
   try{output(audit(item))}
   catch(e){output({id:item.id,error:e.message})}
  }
 }else throw Error('Неизвестная команда');
}catch(e){
 process.stderr.write(e.message+'\n');
 process.exitCode=1;
}
