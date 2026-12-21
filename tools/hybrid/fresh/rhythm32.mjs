import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {generate,Constraint} from './synth/core.mjs';
import {check31} from './synth/check31.mjs';
import {houseGrammar,thresholds} from './grammar32.mjs';

const [site,out,start='1',end='24']=process.argv.slice(2);
if(!out)throw Error('node tools/hybrid/fresh/rhythm32.mjs SITE31 OUT [FIRST LAST]');
const read=path=>JSON.parse(readFileSync(path));
const versions=read('docs/hybrid/gf32/results.json').versions;
const hash=value=>createHash('sha256').update(JSON.stringify(value)).digest('hex');
function verify(value,version){
 assert.equal(hash(value),version);
}
const lib=read(site+'/catalog.json');
verify(lib,versions.catalog);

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
 const {options,pool,rejected}=read(site+'/pools/free-'+style+'.json');
 verify({options,pool,rejected},versions[style]);
 const pairs=pool.map(row=>({style,id:row.id,original:row.project.input.rhythm,
  regular:variant(row,'regular'),paired:variant(row,'paired')}));
 writeFileSync(out+'/'+style+'.json',JSON.stringify(pairs)+'\n');
 console.log(style,pairs.length);
}
