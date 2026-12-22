import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

const fmt=x=>x.toLocaleString('ru',{maximumFractionDigits:2});
const names={geometry:'Геометрический алгоритм',neural:'Сеть GF8.8',switch:'Смена тактики',
 plain:'Обучение без размеров',detail:'Сеть с измерениями',filtered:'Прежняя сеть и фильтр',
 combined:'Новая сеть и фильтр',hybrid:'Смена тактики и фильтр¹'};
const labels={1:'Шире на 30 см',2:'Шире на 20 см',3:'Шире на 10 см',4:'Подоконник ниже на 10 см',
 5:'Только сад',7:'Верх выше на 20 см',8:'Верх выше на 10 см',9:'Верх выше на 30 см',
 10:'Шире на 10 см, верх выше на 20 см',11:'Шире на 10 см, верх выше на 10 см',
 12:'Верх выше на 10 см и выравнивание',13:'Верх выше на 10 см и ритм',
 14:'Верх выше на 20 см и ритм',15:'Верх выше на 20 см и выравнивание'};
const rules={aspect:'Высота при этой ширине',margin:'Отступ от угла',corner:'Отступ от угла',
 pier:'Ширина простенка',spacing:'Просвет между проёмами',lintel:'Запас над окном'};

export function describe(n){
 const high=n.mode==='tall';
 return 'Стена '+n.wall+', этаж '+n.floor+', '+(n.openings.length>1?'проёмы ':'проём ')+n.openings.join(' и ')+
  '. '+rules[n.rule]+' '+fmt(n.actualCm)+' см, '+(high?'максимум ':'минимум ')+fmt(n.limitCm)+
  ' см. '+(high?'Превышение ':'Не хватает ')+fmt(n.shortCm)+' см.';
}
export function totals(runs){
 const sum=k=>runs.reduce((a,b)=>a+b[k],0);
 return [sum('s')/runs.length,sum('a')/runs.length,runs.filter(r=>r.s>=100).length,sum('refused'),sum('repeats')];
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const root='outputs/gf89/', read=k=>JSON.parse(readFileSync(root+k+'.json'));
 const tasks=[], byGroup={};
 for(const group of ['original','extra','reserve']){
  const rows=read(group), hybrid=read(group+'-hybrid');
  assert.equal(rows.length,hybrid.length);
  for(const [i,d] of rows.entries()){
   const h=hybrid[i];
   assert.deepEqual([h.house,h.target],[d.house,d.target]);
   const data=read('rows/'+h.house);
   const attempts=Object.fromEntries(data.actions.map(a=>[a.code,a.result]));
   const runs={...d.runs,hybrid:h};
   const details={};
   for(const [method,r] of Object.entries(runs)){
    const steps=r.trace.map(({code,reason,notes})=>{
     const v=attempts[code];
     assert.ok(labels[code] && (v.ok || reason===v.reason));
     return [labels[code],reason.replaceAll('applied','потеря деталей').replaceAll('outlets','меньше выпусков водостока')||fmt(v.lux)+' лк · A '+fmt(v.a),notes.map(describe),code===r.pick];
    });
    details[method]=[fmt(r.s),fmt(r.a),steps,r.pick===0];
   }
   tasks.push({house:h.house,target:h.target,base:fmt(data.base.lux),details});
  }
  byGroup[group]=rows.map((d,i)=>({...d.runs,hybrid:hybrid[i]}));
 }
 const all=Object.values(byGroup).flat();
 const scores={};
 for(const [key,items] of Object.entries({all,...byGroup})){
  scores[key]=Object.fromEntries(Object.keys(names).map(k=>[k,totals(items.map(x=>x[k]))]));
 }
 console.log(scores.all);
 const raw=JSON.stringify({names,tasks,scores}).replaceAll('<','\\u003c');
 const html=readFileSync(new URL('./reader.html',import.meta.url),'utf8').replace('/*DATA*/',()=>raw);
 writeFileSync(root+'index.html',html);
}
