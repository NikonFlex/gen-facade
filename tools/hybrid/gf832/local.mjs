import '../gf831/install.mjs';
import {registerHooks} from 'node:module';
import assert from 'node:assert/strict';
import {patchRail} from './rail.mjs';

// The outer layer spans the larger half, the inner layer folds back at the outer edge.
export function splitBoards(n,span){
 if(!Number.isInteger(n)||n<3||!(span>0))throw Error('Invalid shutter leaf');
 const counts=[Math.ceil(n/2),Math.floor(n/2)];
 return {counts,width:(span/n)*counts[0]};
}

export function localConfig(h,row,conflicts){
 const touched=new Set(row.changes.map(([w])=>w));
 const relevant=conflicts.filter(p=>touched.has(p.wall)&&[45,47,48,54,55].includes(p.id));
 if(!relevant.length)return null;
 const sites=new Map();
 for(const p of h.decor.parts){
  if(![45,47,48,54,55].includes(p.id)||!touched.has(p.wall))continue;
  const key=[p.id,p.wall,p.opening];
  sites.set(key.join(),key);
 }
 return {rail:relevant.some(p=>p.id===55),walls:[...touched],sites:[...sites.values()],
  fold:relevant.filter(p=>[45,47,48].includes(p.id)&&!p.added).map(p=>[p.id,p.wall,p.opening])};
}

function replace(s,from,to){
 assert.equal(s.split(from).length,2,from);
 return s.replace(from,to);
}

function patch(source){
 let s=patchRail(source);
 s=replace(s,'const sites=h.c.gf824?.sites;',`const local=h.c.gf824?.local32;
  if(local?.walls.includes(w.index)&&[45,47,48,54,55].includes(id)&&
   !local.sites.some(([code,wall,i])=>code===id&&wall===w.index&&i===opening))continue;
  const sites=h.c.gf824?.sites;`);
 s=replace(s,'const wantFold=cfg?.fold===true&&onWall&&[45,47,48].includes(id);',`const local=cfg?.local32;
 const wantFold=local?local.fold.some(([code,w,i])=>code===id&&w===k.wall&&i===k.opening)
  :cfg?.fold===true&&onWall&&[45,47,48].includes(id);`);
 s=replace(s,'const boardWidth=keepBoards?', 'const boardWidth=(keepBoards||local)?');
 s=replace(s,'const width=o.width/(2*fold),a=.058*s,z=.035*s*fold;',`const layers=local&&id>=47&&fold===2?
  splitBoards(Math.max(3,Math.round(boardWidth/(.115*s))),o.width/2):null;
 const width=layers?.width??o.width/(2*fold),a=.058*s,z=.035*s*fold;`);
 s=replace(s,'fold,boardWidth);','fold,boardWidth,layers);');
 s=replace(s,'fold=1,boardWidth=width){','fold=1,boardWidth=width,layers=null){');
 s=replace(s,'if(n%fold)return;', 'if(!layers&&n%fold)return;');
 s=replace(s,'const count=n/fold,pitch=width/count','const count=layers?.counts[0]??n/fold,pitch=width/count');
 s=replace(s,'const face=box(x+i*pitch',`if(layers&&layer===0&&layers.counts[1]<count&&i===(left?count-1:0))continue;
  const face=box(x+i*pitch`);
 return splitBoards.toString()+'\n'+s;
}

const target=new URL('../fresh/synth/trim21.mjs',import.meta.url).href;
registerHooks({load(url,ctx,next){
 const mod=next(url,ctx);
 if(url!==target)return mod;
 return {...mod,source:patch(Buffer.from(mod.source).toString())};
}});
