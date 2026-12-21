// Supplement to D99. Run outside the browser bundle, see gf21/protocol.md.
import {isDeepStrictEqual} from 'node:util';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import lib from './synth/library.json' with {type:'json'};
import * as current from './synth/core.mjs';
import {catalog21} from './synth/registry21.mjs';

const original=await import(pathToFileURL(resolve(process.argv[2])));
const noDeck=process.argv[3]==='--no-deck';
if(process.argv.length>3&&!noDeck)throw Error('Use --no-deck or omit the option');
const report={noDeck,attempts:0,accepted:0,originalRefusals:{},geometry:0,repeated:0,perId:{},failures:[]};
function run(engine,input){
 try{return engine.geometryOnly(lib,input)}
 catch(error){
  if(error instanceof engine.Constraint)return error.message;
  throw error;
 }
}
const openings=h=>h.walls.map(w=>[w.start,w.end,w.openings]);
function compare(input,items){
 const base=run(original,input),plain=run(current,input),c={...input,decor:{items}};
 const styled=run(current,c);
 if(typeof base==='string'){
  report.originalRefusals[base]=(report.originalRefusals[base]??0)+1;
  if(base!==plain||base!==styled)report.failures.push([input.seed,base]);
  return;
 }
 report.accepted++;
 if(typeof plain==='string'||typeof styled==='string'){
  report.failures.push([input.seed,typeof plain==='string'?plain:styled]);
  return;
 }
 const source=openings(base);
 if(isDeepStrictEqual(source,openings(plain))&&isDeepStrictEqual(source,openings(styled)))report.geometry++;
 else report.failures.push([input.seed,'opening']);
 const repeat=run(current,JSON.parse(JSON.stringify(c)));
 if(isDeepStrictEqual(styled.decor,repeat.decor))report.repeated++;
 else report.failures.push([input.seed,'repeat']);
 const applied=new Set(styled.decor.log.filter(r=>r.status==='applied').map(r=>r.id));
 for(const id of applied)report.perId[id]=(report.perId[id]??0)+1;
}
const groups=Array.from({length:6},(_,i)=>catalog21.filter(([id])=>(id-1)%6===i).map(([id])=>id));
for(const plan of ['bar','cut','wing','bay'])for(const floors of [1,2,3])
 for(const grade of [0,5,12,16])for(const width of [9,11,12,14,16])for(const items of groups){
  compare({plan,floors,grade,width,...(noDeck?{deck:'none'}:{}),seed:100000+(++report.attempts)},items);
 }
console.log(JSON.stringify(report));
if(report.attempts!==1440||report.failures.length||!report.accepted)process.exitCode=1;
