// Recompute the published 2.4 cohort. A request can succeed on just one wall.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {generate} from './synth/core.mjs';
import {example21,examples21} from './synth/examples21.mjs';
import {catalog21} from './synth/registry21.mjs';

const [lib,{cards}]=process.argv.slice(2).map(path=>JSON.parse(readFileSync(path)));
const applied=log=>new Set(log.filter(row=>row.status==='applied').map(row=>row.id));
const used=new Set(), requests=new Map();
function constraint(h,id){
 if(id===127)return h.c.roof;
 if(id===62)return 'entryWidth='+h.walls[0].openings.find(o=>o.kind==='entry').width;
 if(id===70)return 'canopy='+h.c.canopy;
 if(id!==49&&id!==53)return null;
 const eligible=h.walls.some(w=>w.openings.some((o,i)=>
  o.kind==='window'&&h.metrics.details[w.index].items[i].cells.length===o.panes));
 return 'cellsMatchPanes='+eligible;
}
for(const card of cards){
 const h=generate(lib,card.input);
 const {log}=h.decor;
 const ids=applied(log);
 assert.deepEqual(ids,new Set(card.applied),card.id);
 for(const id of ids)used.add(id);
 for(const id of new Set(card.input.decor.items)){
  if(!requests.has(id))requests.set(id,[]);
  const reasons=log.filter(row=>row.id===id).map(row=>row.reason);
  requests.get(id).push({card,reasons,check:constraint(h,id)});
 }
}
function alone(input,id){
 const overrides=input.decor.overrides?.[id];
 const decor={items:[id]};
 if(overrides)decor.overrides={[id]:overrides};
 return applied(generate(lib,{...input,decor}).decor.log).has(id);
}
const old=new Set();
for(const id of examples21.keys()){
 assert.ok(applied(generate(lib,example21(id)).decor.log).has(id),String(id));
 old.add(id);
}
const missing=[];
for(const [id,rows] of requests){
 if(used.has(id))continue;
 const reasons={},checks={};
 for(const {reasons:list,check} of rows){
  if(check)checks[check]=(checks[check]??0)+1;
  for(const reason of new Set(list))reasons[reason]=(reasons[reason]??0)+1;
 }
 if(id===70)assert.ok(rows.every(({card})=>alone({...card.input,canopy:false},id)));
 missing.push({id,requested:rows.length,alone:rows.filter(r=>alone(r.card.input,id)).length,
  example21:old.has(id),first:rows[0].card.id,checks,reasons});
}
const garden=catalog21.filter(row=>row[1]==='garden').length;
console.log(JSON.stringify({cards:cards.length,catalog:catalog21.length,garden,examples:old.size,
 requested:requests.size,applied:used.size,missing:missing.sort((a,b)=>a.id-b.id)},null,2));
