// Проверка двоичных файлов из тех же модулей, что открываются в браузере.
import {strict as assert} from 'node:assert';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {createRequire} from 'node:module';
import {resolve} from 'node:path';
const root=resolve('tmp/hybrid/fresh'),dir=root+'/viewer/';
const validator=createRequire(root+'/export/package.json')('gltf-validator');
const {geometry,solid,skin}=await import(dir+'drawing.mjs');
const {realize}=await import(dir+'workshop_file.mjs');
const {project,prepare,defaults}=await import(dir+'trace.mjs');
const {glb}=await import(dir+'glb.mjs');
const read=f=>JSON.parse(readFileSync(dir+f));
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const plans=read('workshop/projects.json');
const report={};
mkdirSync(root+'/export/files',{recursive:true});
// r160 читает Blob через FileReader. В Node достаточно этого метода.
globalThis.FileReader=class{
 async readAsArrayBuffer(blob){
  this.result=await blob.arrayBuffer();this.onloadend();
 }
};
function unpack(bytes){
 const buffer=Buffer.from(bytes);
 assert.equal(buffer.toString('ascii',0,4),'glTF');
 assert.equal(buffer.readUInt32LE(4),2);
 assert.equal(buffer.readUInt32LE(8),bytes.byteLength);
 const jsonEnd=20+buffer.readUInt32LE(12);
 return {doc:JSON.parse(buffer.toString('utf8',20,jsonEnd)),bin:buffer.subarray(jsonEnd+8)};
}
function points(model){
 const result=model.faces.flatMap(f=>f.parts.map(p=>solid(model,f,p)));
 for(const p of model.roof)result.push(skin(p.map(([x,y,z])=>[x,y,z+.125]),p));
 return result;
}
function coordinates(data,model){
 const positions=points(model),{doc,bin}=data;
 const root=doc.nodes[doc.scenes[0].nodes[0]];
 assert.deepEqual(root.matrix.map(x=>Math.round(x)||0),[1,0,0,0,0,0,-1,0,0,1,0,0,0,0,0,1]);
 assert.equal(root.children.length,positions.length+2);
 let error=0,vertices=0;
 for(const [i,index] of root.children.slice(2).entries()){
  const node=doc.nodes[index];
  assert(!node.matrix&&!node.rotation&&!node.translation&&!node.scale);
  const prim=doc.meshes[node.mesh].primitives[0];
  const acc=doc.accessors[prim.attributes.POSITION],view=doc.bufferViews[acc.bufferView];
  assert.equal(prim.indices,undefined);
  assert.equal(acc.componentType,5126);assert.equal(acc.type,'VEC3');
  assert.equal(acc.count,positions[i].length);
  for(const [j,p] of positions[i].entries())for(let k=0;k<3;k++){
   const off=(view.byteOffset||0)+(acc.byteOffset||0)+j*(view.byteStride||12)+4*k;
   error=Math.max(error,Math.abs(bin.readFloatLE(off)-p[k]));
  }
  vertices+=acc.count;
 }
 assert(error<2e-6);
 return {vertices,parts:positions.length,max_um:+(error*1e6).toFixed(4)};
}
async function check(input,record,name){
 const {rows,info,source}=input;
 const state=realize(rows,source.options,record),model=geometry(state,info.hip);
 const selected=state.rows.flatMap(r=>r.windows)[0]?.id;
 const bytes=await glb(model,{palette:record.palette,selected},source);
 const result=await validator.validateBytes(new Uint8Array(bytes),{maxIssues:20});
 assert.equal(result.issues.numErrors,0,JSON.stringify(result.issues));
 assert.equal(result.issues.numWarnings,0,JSON.stringify(result.issues));
 assert.equal(result.issues.numInfos,0);
 const data=unpack(bytes),doc=data.doc;
 assert(!doc.images&&!doc.textures&&!doc.cameras&&!doc.buffers[0].uri);
 assert.equal(doc.scenes[0].extras.source_hash,source.hash);
 assert.equal(doc.scenes[0].extras.unit,'m');
 assert.equal(doc.scenes[0].extras.author,info.author);
 assert(!JSON.stringify(doc).includes('data:image/'));
 assert(!doc.materials.some(m=>m.name==='active'));
 const bounds=coordinates(data,model);
 writeFileSync(root+'/export/files/'+name+'.glb',new Uint8Array(bytes));
 report[name]={...bounds,bytes:bytes.byteLength,sha256:sha(new Uint8Array(bytes)),
  errors:result.issues.numErrors,warnings:result.issues.numWarnings,infos:result.issues.numInfos};
}
async function run(input){
 const {source,rows}=input;
 const ref={palette:'chalk',profile:'wide',changes:[]};
 const first=realize(rows,source.options,ref).rows.flatMap(r=>r.windows)[0];
 const title=source.key+'-'+source.options.mode;
 await check(input,ref,title);
 const cmd={id:first.id,scope:'house',fit:true,low:.55,high:2.55};
 await check(input,{...ref,changes:[cmd],palette:'ochre',profile:'flat'},title+'-edited');
}
for(const [key,info] of Object.entries(plans))for(const mode of ['given','blind']){
 const options={...defaults,mode},hash=info.hash[mode];
 const bytes=readFileSync(dir+'workshop/'+key+'-'+mode+'.json');
 assert.equal(sha(bytes),hash);
 await run({rows:JSON.parse(bytes),info,source:{key,options,hash,author:info.author,url:info.url}});
}
const trace=read('cottage-trace.json');
assert.equal(project(trace).marks.length,7);
await run(await prepare(trace,defaults));
writeFileSync('docs/hybrid/glb-check.json',JSON.stringify(report,null,2)+'\n');
console.log(Object.keys(report).length,validator.version(),Math.max(...Object.values(report).map(s=>s.max_um)));
