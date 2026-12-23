import assert from 'node:assert/strict';
import {existsSync,readFileSync,writeFileSync,mkdirSync,renameSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {loadHouse} from '../gf5/measure.mjs';
import {preview,lib} from '../gf88/scan.mjs';
import {lab} from '../fresh/synth/colour.mjs';
import {structure} from '../gf817/confirm.mjs';
import {score,themes} from '../gf819/scan.mjs';
import {setup,trial,projectFor} from './engine.mjs';

export const root='outputs/gf9/';
export const read=file=>JSON.parse(readFileSync(root+file));
export function save(file,value){
 const path=root+file;
 assert(!existsSync(path));
 writeFileSync(path+'.part',JSON.stringify(value),{flag:'wx'});
 renameSync(path+'.part',path);
}
const steps=[0,10,20,30];
export const geometry=steps.flatMap(dw=>steps.flatMap(up=>
 (dw||up?[0,1]:[0]).map(scope=>({dw,up,scope,material:'keep',theme:-1}))));
export const palettes=Object.entries(themes).flatMap(([material,ids])=>ids.map(theme=>({material,theme})));
export const studyActions=[...geometry.slice(1),...palettes.map(p=>({...geometry[0],...p}))];

export function row(r){
 if(!r.ok)return r;
 const finish=Object.fromEntries(Object.keys(themes).map(k=>[k,score(k,r).s]));
 return {...r,finish};
}

function contextFeatures(state){
 const {ctx,before:h,base:b}=state;
 const c=ctx.project.input;
 return [c.width,c.depth,c.level,c.floors,c.rise,h.walls.length,h.decor.parts.length,
  c.neighbours.length,b.lux,b.privateRays,b.mainShare,b.contrast??-1,b.a,
  ...['flat','hip','gable','shed'].map(r=>+(c.roof===r)),
  ...['base','entry','plain'].map(v=>+(c.finish===v)),
  ...Object.keys(themes).map(m=>+(c.material===m)),...lab(b.main),...lab(b.trim)];
}

function windowFeatures(state){
 const {nodes}=structure(state.ctx.project,state.before);
 return nodes.map(o=>{
  const parts=state.before.decor.parts.filter(p=>p.wall===o.wall&&p.opening===o.index);
  const related=nodes.filter(n=>n!==o&&n.wall===o.wall);
  return [+ (o.use==='living'),o.floor,o.area,o.u/o.length,o.width,o.height,
   o.u-o.from-o.width/2,o.to-o.u-o.width/2,o.floor*state.before.c.level-o.t,
   parts.length,related.length,related.filter(n=>Math.abs(n.u-o.u)<.15).length,
   related.filter(n=>n.floor===o.floor&&n.width===o.width).length];
 });
}

function estimate(state,g){
 const p=projectFor(state,g);
 const widths=state.before.walls.map(w=>w.length);
 const {projected,edge,clear,lintel,aspect,gap,grid,heads,glass,delta}=preview(
  state.ctx.project,p,widths,5);
 return {projected,edge,clear,lintel,aspect,gap,grid,heads,glass,delta};
}

function colorEstimate({theme,material},share){
 const colors=lib.themes[theme].colors;
 const trim=lab(colors.trim);
 const distance=key=>Math.hypot(...lab(colors[key]).map((v,i)=>v-trim[i]));
 const contrast=share*distance('main')+(1-share)*distance('accent');
 const f={...colors,contrast,material,mainShare:share};
 return {theme,material,contrast,score:score(material,f).s};
}

export function describe(state){
 const features=contextFeatures(state),nodes=windowFeatures(state);
 assert(features.every(Number.isFinite)&&nodes.length&&nodes.flat().every(Number.isFinite));
 return {base:row(state.base),features,nodes,previews:geometry.map(g=>estimate(state,g)),
  colors:palettes.map(p=>colorEstimate(p,state.base.mainShare))};
}

export function openHouse({source,dir}){
 return setup(loadHouse({id:source,dir}));
}

function study(state){
 const seen=new Map();
 return studyActions.map(action=>{
  const key=JSON.stringify(projectFor(state,action).input);
  if(!seen.has(key))seen.set(key,row(trial(state,action)));
  return {action,result:seen.get(key)};
 });
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [split,part='0',total='1',limit='100']=process.argv.slice(2);
 assert(['train','test','reserve'].includes(split));
 mkdirSync(root+split,{recursive:true});
 for(const [i,item] of read(split+'.json').slice(0,+limit).entries()){
  const file=split+'/'+item.id+'.json';
  if(i%+total!==+part||existsSync(root+file))continue;
  const start=Date.now(),state=openHouse(item),doc=describe(state);
  if(split==='train')doc.rows=study(state);
  save(file,{id:item.id,key:item.key,...doc});
  console.log(item.id,Date.now()-start,doc.rows?.filter(r=>r.result.ok).length);
 }
}
