export {test} from 'node:test';
export {default as assert} from 'node:assert/strict';
export {default as lib} from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
export {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
export const range=xs=>[Math.min(...xs),Math.max(...xs)];
export function separates(a,b,epsilon=1e-8){
 return a.some(([x,y],i)=>{
  const [u,v]=a[(i+1)%a.length];
  return b.every(([s,t])=>(u-x)*(t-y)-(v-y)*(s-x)<=epsilon);
 });
}
