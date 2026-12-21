import {readFileSync,writeFileSync} from 'node:fs';
import {load} from '../world33/cases.mjs';
import {slots,score,choose,releaseCheck} from './series.mjs';
import {build,config} from './candidate.mjs';

const [source,previous,dir,part,start]=process.argv.slice(2);
const jobs=start?(await import('./schedule.mjs')).schedule(slots,start):slots;
const {lib}=load(source);
const read=name=>JSON.parse(readFileSync(name,'utf8'));
const write=(name,value)=>writeFileSync(name,JSON.stringify(value),{flag:'wx'});
const past=read(previous+'/projects.json').map(r=>r.signature);
const index=new Set(past),used=[],log=[];
function select(slot,cache=[]){
 const attempts=[],found=[],path=dir+'/'+slot.id+'.json';
 for(let i=0;i<config.budget&&found.length<config.target;i++){
  const seed=slot.seed+i;
  let data=cache[i];
  if(!data){
   try{data=build(lib,slot,i)}
   catch(error){
    if(error.name!=='Error')throw error;
    data={error:error.message,seed};
   }
   cache.push(data);
  }
  if(seed!==data.seed)throw Error('Неверное зерно');
  const signature=data.row?.signature;
  if(data.error)attempts.push({seed,error:data.error});
  else if(index.has(signature)||found.some(v=>v.row.signature===signature))
   attempts.push({seed,error:'Повтор объёма'});
  else{
   found.push(data);
   attempts.push({seed,signature,score:score(data.row,used,true),evidence:data.evidence});
  }
 }
 console.log(slot.id,found.length,attempts.length,attempts.find(a=>a.error)?.error??'');
 if(part!=='finish')return write(path,cache);
 if(!found.length)throw Error('Дефицит '+slot.id+' '+JSON.stringify(attempts.slice(0,3)));
 const rows=found.map(v=>v.row);
 const winner=found[choose(rows,used,true)],control=found[choose(rows,used,false)];
 index.add(winner.row.signature);
 used.push({...winner.row,alternate:slot.alternate});
 log.push({id:slot.id,seed:winner.seed,control:control.seed,attempts});
 write(dir+'/'+slot.id+'-pick.json',winner);
}
if(part==='finish'){
 for(const slot of jobs)select(slot,read(dir+'/'+slot.id+'.json'));
 releaseCheck(used);
 write(dir+'/report.json',{config,past,log,training:false});
}else{
 const [i,n]=part.split('/').map(Number);
 jobs.forEach((s,j)=>{if((j>>1)%n===i)select(s)});
}
