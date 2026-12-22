import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';

function replace(source,anchor,replacement){
 assert.equal(source.split(anchor).length,2,'GF8.21 expects one occurrence of '+anchor);
 return source.replace(anchor,replacement);
}

function input(source){
 return replace(source,'Object.hasOwn(lib.defaults,k)',
  "(k==='gf821'?[54,39,40,45].includes(input[k]):Object.hasOwn(lib.defaults,k))");
}

function trim(source){
 // Fold at the existing jamb. All layers use z, including the recessed panels.
 const folded=replace(source,'const width=o.width/2,a=.058*s,z=.035*s;',
  `const fold=id===45&&id===k.h.c.gf821?2:1;
 const width=o.width/(2*fold),a=.058*s,z=.035*s*fold;`);
 // The planter shares vertices between several solids. Copy each polygon to
 // avoid translating those vertices twice. Clearance must use the final bounds.
 const anchor='const p=bounds(k.parts);';
 return replace(folded,anchor,`if(id===h.c.gf821&&[39,40,54].includes(id)){
   const dy=id===54?-.12:.16;
   for(const p of k.parts)p.points=p.points.map(([x,y])=>[x,y+dy]);
  }
  ${anchor}`);
}

let installed=false;
// Call before importing the generator or any module that loads it.
export function install(){
 if(installed)return;
 const patches=new Map([
  [new URL('../fresh/synth/core.mjs',import.meta.url).href,input],
  [new URL('../fresh/synth/trim21.mjs',import.meta.url).href,trim],
 ]);
 registerHooks({load(url,ctx,next){
  const module=next(url,ctx);
  const patch=patches.get(url);
  if(!patch)return module;
  return {...module,source:patch(Buffer.from(module.source).toString())};
 }});
 installed=true;
}
