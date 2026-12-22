// Post-hoc geometry search on rejected walls only. No further fitting or neural scoring.
import assert from 'node:assert/strict';
import {mkdirSync,readdirSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {diagnose} from '../fresh/arch34/facadeStudy.mjs';
import {inspect as inspectHouse} from '../fresh/corpus33/candidate.mjs';
import {loadHouse} from '../gf5/measure.mjs';
import {createContext,evaluate} from '../gf8/engine.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {linked,signals,root,variants} from './render.mjs';
import {third} from './recheck.mjs';

export function widen(xs,cm){
 return xs.map(o=>o.kind==='window'?{...o,width:+(o.width+cm/100).toFixed(8)}:{...o});
}

function assess(ctx,s,ys){
 const xs=ctx.project.input.fixed[s.w];
 const first=linked(xs,s.config)[0][0];
 assert.ok(Math.abs(ys[first].u-xs[first].u-.10)<1e-6);
 const v=signals(xs,ys,s.wall,s.config);
 const issues=[...v.other];
 if(v.vertical)issues.push('вертикаль');
 if(v.mirror)issues.push('симметрия');
 if(issues.length)return {ok:false,reason:issues.join(', ')};
 const project=structuredClone(ctx.project);
 project.input.fixed[s.w]=ys;
 const out=evaluate(ctx,project,['window']);
 const result={ok:out.ok,reason:out.reason};
 if(out.ok||/свет|обзор/.test(out.reason)){
  const {observed}=inspectHouse(lib,project,ctx.house.card.style,ctx.house.card.id);
  const study=diagnose(observed.geometry,ctx.house.plan,new Map());
  assert.deepEqual(observed.geometry.walls[s.w].openings,ys);
  result.light=study.light;
  result.rays=study.privateRays;
  if(out.ok){
   assert.ok(out.changed);
   assert.equal(out.signals.light,study.light);
   assert.equal(out.signals.privateRays,study.privateRays);
   result.project=project;
  }
 }
 return result;
}

function repair(ctx,s,prior){
 const {w,config}=s;
 const moves=variants(ctx.project.input,w,config);
 const byName=new Map(moves.map(v=>[v.name,v.input.fixed[w]]));
 byName.set('third',third(ctx.project.input.fixed[w],config));
 const order=new Set([prior.name,'axis10','balanced','wall','third']);
 const attempts=[];
 const result={key:prior.key,light:ctx.base.signals.light,rays:ctx.base.signals.privateRays,attempts};
 for(const cm of [0,10,20])for(const name of order){
  const row=byName.get(name);
  if(!row)continue;
  const trial=assess(ctx,s,widen(row,cm));
  if(!attempts.length&&prior.name===name)assert.equal(trial.reason,prior.reason);
  attempts.push({name,cm,...trial});
  if(trial.ok)return result;
 }
 return result;
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 mkdirSync(root+'repair',{recursive:true});
 const files=readdirSync(root+'checked').filter(f=>f.endsWith('.json')).sort();
 assert.equal(files.length,24);
 for(const [k,file] of files.entries()){
  if(k%Number(process.argv[3]??1)!==Number(process.argv[2]??0))continue;
  const failures=read(root+'checked/'+file).filter(r=>!r.ok);
  if(!failures.length)continue;
  const name=file.slice(4,7);
  const ctx=createContext(lib,loadHouse({id:name,dir:root+'series/source/houses/'+name}));
  const doc=read(root+'hold/'+file);
  const results=failures.map(r=>repair(ctx,doc.samples.find(s=>s.w===r.key[1]),r));
  writeFileSync(root+'repair/'+file,JSON.stringify(results));
  console.log(file,results.map(r=>r.attempts.at(-1).ok));
 }
}
