import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {patchRoof} from './vent.mjs';
import {patchFinishes} from './tint.mjs';

function replace(src,a,b) {
 assert.equal(src.split(a).length,2,a);
 return src.replace(a,b);
}
function input(src) {
 return replace(src,"k==='gableForm'||Object.hasOwn(lib.defaults,k)",
  "k==='gableForm'||(k==='gf84Vent'&&input[k]===true&&['gable','shed'].includes(input.roof))||"+
  "(k==='gf84Tint'&&[8,9].includes(input[k]))||Object.hasOwn(lib.defaults,k)");
}
const patches={core:input,roof21:patchRoof,finishes:patchFinishes};

export function adaptStudio(html) {
 for(const [key,patch] of Object.entries(patches)) {
  const marker='"gf-'+key+'": "data:text/javascript;base64,';
  assert.equal(html.split(marker).length,2,key);
  const old=html.split(marker)[1].split('"')[0];
  const src=Buffer.from(old,'base64').toString();
  const updated=patch(src);
  html=replace(html,marker+old,marker+Buffer.from(updated).toString('base64'));
 }
 // Studio also embeds a second generator inline for interactive previews.
 return input(html);
}

// One isolated process. Only these modules are intercepted, before loading the generator.
export function install() {
 const targets=new Map(Object.entries(patches).map(([k,f])=>[new URL('../fresh/synth/'+k+'.mjs',import.meta.url).href,f]));
 const allow="roof: new Set(['roof', 'order'";
 targets.set(new URL('../gf82/inspect.mjs',import.meta.url).href,
  s=>replace(s,allow,"roof: new Set(['gf84Vent', 'gf84Tint', 'roof', 'order'"));
 registerHooks({load(url,ctx,next) {
  const module=next(url,ctx);
  if (!targets.has(url)) return module;
  return {...module,source:targets.get(url)(Buffer.from(module.source).toString())};
 }});
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url) {
 const file='/root/dev/gf40/outputs/final431/source/studio/index.html';
 mkdirSync('outputs/gf84',{recursive:true});
 writeFileSync('outputs/gf84/studio.html',adaptStudio(readFileSync(file,'utf8')));
}
