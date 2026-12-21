import {panel31} from './panel31.mjs';
import {recommend28} from './compat28.mjs';
import {variants210} from './variants210.mjs';
import {plots,styles} from './yard.mjs';
import {catalog21} from './registry21.mjs';

const names=new Map(catalog21.map(([id,,,label])=>[id,label]));
const fields={'input.width':'Ширина','input.depth':'Глубина','input.floors':'Этажи','input.seed':'Зерно','input.upper':'Контур верха',
 'yard.plot':'Участок','yard.grade':'Рельеф','yard.garden':'Сад','yard.row':'Площадка'};
function describe(base,next){
 const diff=[];
 for(const [key,name] of Object.entries(fields)){
  const [section,k]=key.split('.'),v=next[section][k];
  if(JSON.stringify(v)===JSON.stringify(base[section][k]))continue;
  const caption={plot:plots[v]?.name,garden:styles[v]?.name,grade:v===1?'Подъём':v===-1?'Спуск':'Ровный',row:v+1};
  diff.push(name+' → '+(caption[k]??v));
 }
 return diff.join(', ');
}
function repairs(lib,project,show){
 const rows=recommend28(lib,project.input);
 for(const {id,reason,patch,lost} of rows){
  const text=names.get(id)+' · '+reason+(lost.length?' · Исчезнут '+lost.map(n=>names.get(n)).join(', '):'');
  show(text,patch&&{...project,input:{...project.input,...patch}});
 }
 if(!rows.length)show('Среди девяти проверяемых деталей серии 2.4 пропусков нет.');
}
export function controls30(lib,snapshot,open){
 const get=id=>document.getElementById(id);
 const out=get('results30'),locks=get('locks30');
 for(const [key,name] of Object.entries(fields)){
  const label=document.createElement('label'),box=document.createElement('input');
  box.type='checkbox';box.value=key;
  label.append(box,name);locks.append(label);
 }
 function show(text,project){
  const line=document.createElement('p');
  line.textContent=text;
  if(project){
   const b=document.createElement('button');
   b.textContent='Применить';b.onclick=()=>open(project);line.append(' ',b);
  }
  out.append(line);
 }
 function run(fn){
  out.replaceChildren();
  try{fn(snapshot())}catch(e){show(e.message)}
 }
 get('compat30').onclick=()=>run(p=>repairs(lib,p,show));
 get('choices30').onclick=()=>run(p=>{
  const selected=[...locks.querySelectorAll(':checked')].map(box=>box.value);
  const result=variants210(lib,p,{locks:selected});
  for(const {project} of result.variants)show(describe(p,project),project);
  if(result.missing)show(result.reason+' · '+[...new Set(result.rejected.map(r=>r.reason))].join(' · '));
 });
 const clear=()=>out.replaceChildren();
 locks.onchange=clear;
 const reset=panel31(lib,snapshot,open);
 return house=>{clear();reset(house)};
}
