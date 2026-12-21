import assert from 'node:assert/strict';
import {hash,catalog,freePool} from './pool32.mjs';
import {mkdirSync,writeFileSync} from 'node:fs';
import {generate,Constraint} from './synth/core.mjs';
import {check31} from './synth/check31.mjs';
import {houseGrammar,thresholds} from './grammar32.mjs';

const [site,out,start='1',end='24']=process.argv.slice(2);
if(!out)throw Error('node tools/hybrid/fresh/rhythm32.mjs SITE31 OUT [FIRST LAST]');
const lib=catalog(site);

function variant(row,rhythm){
 let h;
 try{
  h=generate(lib,{...structuredClone(row.project.input),rhythm});
 }catch(error){
  if(error instanceof Constraint)return {refusal:error.message};
  throw error;
 }
 const audit=check31(h);
 assert.equal(audit.signature,row.signature,'Изменён объём');
 assert.equal(h.brief.rhythm,rhythm);
 const metrics=thresholds.map(t=>houseGrammar(h,t));
 for(const m of metrics)assert.equal(m.windows,audit.windows);
 const layout=h.walls.map(w=>w.openings.filter(o=>o.kind==='window').map(o=>[o.u,o.width,o.b,o.t]));
 return {metrics,layout:hash(layout)};
}

mkdirSync(out,{recursive:true});
for(let style=Number(start);style<=Number(end);style++){
 const pool=freePool(site,style);
 const pairs=pool.map(row=>({style,id:row.id,original:row.project.input.rhythm,
  regular:variant(row,'regular'),paired:variant(row,'paired')}));
 writeFileSync(out+'/'+style+'.json',JSON.stringify(pairs)+'\n');
 console.log(style,pairs.length);
}
