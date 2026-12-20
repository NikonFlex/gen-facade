import {createRequire} from 'node:module';
import {writeFileSync,mkdirSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {strict as assert} from 'node:assert';
export const root=resolve('tmp/hybrid/fresh');

export function installFileReader(){
 globalThis.FileReader=class{
  async readAsArrayBuffer(blob){this.result=await blob.arrayBuffer();this.onloadend()}
 };
}

export async function exporter(dir,module){
 const lib=createRequire(root+'/export/package.json')('gltf-validator');
 const load=path=>import(pathToFileURL(dir+'/'+path));
 const {build}=await load(module);
 const {GLTFExporter}=await load('GLTFExporter.js');
 installFileReader();
 mkdirSync(dir+'/glb',{recursive:true});
 const records=['id\ttriangles\tbytes\terrors\twarnings'];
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
 function finish(path){
  writeFileSync(path,records.join('\n')+'\n');
  console.log(records.length-1,'GLB checked');
 }
 return {save,finish,load};
}
