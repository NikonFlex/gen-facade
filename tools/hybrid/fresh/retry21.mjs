import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual} from 'node:util';
import {mask} from './pairs21.mjs';
import {geometryOnly,Constraint} from './synth/core.mjs';
import {example21} from './synth/examples21.mjs';
import lib from './synth/library.json' with {type:'json'};

export function unresolved(table){
 const lines=table.trimEnd().split('\n'),out=[];
 for(const [i,line] of lines.entries()){
  const [a,...cells]=line.split('\t');
  if(+a!==i+1||cells.length!==lines.length-i)throw Error('Размер матрицы');
  for(const [j,value] of cells.entries()){
   if(!/^[0123789abf]{3}$/.test(value))throw Error('Маска '+value);
   if(!/[37bf]/.test(value))out.push([+a,+a+j+1]);
  }
 }
 return out;
}
export function probes(a,b){
 const x=example21(a),y=example21(b);
 return [y,{...x,...y},{...y,...x}].flatMap(c=>[[a,b],[b,a]].map(items=>({...c,decor:{items,density:4}})));
}
function observe(input,a,b){
 try{
  const {log}=geometryOnly(lib,input).decor;
  const bits=mask(log,a,b);
  const missing=[a,b].filter((id,i)=>!(bits&(1<<i)));
  const reasons=missing.map(id=>[id,[...new Set(log.filter(r=>r.id===id).map(r=>r.reason))]]);
  return {bits,reasons};
 }catch(e){
  if(e instanceof Constraint)return {error:e.message};
  throw e;
 }
}
export function separate(a,b){
 const inputs=probes(a,b),trials=inputs.map(c=>observe(c,a,b));
 const result={a,b,trials};
 if(trials.some(r=>(r.bits&3)===3))return result;
 const index=trials.findIndex(r=>r.bits&8);
 if(index<0)return result;
 const input=inputs[index],base=geometryOnly(lib,input);
 const anchor=base.decor.log.find(r=>r.status==='applied'&&Number.isInteger(r.wall));
 if(!anchor)return result;
 const {id,wall}=anchor;
 const splitInput={...input,decor:{...input.decor,overrides:{[id]:{wall}}}};
 const split=observe(splitInput,a,b);
 if(!split.error){
  const openings=h=>h.walls.map(w=>w.openings);
  if(!isDeepStrictEqual(openings(base),openings(geometryOnly(lib,splitInput))))throw Error('Сдвиг проёмов');
 }
 return {...result,index,id,wall,split};
}
const main=process.argv[1];
if(main&&import.meta.url===pathToFileURL(main).href){
 const matrix=readFileSync(new URL('../../../docs/hybrid/gf21/pairs.tsv',import.meta.url),'utf8');
 for(const [a,b] of unresolved(matrix)){
  console.log(JSON.stringify(separate(a,b)));
 }
}
