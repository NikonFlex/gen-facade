import {geometryOnly} from './core.mjs';
import {project24} from './project24.mjs';
import {recommendGarden} from './garden24.mjs';
import {plots,styles,validate} from './yard.mjs';
import {chooseYard,compareYards} from './yardChoice.mjs';

function settings(lib,base,locks){
 if(base?.version!=='2.5'||!base.input||!base.yard)throw Error('Нужен проект 2.5');
 if(!Array.isArray(locks))throw Error('Нужен список фиксаций');
 const fields=new Set([...Object.keys(lib.defaults),'decor','gableForm','upper'].map(k=>'input.'+k));
 for(const k of Object.keys(project24(lib.houses,new URLSearchParams())))fields.add('yard.'+k);
 for(const key of locks)if(!fields.has(key))throw Error('Неизвестная фиксация '+key);
 return fields;
}

// Compare the parsed state with the request so project24 cannot silently substitute defaults.
function build(lib,project){
 const {input,yard}=project;
 const parsed=project24(lib.houses,new URLSearchParams(yard));
 for(const k of new Set([...Object.keys(parsed),...Object.keys(yard)])){
  if(!Object.hasOwn(parsed,k)||parsed[k]!==yard[k])throw Error('Неверный параметр yard.'+k);
 }
 const h=geometryOnly(lib,structuredClone(input));
 if(h.c.floors>2)throw Error('Поддерживаются только 1–2 этажа');
 if(h.c.grade||h.c.site)throw Error('Отключите отдельный подход и задайте уклон дома 0%');
 const card=lib.houses.find(c=>c.id===yard.house);
 const garden=yard.garden==='auto'?recommendGarden(card.style).index:Number(yard.garden);
 const rows=compareYards(h,plots[yard.plot],styles[garden],{sign:yard.grade,front:yard.front,day:yard.day});
 if(!rows.length)throw Error('Нет места для прохода и площадки');
 const index=yard.row??(yard.priority==='base'?0:rows.indexOf(chooseYard(rows,yard.priority)));
 if(!rows[index])throw Error('Недоступная площадка '+index);
 const {plan}=rows[index];
 validate(plan);
 const shape=JSON.stringify([h.storeys,h.planes,h.walls.map(w=>[w.top,w.openings]),h.platforms,
  yard.grade,plan.ring,plan.zones,plan.route,plan.items,plan.beds]);
 return {value:{project,index},shape,rowCount:rows.length};
}

function apply(lib,base,patch,locks,fields){
 if(!patch||typeof patch!=='object'||Array.isArray(patch))throw Error('Нужен объект правок');
 const project=structuredClone(base);
 for(const [section,changes] of Object.entries(patch)){
  if(!['input','yard'].includes(section)||!changes||typeof changes!=='object'||Array.isArray(changes))
   throw Error('Неверный раздел '+section);
  for(const [key,value] of Object.entries(changes)){
   const path=section+'.'+key;
   if(!fields.has(path)||path==='yard.house')throw Error('Недоступный параметр '+path);
   const prior=section==='input'&&!Object.hasOwn(project.input,key)?lib.defaults[key]:project[section][key];
   if(locks.includes(path)&&JSON.stringify(prior)!==JSON.stringify(value))
    throw Error('Закреплён параметр '+path);
   project[section][key]=structuredClone(value);
  }
 }
 return build(lib,project);
}

export function edit210(lib,base,patch,locks=[]){
 return apply(lib,base,patch,locks,settings(lib,base,locks)).value;
}

function* proposals(lib,{input,yard},rowCount){
 const c={...lib.defaults,...input};
 yield {input:{width:c.width+1}};
 yield {yard:{grade:yard.grade===1?-1:1}};
 yield {input:{depth:c.depth-1}};
 yield {input:{floors:3-c.floors}};
 yield {input:{width:c.width-1}};
 yield {input:{depth:c.depth+1}};
 yield {input:{seed:c.seed+1}};
 for(let row=0;row<rowCount;row++)if(row!==yard.row)yield {yard:{row}};
 for(const plot of plots.keys())if(plot!==yard.plot)yield {yard:{plot}};
 for(const i of styles.keys())if(String(i)!==yard.garden)yield {yard:{garden:String(i)}};
}

export function variants210(lib,base,{locks=[],count=3,patches}={}){
 if(!Number.isSafeInteger(count)||count<1)throw Error('Нужно положительное целое число вариантов');
 const fields=settings(lib,base,locks);
 const {shape:original,rowCount}=build(lib,structuredClone(base));
 const seen=new Set([original]);
 const variants=[],rejected=[];
 let attempt=0;
 for(const patch of patches??proposals(lib,base,rowCount)){
  try{
   const {value,shape}=apply(lib,base,patch,locks,fields);
   if(seen.has(shape))throw Error('Геометрия дома и участка повторяется');
   seen.add(shape);
   variants.push(value);
   if(variants.length===count)break;
  }catch(error){
   rejected.push({attempt,reason:error.message});
  }
  attempt++;
 }
 const missing=count-variants.length;
 return {variants,rejected,missing,reason:missing?'Найдено '+variants.length+' из '+count+' разных допустимых вариантов':''};
}
