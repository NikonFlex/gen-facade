import {elevation} from './elevation.js';
const $=id=>document.getElementById(id);
const db=await (await fetch('formats.json')).json();
const params=new URLSearchParams(location.search);
const names={all:'Потолок с ответом',linear:'По числу окон',glazing:'По площади окон'};
const factors=['X','W','Z'];
const number=v=>v.toLocaleString('ru-RU',{minimumFractionDigits:3,maximumFractionDigits:3});
let method=Object.hasOwn(names,params.get('method'))?params.get('method'):'all';
for(const id of ['home','threshold']){
 if([...$(id).options].some(o=>o.value===params.get(id)))$(id).value=params.get(id);
}
for(const id of factors)$(id).checked=(params.get('vary')??'XWZ').includes(id);
for(const id of ['glazed','frame','worst'])$(id).checked=params.get(id)==='1';
function cards(value,base){
 $('cards').replaceChildren();
 for(const [key,name] of Object.entries(names)){
  const item=value[key],button=document.createElement('button');
  const hint=item?'От '+number(item.lo)+' до '+number(item.hi):'Исходный потолок '+number(base.f1);
  button.innerHTML=name+'<b>'+number(item?item.mean:value.f1)+'</b><small>'+hint+'</small>';
  button.setAttribute('aria-pressed',String(key===method));
  button.onclick=()=>{method=key;draw()};
  $('cards').append(button);
 }
}
function sides(data,shown,frame,house){
 const labels=house==='kit'?{S:'−Y',E:'+X',N:'+Y',W:'−X'}:{S:'Юг',E:'Восток',N:'Север',W:'Запад'};
 const width=Math.max(...data.plan.map(r=>r.length));
 const height=Math.max(...data.plan.map(r=>r.pitch*r.level+r.peak))+.2;
 $('sides').innerHTML=Object.entries(labels).map(([k,title])=>{
  const rows=data.plan.map((r,i)=>({...r,i})).filter(r=>r.side===k);
  const items=rows.map(r=>elevation(r,{accepted:data.rows[r.i][shown.path[r.i]]},{frame})).join('');
  return '<figure><figcaption><b>'+title+'</b><small>'+rows[0].length+' м</small></figcaption><svg viewBox="-0.2 -'+height+' '+(width+.4)+' '+(height+.4)+'" role="img" aria-label="'+title+'"><g transform="scale(1 -1)">'+items+'</g></svg></figure>';
 }).join('');
}
function draw(){
 const house=$('home').value;
 const data=db[house+($('glazed').checked?'-glazed':'')];
 $('frameLabel').hidden=house!=='skr';
 const frame=house==='skr'&&$('frame').checked;
 const metric=(frame?'frame':'mask')+$('threshold').value;
 const key=factors.filter(k=>$(k).checked).join('');
 const value=data.scores[metric][key],item=value[method];
 const shown=item?item[$('worst').checked?'worst':'best']:value;
 cards(value,data.scores[metric]['']);
 $('size').textContent=value.counts.reduce((x,y)=>x+y)+' разных вариантов по всем рядам';
 $('extreme').hidden=!item||item.ties===1;
 $('desc').textContent=item?'На карточке средний F1 при равномерном выборе из '+item.ties.toLocaleString('ru-RU')+' равноценных решений. На чертеже '+(item.ties===1?'единственное решение.':$('worst').checked?'худшее из них по известному ответу.':'лучшее из них по известному ответу.'):'Показан один из вариантов с максимальным F1. Он выбран после раскрытия всех окон. Нажмите на соседние карточки, чтобы проверить доступный без ответа выбор.';
 $('matches').textContent=shown.tp+' совпадений из '+shown.n+' предложений · '+data.total+' целей · F1 '+number(shown.f1);
 sides(data,shown,frame,house);
 const source=house==='skr'?(frame?'Контур взят с фасада.':'Ширина и ось из плана, низ и верх по раме фасада.')+' Спорная отметка N2.1 включена.':house==='kit'?'Фронтонные окна в IFC круглые.':'Рабочий проект. Размеры взяты из цепей и ведомости.';
 $('note').textContent=source+' Двери показаны с условной высотой. Шкала форматов расширена после знакомства с проектами. Сравнение показывает геометрическое совпадение, оценку композиции проводят отдельно.';
}
for(const input of document.querySelectorAll('input,select'))input.onchange=draw;
draw();
