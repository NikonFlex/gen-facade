import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {generate} from '../fresh/synth/core.mjs';
import {createContext} from '../gf8/engine.mjs';
import {save} from '../gf82/run.mjs';
import {dataset,lib,evaluate,proposals,read} from '../gf88/scan.mjs';
import {reserve} from '../gf89/scan.mjs';
import {compareHouse} from './composition.mjs';
import {candidates,choose} from './search.mjs';

export const root='outputs/gf810/';
export function sample(){
 const old=['original','extra','reserve'].flatMap(s=>read('outputs/gf89/'+s+'-hybrid.json'));
 const tasks=Map.groupBy(old,d=>d.house);
 const out=[...dataset(true),...reserve()].filter(x=>tasks.has(x.id)).map(x=>({...x,tasks:tasks.get(x.id)}));
 assert.equal(out.length,149);
 return out;
}

function editSize(before,fixed){
 let edit=0;
 fixed.forEach((xs,i)=>xs.forEach((o,j)=>{
  for(const key of ['u','width','b','t'])edit+=Math.abs(o[key]-before[i][j][key]);
 }));
 return edit;
}

export function inspect(item){
 const {id,house,project,widths,tasks}=item;
 const h=generate(lib,structuredClone(project.input));
 const stored=read('outputs/gf89/rows/'+id+'.json');
 assert.equal(stored.key,item.key);
 assert.deepEqual(compareHouse(h,project.input.fixed),[]);
 const menu=proposals(project,widths);
 const records=new Map([[0,{code:0,result:stored.base,issues:[],edit:0}]]);
 for(const code of new Set(tasks.flatMap(t=>t.trace.map(v=>v.code)))){
  const {result,x}=stored.actions.find(a=>a.code===code);
  const fixed=menu.get(code).input.fixed;
  assert.deepEqual(x.coords,fixed.map(xs=>xs.map(o=>[o.u,o.b,o.t,o.width])));
  records.set(code,{code,result,issues:compareHouse(h,fixed),edit:editSize(project.input.fixed,fixed)});
 }
 const more=[];
 if(tasks.some(t=>t.s<100)){
  const ctx=createContext(lib,house);
  assert.equal(ctx.base.hash,stored.base.hash);
  for(const {project:p,...meta} of candidates(project,h.r.axisTolerance)){
   const fixed=p.input.fixed;
   const match=[...records.values()].find(r=>r.code&&JSON.stringify(fixed)===JSON.stringify(menu.get(r.code).input.fixed));
   const result=match?.result??evaluate(ctx,p);
   more.push({...meta,result,issues:compareHouse(h,fixed),edit:editSize(project.input.fixed,fixed),reused:match?.code});
  }
 }
 const picks=tasks.map(t=>{
  const rows=[records.get(0),...t.trace.map(v=>records.get(v.code))];
  const previous=records.get(t.pick);
  assert.ok(previous.result.ok);
  const safe=choose(rows,t.target),expanded=choose([...rows,...more],t.target);
  const violations=previous.issues;
  const lost=previous.result.flags.flatMap((v,i)=>v===false&&stored.base.flags[i]!==false?[i]:[]);
  return {target:t.target,old:{s:t.s,a:t.a,code:t.pick,violations,lost},codes:rows.map(r=>r.code),safe,expanded};
 });
 return {id,picks,more,records:[...records.values()]};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [part=0,total=1]=process.argv.slice(2).map(Number);
 mkdirSync(root+'rows',{recursive:true});
 // Balance costly repairs across workers.
 const sorted=sample().sort((a,b)=>Number(b.tasks.some(t=>t.s<100))-Number(a.tasks.some(t=>t.s<100)));
 for(const [i,item] of sorted.entries()){
  if(i%total!==part)continue;
  const row=inspect(item);
  save(root+'rows/'+item.id+'.json',row);
  if(row.more.length)console.log(row.id,row.more.length,row.picks.map(p=>[p.old.s,p.safe.s,p.expanded.s]));
 }
}
