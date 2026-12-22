// Exploratory joint request on the first eight diagnostic houses only.
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {generate} from '../fresh/synth/core.mjs';
import {lab} from '../fresh/synth/colour.mjs';
import {check31} from '../fresh/synth/check31.mjs';
import {applyAction,ACTIONS} from '../gf8/actions.mjs';
import {createContext,evaluate} from '../gf8/engine.mjs';
import {save} from '../gf82/run.mjs';
import {diagnostics} from '../gf85/quality.mjs';
import {read,lib} from '../gf88/scan.mjs';
import {screen} from '../gf810/menu.mjs';
import {decorFlags} from '../gf811/decor.mjs';
import {raster} from '../gf815/eyes.mjs';
import {reconstruct} from '../gf816/frames.mjs';
import {confirmHomes,dir} from '../gf817/confirm.mjs';
import {root} from './scan.mjs';

export function reject(previous,next,changes){
 if(!next.flowers)return 'Цветочницы не появились под окнами';
 if(changes.some(x=>x.kind!=='added'||x.id!==54||!x.opening))return 'Изменились другие детали';
 if(!next.japanese)return 'Не сохранён сад';
 if(next.lux<previous.lux-1e-6)return 'Стало темнее';
 if(next.a<previous.a||previous.flags.some((x,i)=>x!==false&&next.flags[i]===false))
  return 'Появилось замечание по архитектуре';
 return '';
}

const add=(p,id)=>applyAction(p,ACTIONS.find(a=>a.id===id));
const model=p=>generate(lib,structuredClone(p.input));
const zones=h=>h.metrics.finishes.zones.map(({wall,from,to,bottom,top,role,material,exposed})=>
 ({wall,from,to,bottom,top,role,material,exposed}));
const flowers=h=>h.decor.parts.filter(d=>d.id===54);

function inspect(ctx,before,previous,project,theme,material){
 const p=add(add(project,'theme_'+theme),'material_'+material);
 if(p.input.decor?.forbid?.includes(54))return {reason:'Цветочницы запрещены в проекте'};
 const proposal=add(p,'decor_54');
 const ev=evaluate(ctx,proposal,['theme','material','window','garden','decor']);
 if(!ev.ok)return {reason:ev.reason};
 const h=model(proposal);
 check31(h);
 assert.deepEqual(screen(before,proposal),[]);
 assert.deepEqual(h.walls,before.walls);
 assert.deepEqual(zones(h),zones(before));
 const {main,roof,trim}=h.colors;
 const contrast=lab(main)[0]-Math.max(lab(roof)[0],lab(trim)[0]);
 if(h.c.material!==material||h.metrics.finishes.exposedMain<=0||main!==lib.themes[theme].colors.main||
    lab(main)[0]<.75||contrast<.25)return {reason:'Не подтверждена светлая стена с тёмной отделкой'};
 const details=flowers(h);
 const attached=details.length>0&&details.every(d=>h.walls[d.wall].openings[d.opening]?.kind==='window');
 // Unchanged roof and identical boundaries/materials of secondary zones.
 const flags=[...ev.signals.checks.map(n=>n===0),...previous.flags.slice(3,5)];
 const accent=h.c.finish==='entry'&&h.metrics.finishes.zones.find(z=>z.role==='accent'&&
  h.walls[z.wall].openings.some(o=>o.kind==='entry'&&o.u>=z.from&&o.u<=z.to));
 flags.push(!accent||accent.main.delta>=.10-1e-6);
 const q=diagnostics(flags.map(pass=>({pass})),h);
 const next={flowers:attached,japanese:ev.signals.garden==='Японский',a:q.a,
  flags:q.rules.map(r=>r.pass),lux:ev.signals.living};
 const reason=reject(previous,next,decorFlags(before,h));
 if(reason)return {reason};
 const without=model(p);
 // Same palette and material, only the requested detail may change.
 assert.deepEqual(without.decor.parts.filter(d=>d.id!==54),h.decor.parts.filter(d=>d.id!==54));
 const wall=details[0].wall;
 const box=[40+Math.ceil(h.walls[wall].length*40),40+Math.ceil(h.c.level*h.c.floors*40)];
 const image=obj=>raster(obj,wall,box);
 const after=image(h),plain=image(without);
 if(after===plain)return {reason:'Деталь не изменила чертёж'};
 return {reason:'',...next,contrast,wall,project:proposal,frames:[image(before),plain,after]};
}

function pilot(item,job){
 const doc=read(dir+'rows/'+item.id+'.json');
 const pick=job.methods.focused;
 if(pick.s!==100)return {id:item.id,reason:'Сначала требуется выполнить просьбу о свете и саде'};
 const selected=doc.actions.find(a=>a.code===pick.pick);
 const previous=selected.result;
 const p=reconstruct(item.project,selected);
 const before=model(p);
 if(flowers(before).length)return {id:item.id,reason:'Цветочницы уже были'};
 const ctx=createContext(lib,item.house);
 const trials=[];
 let winner=null;
 for(const theme of [3,4])for(const material of ['plaster','brick']){
  const {frames,project,...trial}=inspect(ctx,before,previous,p,theme,material);
  const x={theme,material,...trial};
  trials.push(x);
  if(!x.reason&&(!winner||x.a>winner.a||x.a===winner.a&&x.contrast>winner.contrast))
   winner={...x,frames,project};
 }
 return {id:item.id,trials,winner,before:previous.lux};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const jobs=read(root+'diagnosis.json').jobs.filter(j=>j.target===5);
 const result=confirmHomes().slice(0,8).map(item=>{
  const data=pilot(item,jobs.find(j=>j.id===item.id));
  console.log(data.id,data.reason??data.trials.map(t=>t.reason||'ok'));
  return data;
 });
 save(root+'style.json',result);
}
