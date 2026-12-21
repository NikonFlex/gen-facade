import {readFileSync,writeFileSync,mkdirSync,copyFileSync} from 'node:fs';
import {strict as assert} from 'node:assert';
import {generate,elevation21} from './synth/core.mjs';
import {compose,scheme,extension,focus} from './forms22.mjs';
import {checkGeometry} from './bench22/verify.mjs';
const [studio,styles,out]=process.argv.slice(2);
const read=name=>JSON.parse(readFileSync(name,'utf8'));
const lib=read(studio+'/catalog.json');
const [fields,...rows]=readFileSync(new URL("../../../docs/hybrid/gf22/form-sources.tsv",import.meta.url),"utf8").trimEnd().split("\n").map(line=>line.split("\t"));
const evidence=rows.map(row=>Object.fromEntries(fields.map((key,i)=>[key,row[i]])));
const {cards:old,names,sources,plans,roofs,decks}=read(styles+'/houses.json');
mkdirSync(out,{recursive:true});
function measure(h){
 const front=h.walls[0],openings=h.walls.flatMap(w=>w.openings);
 const level=h.c.level,entry=front.openings.find(o=>o.kind==='entry');
 const xs=front.openings.filter(o=>o.b<level).map(o=>o.u);
 const above=front.openings.filter(o=>o.b>=level&&o.b<2*level);
 const aligned=above.filter(o=>xs.some(x=>Math.abs(x-o.u)<.001)).length;
 return {windows:openings.filter(o=>o.kind==='window').length,upper:above.length,aligned,
  entry:entry.u,plan:h.storeys[0].pts,area:h.storeys[0].area,depth:h.c.depth,width:h.c.width};
}
function pair(row,mode){
 const prior=generate(lib,row.input);
 assert.deepEqual(prior.decor.log,row.log);
 const id=mode===extension?'x'+row.id:row.id;
 const request=mode(row,Number(row.id.split('-')[1])-1);
 const {h,input,omitted}=compose(lib,request);
 const stats=checkGeometry(h,input);
 if(mode===scheme){
  assert.deepEqual(prior.storeys,h.storeys);
  assert.equal(prior.c.seed,h.c.seed);
  assert(!stats.applied.includes(114));
 }
 const views=h.walls.map(w=>id+'-'+w.index+'.svg');
 h.walls.forEach((w,i)=>writeFileSync(out+'/'+views[i],elevation21(h,w)));
 const applied=[...new Set(h.decor.log.filter(r=>r.status==='applied').map(r=>r.id))];
 return {id,style:row.style,prior:mode===scheme?measure(prior):null,old:row.id,
  applied,input,views,omitted,log:h.decor.log,stats,metrics:measure(h)};
}
const cards=[...old.filter(r=>focus.includes(r.style)).map(r=>pair(r,extension)),...old.map(r=>pair(r,scheme))];
assert.equal(cards.length,160);
assert.equal(new Set(cards.map(row=>row.id)).size,cards.length);
const page=readFileSync(studio+'/index.html','utf8').replaceAll('GenFacade 2.1','GenFacade 2.2 · опыт')
 .replaceAll('href="./index.html"','href="./studio.html"').replaceAll('GenFacade21.html','GenFacade22.html')
 .replace(/href="\.\/(atlas|report|gallery)\//g,'href="../$1/');
writeFileSync(out+'/studio.html',page);
writeFileSync(out+'/houses.json',JSON.stringify({cards,study:true,evidence,focus,names,sources,plans,roofs,decks}));
copyFileSync(new URL('compare22.html',import.meta.url),out+'/index.html');
for(const part of [cards.slice(0,40),cards.slice(40)]){
 const sum=k=>part.reduce((s,r)=>s+r.stats[k],0);
 console.log(part.length,sum('walls'),sum('openings'),sum('solids'),new Set(part.map(c=>c.stats.svg)).size);
}
