import {readFileSync,writeFileSync} from 'node:fs';
import {read} from '../gf88/scan.mjs';
import {detail} from '../gf816/limits.mjs';
import {dir} from '../gf817/confirm.mjs';
import {root} from './scan.mjs';

const cases=[],frames={};
for(const [panel,path] of [['test',root],['diagnosis',dir]]){
 const report=read(root+panel+'.json');
 for(const {id,target,methods:m} of report.jobs){
  const doc=read(path+'rows/'+id+'.json');
  const f=frames[id]??=read(root+'images/'+id+'.json');
  const result=r=>r.pick?doc.actions.find(a=>a.code===r.pick).result:doc.base;
  const shot=(r,w)=>f.shots[r.pick]?.[w]??f.walls[w].left;
  const walls=Object.keys(f.walls);
  const a=m.stop,b=m.focused;
  const diff=walls.filter(w=>shot(a,w)!==shot(b,w));
  const trace=b.trace.map(t=>detail(doc.actions.find(a=>a.code===t.code).result)||'допущено');
  const issues={};
  if(b.s<100)for(const {result:r} of doc.actions)if(!r.ok){
   const reason=detail(r);
   issues[reason]=(issues[reason]??0)+1;
  }
  const maxLux=Math.max(doc.base.lux,...doc.actions.filter(x=>x.result.ok).map(x=>x.result.lux));
  const pair=[a,b].map(r=>({code:r.pick,a:r.a,lux:result(r).lux,flags:result(r).flags,
   garden:result(r).garden,outside:r.outside??[]}));
  cases.push({id,target,issues,maxLux,pair,s:b.s,trace,base:doc.base.lux,n:a.trace.length,
   walls:diff.length?diff:walls,limit:m.ceiling.a,maximum:m.ceiling.s});
 }
}
cases.sort((a,b)=>Number(b.pair[1].a>b.pair[0].a)-Number(a.pair[1].a>a.pair[0].a));
const vision=read(root+'second.json');
const {fronts}=read(root+'review.json');
const samples=read(root+'style.json').filter(r=>r.winner).map(({id,winner:w})=>({
 id,front:fronts[id],pics:w.frames,wall:w.wall+1,material:w.material,boxes:vision.edits.find(e=>e.id===id).boxes
})).sort((a,b)=>b.front.fraction-a.front.fraction);
const data=JSON.stringify({cases,frames,samples,control:vision.reserve}).replaceAll('<','\\u003c');
const page=readFileSync(new URL('./page.html',import.meta.url),'utf8');
writeFileSync(root+'index.html',page.replace('/*DATA*/',()=>data));
