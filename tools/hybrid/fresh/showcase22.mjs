import {readFileSync,writeFileSync,mkdirSync,copyFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {generate,Constraint,elevation21} from './synth/core.mjs';
import {profiles21} from './synth/styles21.mjs';

import {proposals} from './synth/looks31.mjs';
export {proposals};

const exampleSupport={9:[1,2,3,4],10:[20],11:[89],13:[5,89],15:[114],16:[5],17:[114]};
export const volume=c=>[c.width,c.depth,c.plan,c.floors,c.roof,c.rise].join('/');
const features=['plan','floors','roof','deck','profile'];
function rank(row,chosen){
 const distance=other=>features.filter(key=>row.input[key]!==other.input[key]).length;
 const spread=chosen.length?Math.min(...chosen.map(distance)):0;
 return [row.support?.length??0,row.applied.length,spread,row.front.length,row.windows??0];
}
function compare(a,b){
 return a.reduce((order,value,i)=>order||value-b[i],0);
}
export function choose(pool){
 const chosen=[];
 for(const depth of [8,10,11,7,9]){
  const candidates=pool.filter(x=>x.input.depth===depth&&x.applied.length);
  if(!candidates.length)throw Error('Нет непустого оформления для глубины '+depth);
  candidates.sort((a,b)=>compare(rank(b,chosen),rank(a,chosen)));
  chosen.push(candidates[0]);
 }
 return chosen;
}
function inspect(lib,input,id){
 const h=generate(lib,input),ok=h.decor.log.filter(r=>r.status==='applied');
 const applied=[...new Set(ok.map(r=>r.id))];
 const support=applied.filter(n=>exampleSupport[id]?.includes(n));
 const front=ok.filter(r=>r.wall===0).map(r=>r.id);
 const windows=h.walls.flatMap(w=>w.openings).filter(o=>o.kind==='window').length;
 return {input,applied,support,front,windows};
}
function collect(lib,profile){
 const pool=[],errors={};
 for(const input of proposals(profile)){
  try{pool.push(inspect(lib,input,profile.id))}
  catch(e){
   if(!(e instanceof Constraint))throw e;
   const reason=e.message;
   errors[reason]??=0;
   errors[reason]++;
  }
 }
 const rows=choose(pool).map((r,i)=>({...r,id:profile.id+'-'+(i+1),style:profile.id}));
 return {rows,errors,accepted:pool.length,empty:pool.filter(r=>!r.applied.length).length};
}
function build(catalog,source,out){
 const read=file=>JSON.parse(readFileSync(file));
 const lib=read(catalog),{sources,names}=read(source),cards=[],stats=[];
 mkdirSync(out,{recursive:true});
 for(const p of profiles21){
  const {rows,...report}=collect(lib,p);
  stats.push(report);
  console.log(p.id,report.accepted,rows.map(r=>r.applied.join(',')).join(' / '));
  for(const row of rows){
   const h=generate(lib,row.input);
   const views=h.walls.map(w=>row.id+'-'+w.index+'.svg');
   h.walls.forEach((w,i)=>writeFileSync(out+'/'+views[i],elevation21(h,w)));
   cards.push({...row,views,log:h.decor.log,colors:h.colors,theme:lib.themes[h.c.theme].name});
  }
 }
 const {materialNames,plans,roofs,decks}=lib;
 writeFileSync(out+'/houses.json',JSON.stringify({cards,stats,sources,names,materialNames,plans,roofs,decks}));
 copyFileSync(new URL('showcase22.html',import.meta.url),out+'/index.html');
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)build(...process.argv.slice(2));
