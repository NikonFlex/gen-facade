import {copyFileSync,mkdirSync} from 'node:fs';
import {exporter,root} from './glb_export.mjs';
import {variants,review} from './d36.mjs';
import {series} from './d36_rows.mjs';
const study=process.argv.includes('--d36');
const dir=root+(study?'/d36/export':'/handout/volumes');
mkdirSync(dir,{recursive:true});
for(const name of ["three.module.js","three-license.txt","GLTFExporter.js","TextureUtils.js"])copyFileSync(root+"/handout/atelier/"+name,dir+"/"+name);
for(const name of ["volumes.mjs","volume_mesh.mjs","volume_ui.mjs","volumes.html"])copyFileSync("tools/hybrid/fresh/"+name,dir+"/"+(name==="volumes.html"?"index.html":name));
const {save,finish,load}=await exporter(dir,'volume_mesh.mjs');
const {homes}=await load('volumes.mjs');
for(const home of homes){
 const cases=study?{...variants(home),...series(home)}:{original:home};
 for(const [key,h] of Object.entries(cases)){
  if(study)review(home,h);
  const name=study?h.id+'-'+key:String(h.id);
  await save(h,name);
 }
}
finish(study?'docs/hybrid/d36-glb.tsv':'docs/hybrid/volumes-glb.tsv');
