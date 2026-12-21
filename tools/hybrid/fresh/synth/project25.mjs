import {project24} from './project24.mjs';
import {chooseYard,compareYards} from './yardChoice.mjs';
import {plots,styles} from './yard.mjs';
import {recommendGarden} from './garden24.mjs';

const prefix='#gf25=';
export function snapshot25(input,yard,camera,focus=false){
 return {version:'2.5',input,yard:{...yard},camera,focus};
}
export function link25(project){
 return prefix+encodeURIComponent(JSON.stringify(project));
}
export function restore25(cards,text){
 const p=JSON.parse(text.startsWith(prefix)?decodeURIComponent(text.slice(prefix.length)):text);
 if(p?.version!=='2.5'||typeof p.focus!=='boolean'||!p.input||typeof p.input!=='object'||Array.isArray(p.input)||
    !Array.isArray(p.camera)||p.camera.length!==3||!p.camera.every(Number.isFinite)||
    p.camera[1]<0||p.camera[1]>Math.PI/2||p.camera[2]<.25||p.camera[2]>8)
  throw Error('Нужен проект GenFacade 2.5 с параметрами дома и камеры');
 const yard=project24(cards,new URLSearchParams(p.yard));
 for(const [key,value] of Object.entries(yard))
  if(p.yard?.[key]!==value)throw Error('Неизвестный параметр участка · '+key);
 return snapshot25(p.input,yard,p.camera,p.focus);
}
export function layout25(rows,{row,priority}){
 if(!rows.length)throw Error('Нет места для прохода и площадки');
 if(row===undefined)return priority==='base'?0:rows.indexOf(chooseYard(rows,priority));
 if(!rows[row])throw Error('Площадка недоступна');
 return row;
}
export function garden25(h,state,card){
 if(h.c.grade||h.c.site)throw Error('Для сада отключите отдельную схему подхода и задайте уклон дома 0%');
 const rec=recommendGarden(card.style);
 const auto=state.garden==='auto',style=styles[auto?rec.index:Number(state.garden)];
 const {grade:sign,front,day}=state;
 const rows=compareYards(h,plots[state.plot],style,{sign,front,day});
 const index=layout25(rows,state);
 return {style,rows,index,reason:auto?rec.reason:style.description};
}
export function peers25(cards,base){
 return cards.filter(c=>c.input.plan===base.input.plan&&c.input.floors===base.input.floors&&c.locked===base.locked);
}
