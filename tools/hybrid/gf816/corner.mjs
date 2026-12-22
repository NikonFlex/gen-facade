import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {findRoom,roundMeters} from '../gf5/geometry.mjs';
import {save} from '../gf82/run.mjs';
import {read} from '../gf88/scan.mjs';
import {screen} from '../gf810/menu.mjs';
import {items,prepare} from '../gf815/scan.mjs';
import {root} from './scan.mjs';
import {reconstruct} from './frames.mjs';
import {optimum} from './limits.mjs';

export function translation(intervals,edges){
 const lo=Math.ceil(Math.max(...intervals.map(([l],i)=>l-edges[i][0]))*20-1e-6);
 const hi=Math.floor(Math.min(...intervals.map(([,r],i)=>r-edges[i][1]))*20+1e-6);
 return lo>hi?null:Math.max(lo,Math.min(hi,0))/20;
}

function repair(h,p){
 const {level,rooms}=h.c;
 for(const w of h.walls){
  const row=p.input.fixed[w.index];
  const windows=row.flatMap((o,i)=>o.kind==='window'?[i]:[]);
  for(const ids of Object.values(Object.groupBy(windows,i=>w.openings[i].u))){
   const intervals=ids.map(i=>{
    const room=findRoom(rooms,level,w.index,w.openings[i]);
    return [Math.max(room.from,w.margins[0]),Math.min(room.to,w.length-w.margins[1])];
   });
   const edges=ids.map(i=>[row[i].u-row[i].width/2,row[i].u+row[i].width/2]);
   const shift=translation(intervals,edges);
   if(shift===null)return null;
   for(const i of ids)row[i].u=roundMeters(row[i].u+shift);
  }
 }
 return p;
}

function rescue(item,doc){
 const {before,check,base}=prepare(item);
 assert.deepEqual(doc.base,base);
 const key=p=>JSON.stringify(p.input.fixed);
 const seen=new Set(doc.actions.map(o=>key(reconstruct(item.project,o))));
 const trials=[],refused={};
 const reject=reason=>{refused[reason]=(refused[reason]??0)+1};
 for(const a of doc.actions.filter(x=>x.result.reason==='Отступ от угла')){
  const project=repair(before,reconstruct(item.project,a));
  if(!project){reject('нет общего сдвига');continue}
  if(seen.has(key(project))){reject('повтор');continue}
  seen.add(key(project));
  const issues=screen(before,project);
  if(issues.length){reject(issues[0].rule);continue}
  const result=check({project});
  trials.push({from:a.code,code:2000+trials.length,result,fixed:project.input.fixed});
 }
 const augmented={...doc,actions:doc.actions.concat(trials)};
 const scores=[5,10,15].map(target=>({
  target,before:optimum(doc,target,doc.actions.length),
  after:optimum(augmented,target,augmented.actions.length)
 }));
 return {id:item.id,trials,refused,scores};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const rows=[];
 for(const item of items('test')){
  const doc=read(root+'diagnosis/'+item.id+'.json');
  if(doc.actions.some(o=>o.result.reason==='Отступ от угла'))rows.push(rescue(item,doc));
 }
 save(root+'corner.json',rows);
 console.log(rows.length,rows.flatMap(r=>r.trials).length);
}
