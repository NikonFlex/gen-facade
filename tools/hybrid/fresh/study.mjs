import {defaults,project} from './trace.mjs';
import {realize} from './workshop_file.mjs';
import {geometry} from './drawing.mjs';
import {elevation} from './paper.mjs';
const $=id=>document.getElementById(id);
function draw(data,changed){
 const first=realize(data.rows,defaults,{changes:[],profile:'wide',palette:'chalk'});
 const id=first.rows.flatMap(r=>r.windows)[0].id;
 const request={id,scope:'house',fit:false,low:.5,high:2.5};
 const record={changes:changed?[request]:[],profile:'wide',palette:'chalk'};
 const state=realize(data.rows,defaults,record);
 const model=geometry(state,data.info.hip);
 $('view').innerHTML=elevation(model,'E',{palette:'chalk',selected:null});
 $('caption').textContent=changed?'Все пять окон · низ 500 мм, верх 2500 мм. Оси и ширины сохранены.':'Все пять окон · низ 900 мм, верх 2100 мм. Дверь условно высотой 2100 мм.';
 for(const i of ['base','edit'])$(i).setAttribute('aria-pressed',String((i==='edit')===changed));
}
try{
 const sample=project(await(await fetch('cottage-trace.json')).json());
 $('base').onclick=()=>draw(sample,false);
 $('edit').onclick=()=>draw(sample,true);
 draw(sample,false);
}catch(e){$('caption').textContent='Ошибка примера. '+e.message}
