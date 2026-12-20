import {Scene} from './three.module.js';
import {GLTFExporter} from './GLTFExporter.js';
import {build} from './workshop_scene.mjs';

// X на восток, Y вверх, север вдоль −Z. Начало у юго-западного угла.
export async function glb(model,view,source){
 const scene=new Scene();
 scene.name='Facade study';
 scene.userData={unit:'m',north:'-Z',author:source.author,reference:source.url,
  source_hash:source.hash,source_kind:source.key==='trace'?'measured drawing':'workshop plan',
  mode:source.options.mode,project:source.key,
  note:'Study model. Opening heights are proposals. No construction or structural verification.'};
 const house=build(model,{...view,selected:null});
 const {mats}=house.userData;
 house.userData={};
 for(const obj of house.children)obj.geometry.deleteAttribute('uv');
 for(const [name,mat] of Object.entries(mats)){
  mat.name=name;
  // Переход sRGB → linear даёт разные младшие разряды в Chromium и Node.
  for(const key of 'rgb')mat.color[key]=Number(mat.color[key].toFixed(8));
 }
 house.rotation.x=-Math.PI/2;
 house.name='Envelope';
 scene.add(house);scene.updateMatrixWorld(true);
 try{
  return await new GLTFExporter().parseAsync(scene,{binary:true});
 }finally{
  house.children.forEach(o=>o.geometry.dispose());
  Object.values(mats).forEach(m=>m.dispose());
 }
}
