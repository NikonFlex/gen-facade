import {readFileSync,writeFileSync,renameSync,existsSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {lib} from '../../gf88/scan.mjs';
import {compile} from '../engine/index.mjs';
import {evaluate} from '../judge.mjs';
import {expand,patch,MATERIALS,COMPOSITIONS} from '../v2/dsl.mjs';
import {graph,critique} from '../v2/graph.mjs';
import {addresses,edits} from './actions.mjs';

export const intents={
 light:[1,0,0,0,0,0,0],private:[0,1,0,0,0,0,0],
 modern:[0,0,1,0,1,1,0],classic:[0,0,0,1,0,0,1],
};
const ROOT='outputs/gf861-v3';
function sampler(seed) {
 let state=seed>>>0;
 return a=>a[Math.floor(((state=(Math.imul(state,1664525)+1013904223)>>>0)/4294967296)*a.length)];
}
function initial(g,i,topic,pick) {
 const n=i%9,group=Math.floor(n/3),aim=pick([true,true,true,false])?topic:'any';
 const classic=aim==='classic',modern=aim==='modern';
 const style=classic?pick([13,14,15,16,11,23]):modern?pick([1,2,3,4,5,12]):pick(Array.from({length:24},(_,j)=>j+1));
 const roof=modern?pick(['flat','shed']):pick(['flat','gable','hip','shed']);
 const material=pick(classic?['stone','plaster','ashlar']:modern?MATERIALS.slice(0,6):MATERIALS);
 const secondary=pick(MATERIALS),finish=pick(['plain','plain','entry','base']);
 const stripe={wall:1,from:0,to:.5,bottom:.2,top:.65,role:'accent',material:secondary};
 const bands=finish!=='base'&&g.walls[1].length>=.5&&pick([0,0,0,0,1])?[stripe]:[];
 const decor=classic?pick([[5,11],[5,109]]):pick([[],[98],[132],[36,98],[110,140],[41,42]]);
 const actions=addresses(g),op=pick(actions);
 return {style,roof,material,secondary,finish,bands,decor,composition:COMPOSITIONS[n%3],
  rhythm:group===1?'paired':'regular',profile:pick(['wide','tall','narrow','band','wide','tall']),
  order:group===0?'observe':'entry',ops:op&&pick([0,0,0,1])?[op]:[]};
}
function observe(h,meta,dsl,slot) {
 const result=compile(lib,h,expand(h,dsl)),v=evaluate(h,meta.topic,result);
 const passport=critique(h,{slot,result,...v});
 return {...meta,dsl,ok:result.ok,calls:result.calls,hash:result.hash??null,...v,passport};
}
function childEdits(g,p,pick) {
 const pool=edits(g,p.dsl);
 const subsets=[
  pool.filter(x=>x.composition||x.profile||x.rhythm||x.order&&!x.roof),
  pool.filter(x=>x.ops?.length||x.style||x.decor||x.roof),
 ];
 const first=pick(subsets[0]);
 return [first,pick(subsets[1].filter(x=>x!==first))];
}
export function generateRows(h,total=36,offset=0) {
 const g=graph(lib,h),pick=sampler(h.seed+86103),rows=[];
 for(let i=0;i<total;i++) {
  const topic=Object.keys(intents)[total===4?i:Math.floor(i/9)];
  const meta={topic,intent:intents[topic],niche:(i+offset)%9},parent=rows.length;
  const p=observe(h,{...meta,parent:null},initial(g,(i+offset)%9,topic,pick),parent+1);
  rows.push(p);
  for(const changes of childEdits(g,p,pick))
   rows.push(observe(h,{...meta,parent,changes},patch(p.dsl,changes),rows.length+1));
 }
 return {id:h.id,graph:g,rows};
}
function run(worker,count,limit) {
 const {houses}=JSON.parse(readFileSync(ROOT+'/mini.json'));
 for(const [i,h] of houses.slice(0,limit).entries()){
  const out=ROOT+'/train/'+h.id+'.json';
  if(i%count!==worker||existsSync(out))continue;
  const start=performance.now(),data=i<6?generateRows(h):generateRows(h,4,i);
  writeFileSync(out+'.tmp',JSON.stringify(data));renameSync(out+'.tmp',out);
  console.log(new Date().toISOString(),h.id,data.rows.length,data.rows.filter(x=>x.ok).length,
    data.rows.filter(x=>x.eligible).length,Math.round(performance.now()-start));
 }
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)
 run(Number(process.argv[2]??0),Number(process.argv[3]??1),Number(process.argv[4]??144));
