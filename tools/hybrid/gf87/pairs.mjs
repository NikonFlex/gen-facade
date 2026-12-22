import {readFileSync,readdirSync} from 'node:fs';
import assert from 'node:assert/strict';
import {applyPatch} from '../gf8/gallery/patch.mjs';
import {generate,elevation21} from '../fresh/synth/core.mjs';
import {load} from '../fresh/world33/cases.mjs';
import {DEFAULT_SITE} from '../gf5/measure.mjs';
const {lib}=load(DEFAULT_SITE);
const dir='outputs/gf82/rows/';
for(const file of readdirSync(dir).filter(x=>/^(471|481)-h\d\d\.json$/.test(x)).sort()){
 const {project,id,jobs}=JSON.parse(readFileSync(dir+file));
 const rows=jobs.find(j=>j.id==='color').trials;
 if(!rows[0].facts.hasBelt)continue;
 const full=rows.filter(t=>t.ok&&t.s===100);
 assert.equal(full.length,2);
 for(const [index,t] of [[0,rows[0]],[1,full.find(x=>x.facts.belt)],[5,full.find(x=>!x.facts.belt)]]){
  assert.ok(t?.ok&&t.facts.hasBelt);
  const h=generate(lib,applyPatch(project,t.patch).input);
  const walls=h.walls.filter(w=>w.openings.some(o=>o.kind==='entry'));
  assert.equal(walls.length,1);
  console.log(JSON.stringify({id,index,hash:t.hash,missing:!t.facts.belt,svg:elevation21(h,walls[0])}));
 }
}
