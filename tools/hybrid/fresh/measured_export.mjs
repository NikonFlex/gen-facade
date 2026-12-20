// Сборка обратно проверяемых GLB из данных F5/F20.
import {createRequire} from 'node:module';
import {resolve} from 'node:path';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {orient,infill,cover,panel} from './measured.mjs';
const root=resolve('tmp/hybrid/fresh'),dir=root+'/viewer/',out=root+'/measured/';
const T=await import(dir+'three.module.js');
const {GLTFExporter}=await import(dir+'GLTFExporter.js');
const validator=createRequire(root+'/export/package.json')('gltf-validator');
const palette={wall:0xf0e3c9,frame:0xfaf8ef,leaf:0xb95032,glass:0x74a7b6,roof:0x425366};
const mats=Object.fromEntries(Object.entries(palette).map(([name,color])=>
 [name,new T.MeshStandardMaterial({name,color,side:T.DoubleSide,roughness:.85})]));
globalThis.FileReader=class{
 async readAsArrayBuffer(blob){
  this.result=await blob.arrayBuffer();this.onloadend();
 }
};
function add(parent,g,tag){
 const material=({transom:'glass',jamb:'frame'})[tag.kind]||tag.kind;
 const mesh=new T.Mesh(g,mats[material]);
 mesh.name=[tag.side,tag.mark,tag.kind,parent.children.length].filter(x=>x!=null).join('_');
 mesh.userData=tag;
 parent.add(mesh);
}
function block(parent,[pos,size],tag){
 const g=new T.BoxGeometry(...size);
 g.deleteAttribute('uv');
 g.translate(...pos);
 add(parent,g,tag);
}
function roof(scene,home){
 for(const [a,b,c,d] of cover(home)){
  const g=new T.BufferGeometry();
  const corners=d?[a,b,c,a,c,d]:[a,b,c];
  g.setAttribute('position',new T.Float32BufferAttribute(corners.flat(),3));
  g.computeVertexNormals();
  add(scene,g,{kind:'roof'});
 }
}
function glass(scene,home,o){
 const group=new T.Group();
 group.name=o.id;
 group.userData={...o,dimensions:'mm',axis:'centre from left, seen outside'};
 for(const part of infill(o)){
  block(group,panel(home,o,part),{kind:part.kind,side:o.side,mark:o.id});
 }
 scene.add(group);
}
function build(home){
 const scene=new T.Scene();
 scene.name=home.title;
 scene.userData={author:'Jiri Lev, architect',reference:home.url,source_sha256:home.pdf,
  passport_sha256:home.passport,unit:'m',north:'-Z by elevation labels, not true north',up:'+Y',
  status:'design WIP, study reconstruction, no approval for construction or training',
  ridge_m:home.roof.ridge,alternative_rise_m:home.roof.rise_alternative,
  note:'Walls and schedule units only. Door sills assumed 0. Depth, frame details, colors and subdivisions schematic. No roof build-up, cladding or interiors.'};
 for(const w of home.walls){
  const [x,y,z]=w.size;
  const size=home.id==='lev2'?[x,z,y]:[y,z,x];
  block(scene,[orient(home,w.pos),size],{kind:'wall',side:w.wall});
 }
 roof(scene,home);
 for(const o of home.openings)glass(scene,home,o);
 scene.updateMatrixWorld(true);
 return scene;
}
async function run(home){
 const data=await new GLTFExporter().parseAsync(build(home),{binary:true});
 const bytes=new Uint8Array(data);
 const {issues}=await validator.validateBytes(bytes,{maxIssues:20});
 const {numErrors:errors,numWarnings:warnings,numInfos:infos}=issues;
 if(errors||warnings||infos)throw Error(JSON.stringify(issues));
 writeFileSync(out+home.id+'.glb',bytes);
 return {sha256:createHash('sha256').update(bytes).digest('hex'),bytes:bytes.length,errors,warnings,infos};
}
mkdirSync(out,{recursive:true});
const report={};
for(const h of JSON.parse(readFileSync(root+'/measured-input.json'))){
 report[h.id]=await run(h);
}
writeFileSync(root+'/measured-exports.json',JSON.stringify(report,null,2)+'\n');
console.log(report);
