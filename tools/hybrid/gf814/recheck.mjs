// Exploratory follow-up. Only the original five moves were scored by the network.
import assert from 'node:assert/strict';
import {writeFileSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {loadHouse} from '../gf5/measure.mjs';
import {createContext,evaluate} from '../gf8/engine.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {linked,signals,root,variants} from './render.mjs';

export function third(xs,config){
 const pairs=linked(xs,config).sort(([a],[b])=>xs[a].u-xs[b].u);
 if(pairs.length!==3||new Set(pairs.flat()).size!==6)return null;
 const next=structuredClone(xs);
 const middle=xs[pairs[1][0]].u;
 const center=(xs[pairs[0][0]].u+xs[pairs[2][0]].u)/2;
 const shifts=[.1,Math.sign(center-middle)*.05,-.1];
 pairs.forEach((pair,k)=>pair.forEach(i=>{next[i].u+=shifts[k]}));
 return next;
}

function checkDecision(ctx,s,d){
 const {w,config}=s;
 assert.equal(d.exact,d.net.pick);
 const xs=ctx.project.input.fixed[w];
 const next=structuredClone(ctx.project);
 const name=d.net.pick??'third';
 const ys=d.net.pick?variants(ctx.project.input,w,config).find(v=>v.name===name).input.fixed[w]:third(xs,config);
 const result={key:d.key,name,before:ctx.base.signals.living};
 if(!ys)return {...result,ok:false,reason:'Нет трёх связанных пар'};
 next.input.fixed[w]=ys;
 const i=linked(xs,config)[0][0];
 assert.ok(Math.abs(ys[i].u-xs[i].u-.10)<1e-6);
 const v=signals(xs,ys,s.wall,config);
 const reasons=[...v.other];
 if(v.vertical)reasons.push('вертикаль');
 if(v.mirror)reasons.push('симметрия');
 if(reasons.length)return {...result,ok:false,reason:reasons.join(', ')};
 const out=evaluate(ctx,next,['window']);
 if(!out.ok)return {...result,ok:false,reason:out.reason};
 assert.ok(out.changed);
 return {...result,ok:true,after:out.signals.living,hash:out.hash,
  rays:[ctx.base.signals.privateRays,out.signals.privateRays],project:next};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const {simulation}=read(root+'diagnostics.json');
 const ids=Object.entries(Object.groupBy(simulation.decisions,d=>d.key[0]));
 mkdirSync(root+'checked',{recursive:true});
 for(const [k,[id,items]] of ids.entries()){
  if(k%Number(process.argv[3]??1)!==Number(process.argv[2]??0))continue;
  const name=id.slice(4);
  const house=loadHouse({id:name,dir:root+'series/source/houses/'+name});
  const ctx=createContext(lib,house);
  const doc=read(root+'hold/'+id+'.json');
  const results=items.map(d=>checkDecision(ctx,doc.samples.find(s=>s.w===d.key[1]),d));
  writeFileSync(root+'checked/'+id+'.json',JSON.stringify(results));
  console.log(id,results.map(r=>r.reason??r.name));
 }
}
