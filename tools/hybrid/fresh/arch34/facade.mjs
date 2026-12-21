import {generate} from '../synth/core.mjs';
import {ids as cuts} from '../synth/aperture21.mjs';
import {variant} from './audit.mjs';
import {diagnose,roles} from './facadeStudy.mjs';

// The first three comparisons also protect the room-aware control.
const criteria=[
 ['axes',1,'межэтажные оси'],
 ['privateRays',-1,'обзор спален с улицы'],
 ['light',1,'минимум света'],
 ['hits',1,'запрошенные детали'],
 ['drain',1,'выпуск водостока'],
 ['offset',-1,'центр проёмов у входа'],
];
function advantage(a,b){
 for(const [key,direction,label] of criteria){
  if(a[key]===null||b[key]===null)continue;
  if(a[key]!==b[key])return {better:direction*(a[key]-b[key])>0,label};
 }
 return {better:false,label:'порядок при равенстве'};
}

export function bestFacade(rows,pool){
 return pool.reduce((a,b)=>advantage(rows[b],rows[a]).better?b:a);
}

export function rankFacades(rows){
 const control=rows[0];
 const blocked=rows.map(row=>{
  if(row.reason)return [row.reason];
  if(control.reason)return [];
  return criteria.slice(0,3).flatMap(([k,d,label])=>control[k]!==null&&
   (row[k]===null||d*(row[k]-control[k])<0)?[label]:[]);
 });
 const pool=rows.map((_,i)=>i).filter(i=>!blocked[i].length);
 if(!pool.length)throw Error('Фасады · '+[...new Set(blocked.flat())].join(' / '));
 return {index:bestFacade(rows,pool),blocked};
}

function alternatives(input){
 const list=[{composition:'balanced',rhythm:'regular',order:'observe'}];
 const order=input.roof==='gable'?'gable':'entry';
 for(const composition of ['balanced','quiet','open']){
  for(const rhythm of ['regular','paired'])list.push({composition,rhythm,order});
 }
 return list;
}
function explanation(control,selected,changed,label){
 const text=['Раскладка «'+selected.layoutName+'». Окон — '+selected.windows+'.'];
 if(changed===null)text.push('Контроль отклонён. '+control.reason);
 else if(changed)text.push('Проёмы изменились. Преимущество перед контролем — '+label+'.');
 else text.push('Проёмы совпали с контрольной раскладкой.');
 if(selected.axes!==null)text.push('Совпадение осей — '+Math.round(selected.axes*100)+' %.');
 if(selected.light!==null)text.push('Минимум небесного света в расчётных точках — '+selected.light.toFixed(1)+' лк.');
 if(selected.privateRays!==null)text.push('Прямых лучей с улицы к точкам спален — '+selected.privateRays+' из '+selected.observers+'.');
 if(selected.unavailable)text.push(selected.unavailable);
 return text.join(' ');
}
export function chooseFacade(lib,input,plan,{measure,rank=rankFacades,projectWindows}={}){
 const base={...input,rooms:plan.zones,roles:roles(lib,input)};
 if(input.decor)base.decor={...input.decor,forbid:[...new Set([...(input.decor.forbid??[]),...cuts])]};
 const options=alternatives(input).map(v=>({...base,...v}));
 const cache=new Map();
 const candidates=options.map(data=>{
  const name=[data.composition,data.rhythm,data.order].join('/');
  const result=variant(()=>{
   if(projectWindows)data.fixed=projectWindows(generate(lib,data));
   const house=generate(lib,data);
   const study=diagnose(house,plan,cache);
   if(projectWindows&&!(study.light>0))throw Error('Нет света в контрольной точке');
   return {...study,...measure?.(house)};
  });
  if(result.error)return {name,reason:result.error};
  return {name,...result};
 });
 const {index,blocked,previous,loss=[]}=rank(candidates);
 const selected=candidates[index],control=candidates[0];
 for(const repeat of cache.get(selected.rayGeometry).leaveOut)repeat();
 const changed=control.reason?null:selected.layout!==control.layout;
 const lostOn=i=>loss[i]??advantage(selected,candidates[i]).label;
 const report={control,selected,changed,...(previous?{previous}:{}),
  explanation:explanation(control,selected,changed,changed?lostOn(0):null),
  candidates:candidates.map((row,i)=>({...row,blocked:blocked[i],
   lostOn:blocked[i].length||i===index?null:lostOn(i)}))};
 if(projectWindows&&previous)report.previousFixed=options[candidates.indexOf(previous)].fixed;
 return {input:options[index],report};
}
