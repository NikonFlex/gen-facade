import {writeFileSync} from 'node:fs';
import {generate,wallImage} from '../fresh/synth/core.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {root,sample} from './run.mjs';
import {extended} from './menu.mjs';

const houses=sample(),decisions=read(root+'decisions.json');
const fmt=(x,n=1)=>x.toLocaleString('ru',{maximumFractionDigits:n});
function example(id,target,index,accepted){
 const item=houses.find(x=>x.id===id);
 const doc=read(root+'rows/'+id+'.json');
 const bank=read(root+'menu/'+id+'.json');
 const step=decisions.find(x=>x.id===id&&x.target===target);
 const code=accepted?step.extended.pick:step.previous.code;
 const next=extended(item,doc).get(code);
 const r=bank.actions.find(v=>v.code===code).result;
 const h=[item.project,next].map(p=>generate(lib,structuredClone(p.input)));
 const renders=h.map((model,i)=>{
  const w=model.walls[index],svg=wallImage(model,w);
  const title=i?(accepted?'Согласованная правка':'Отклонённая правка'):'Исходник';
  return '<figure><figcaption>'+title+'</figcaption><img alt="'+title+'" src="data:image/svg+xml;base64,'+
   Buffer.from(svg).toString('base64')+'"></figure>';
 });
 const gap=model=>{
  const [a,b]=model.walls[index].openings;
  return fmt((b.u-a.u-(a.width+b.width)/2)*100);
 };
 const sym=step.previous.violations.find(v=>v.wall===index+1&&v.rule==='симметрия');
 const text=accepted?
  'Окна гостиной на трёх стенах стали шире на 10 см. На этой стене обе пары раздвинули на 5 см с каждой стороны. Простенок до правки — '+gap(h[0])+' см, после — '+gap(h[1])+' см. Оси по этажам совпадают.':
  'Совпадение окон с их отражением относительно центра стены снизилось с '+fmt(sym.before,3)+' до '+fmt(sym.after,3)+'. '+
  (step.previous.violations.some(v=>v.rule==='верх')?'Линия верха разошлась на 10 см.':'Из контролируемых свойств композиции изменился в худшую сторону только показатель симметрии. Видимость этой разницы требует оценки человеком.');
 return '<section><small>'+id+'　/　Стена '+(index+1)+'　/　Цель +'+target+'% света</small><h2>'+
 (accepted?'Сохранённый ритм пары':id==='461-h10'?'Нарушена линия верха':'Пограничный случай на асимметричной стене')+
 '</h2><p>'+text+'</p><div>'+renders.join('')+'</div><footer>Самая тёмная гостиная　'+fmt(bank.base.lux)+' → '+fmt(r.lux)+
 ' лк　　 A　'+fmt(bank.base.a)+' → '+fmt(r.a)+'</footer></section>';
}
const html='<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'+
 '<title>Правка окна и композиция</title><style>body{max-width:890px;margin:auto;padding:20px;font:16px/1.5 system-ui;color:#19383c;background:#f4f3ef}section{padding:22px;margin:18px 0;background:white;border-radius:12px}div{display:grid;grid-template-columns:1fr 1fr;gap:12px;background:#edf2f2;padding:12px}figure{margin:0;text-align:center}img{width:100%;height:330px;object-fit:contain;display:block;margin:auto}h1,h2,p{margin:6px 0 12px}small,footer{color:#11665f;font-weight:600}footer{margin-top:12px}figcaption{padding:0 0 10px}@media(max-width:600px){img{height:180px}body,section,div{padding:8px}figure{font-size:13px}}</style>'+
 '<small>GF8.10　/　Три примера</small><h1>Правка окна и композиция</h1><p>Развёртки стен из движка 3.7. Свет рассчитан для всего проекта. A показывает долю выполненных рекомендаций. Рабочая проверка композиции действует отдельно.</p>'+
 example('461-h22',10,6,true)+example('461-h10',5,7,false)+example('481-h36',5,0,false)+'</html>';
writeFileSync(root+'index.html',html);
