import {createRequire} from 'node:module';
import {writeFileSync,mkdirSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {strict as assert} from 'node:assert';
import {variants,review} from './d36.mjs';
import {series} from './d36_rows.mjs';
const study=process.argv.includes('--d36');
const root=resolve('tmp/hybrid/fresh'),dir=root+(study?'/d36/export':'/handout/volumes');
const lib=createRequire(root+'/export/package.json')('gltf-validator');
import {copyFileSync} from "node:fs";
mkdirSync(dir,{recursive:true});
for(const name of ["three.module.js","three-license.txt","GLTFExporter.js","TextureUtils.js"])copyFileSync(root+"/handout/atelier/"+name,dir+"/"+name);
for(const name of ["volumes.mjs","volume_mesh.mjs","volume_ui.mjs","volumes.html"])copyFileSync("tools/hybrid/fresh/"+name,dir+"/"+(name==="volumes.html"?"index.html":name));
const load=path=>import(pathToFileURL(dir+'/'+path));
const {build}=await load('volume_mesh.mjs');
const {GLTFExporter}=await load('GLTFExporter.js');
globalThis.FileReader=class{
 async readAsArrayBuffer(blob){this.result=await blob.arrayBuffer();this.onloadend()}
};
const {homes}=await load('volumes.mjs');
mkdirSync(dir+'/glb',{recursive:true});
const records=['id\ttriangles\tbytes\terrors\twarnings'];
for(const home of homes){
 const cases=study?{...variants(home),...series(home)}:{original:home};
 for(const [key,h] of Object.entries(cases)){
  if(study)review(home,h);
  const name=study?h.id+'-'+key:String(h.id);
  await save(h,name);
 }
}
async function save(h,name){
 const model=build(h);
 const bytes=new Uint8Array(await new GLTFExporter().parseAsync(model,{binary:true}));
 const report=await lib.validateBytes(bytes);
 const issues=report.issues;
 assert.equal(issues.numErrors+issues.numWarnings,0,JSON.stringify(issues.messages.slice(0,2)));
 const triangles=model.children.reduce((n,m)=>n+m.geometry.attributes.position.count/3,0);
 records.push([name,triangles,bytes.length,issues.numErrors,issues.numWarnings].join('\t'));
 writeFileSync(dir+'/glb/'+name+'.glb',bytes);
 for(const m of model.children){m.geometry.dispose();m.material.dispose()}
}
writeFileSync(study?'docs/hybrid/d36-glb.tsv':'docs/hybrid/volumes-glb.tsv',records.join('\n')+'\n');
console.log(records.length-1,'GLB checked');
