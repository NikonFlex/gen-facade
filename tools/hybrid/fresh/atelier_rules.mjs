// D34. One explicit proposition per selected research question, scoped to D28.
export const rules={
 '01':'Над каждым нижним окном есть окно на той же оси',
 '02':'В рядах окон разной высоты совпадает верх',
 '03':'В каждом ряду от трёх окон равны шаги между осями',
 '04':'Уличные проёмы зеркальны относительно середины стены',
 '09':'Главная дверь выходит на улицу (юг)',
 '22':'Одинаковые форматы на смежных сторонах встречаются чаще случайного',
 '28':'В пределах этажа форматы чаще совпадают на одной стене, чем на разных',
 '34':'Под каждой вершиной фронтона на верхнем этаже есть окно по центру',
 '54':'Площадь окон на северной стороне больше, чем на южной',
 '56':'Центр каждой группы окон совпадает с серединой её пролёта',
 '70':'Хватает места по бокам под обрамление шириной 120 мм без касания',
 '77':'Во всех четырёх версиях сохранены размеры плана, зоны, этажность и оси обеих дверей'
};
const mm=x=>Math.round(x*1000)+' мм';
const pct=x=>(100*x).toFixed(1)+'%';
const range=a=>Math.max(...a)-Math.min(...a);
const height=o=>o.top-o.low;
const same=(a,b)=>Math.abs(a.width-b.width)<=.00100001&&Math.abs(height(a)-height(b))<=.00100001;
const fraction=arr=>arr.filter(Boolean).length/arr.length;
const brief=h=>JSON.stringify([h.w,h.d,h.hall,h.cross,h.center,h.levels,...['entry','patio'].map(k=>
 h.openings.filter(o=>o.kind===k).map(o=>[o.side,o.level,o.x]))]);

export function audit(h,variants){
 const out={}, ops=h.openings, win=ops.filter(o=>o.kind==='window');
 function deviations(id,values,missing){
   const max=Math.max(...values);
   out[id]=values.length?[max<=.00100001,'Максимальное отклонение '+mm(max)]:[null,missing];
 }
 function greater(id,a,b,caption){
   out[id]=a.length&&b.length?[fraction(a)>fraction(b),caption+' '+pct(fraction(a))+' / '+pct(fraction(b))]:[null,'Мало пар для сравнения'];
 }
 const axes=[],tops=[],steps=[],mirror=[],apex=[],groups=[],free=[];
 for(const side of 'SENW'){
   const front='SN'.includes(side),length=front?h.w:h.d;
   const cuts=front?[0,h.center-h.hall/2,h.center+h.hall/2,h.w]:[0,h.cross,h.d];
   for(let f=0;f<h.levels;f++){
     const row=ops.filter(o=>o.side===side&&o.level===f).sort((a,b)=>a.x-b.x);
     const windows=row.filter(o=>o.kind==='window');
     if(f>0){
       for(const lower of win.filter(o=>o.side===side&&o.level===f-1))
         axes.push(Math.min(length,...windows.map(o=>Math.abs(lower.x-o.x))));
     }
     if(windows.length>1&&range(windows.map(height))>.00100001)tops.push(range(windows.map(o=>o.top)));
     if(windows.length>2)steps.push(range(windows.slice(1).map((o,i)=>o.x-windows[i].x)));
     if(side==='S')row.forEach((o,i)=>{
       const b=row[row.length-1-i];
       mirror.push(Math.max(Math.abs(o.x+b.x-length)+Math.abs(o.width-b.width)/2,Math.abs(o.low-b.low),Math.abs(o.top-b.top)));
     });
     if(front&&h.roof==='gable'&&f===h.levels-1)
       apex.push(Math.min(length,...windows.map(o=>Math.abs(o.x-length/2))));
     for(let i=0;i<cuts.length-1;i++){
       const xs=windows.filter(o=>o.cell===i).map(o=>'NW'.includes(side)?length-o.x:o.x);
       if(xs.length)groups.push(Math.abs(Math.max(...xs)+Math.min(...xs)-cuts[i]-cuts[i+1])/2);
     }
     let end=0;
     for(const o of row){
       free.push(o.x-o.width/2-.12-end);
       end=o.x+o.width/2+.12;
     }
     free.push(length-end);
   }
 }
 deviations('01',axes,'Нет двух этажей с нижними окнами');
 deviations('02',tops,'Нет рядов с разными высотами');
 deviations('03',steps,'Нет ряда из трёх окон');
 deviations('04',mirror,'Нет уличных проёмов');
 const entries=ops.filter(o=>o.kind==='entry');
 out['09']=[entries.length===1&&entries[0].side==='S','Сторона входа — '+(entries.map(o=>o.side).join(', ')||'входа нет')];
 const pairs=[],adjacent=[],within=[],across=[];
 for(const [i,a] of win.entries())for(const b of win.slice(i+1)){
   const eq=same(a,b);
   pairs.push(eq);
   if('SN'.includes(a.side)!=='SN'.includes(b.side))adjacent.push(eq);
   if(a.level===b.level)(a.side===b.side?within:across).push(eq);
 }
 // Under a uniform permutation each adjacent pair draws two distinct windows.
 greater('22',adjacent,pairs,'Соседние стороны / ожидание при перестановке форматов');
 greater('28',within,across,'На одной / на разных стенах');
 deviations('34',apex,'Нет треугольного фронтона');
 const area=s=>win.filter(o=>o.side===s).reduce((sum,o)=>sum+o.width*height(o),0);
 out['54']=[area('N')>area('S')+1e-8,'Север / юг — '+area('N').toFixed(2)+' / '+area('S').toFixed(2)+' м²'];
 deviations('56',groups,'Нет оконных групп');
 out['70']=[Math.min(...free)>1e-8,'Минимальный остаток до соседней рамки или угла '+mm(Math.min(...free))];
 const n=variants.filter(v=>brief(v)===brief(h)).length;
 out['77']=variants.length===4&&new Set(variants.map(v=>v.style)).size===4?[n===4,'Совпало версий с этой схемой — '+n+' из 4']:[null,'Нет полного комплекта'];
 return out;
}

// Six links per style from the original D28 gallery. Explanations reconstructed
// from make() and build(), not a log of an architect's decisions.
export function decisions(h){
 const out=[],s=h.style,windows=h.openings.filter(o=>o.kind==='window');
 const street=windows.filter(o=>o.side==='S'&&!o.level);
 const front=street[0],yard=windows.find(o=>o.side==='N'&&!o.level);
 const delta=h.center-h.w/2;
 const position=Math.abs(delta)<.001?'по центру стены':'со смещением на '+mm(Math.abs(delta))+(delta<0?' влево':' вправо');
 const dims=o=>Math.round(o.width*1000)+' × '+mm(height(o));
 const card=(code,title,view,text,kind='Решение')=>out.push({code,title,view,text,kind});
 if(s===1)card('01','Окна над окнами',1,h.levels===2?
   'На втором этаже повторил оси всех '+street.length+' нижних окон со стороны улицы. Ещё одно окно поставил над дверью.':
   'Здесь один этаж. Вертикальное выравнивание между этажами из этой карточки не понадобилось.',h.levels===2?'Решение':'Нет условия');
 if(s<2)card('02','Что выровнять у разных окон',2,
   'Справа поставил подоконники первого этажа на '+mm(front.low)+' и 1 480 мм. Верх обоих окон оставил на '+mm(front.top)+' от пола. Так разная высота окон не прерывает линию верха.');
 if(s===0)card('03','Ритм по сторонам входа',1,street.length===4?
   'Оба боковых пролёта не уже 4,45 м. Вместо одного широкого окна в каждом поставил пару узких на 27% и 73% ширины пролёта. Между парами оставил вход.':
   'Более узкий боковой пролёт меньше 4,45 м. Оставил по одному окну в центре каждого пролёта. У двери сохранился свободный участок стены.');
 if(s===3){
   card('05','Как меняются пропорции',2,'На первом этаже со стороны улицы окно '+dims(front)+', а справа у входной зоны — '+dims(windows.find(o=>o.side==='E'&&!o.level&&o.cell===0))+'. Хозяйственной зоне дал высокий подоконник. Это условная роль в схеме.');
   card('08','Сколько открывать улице',3,'Со стороны улицы низ окна на '+mm(front.low)+', со стороны сада — на '+mm(yard.low)+'. Открыл сад сильнее. Видимость с улицы и приватность жильцов не измерял.','Интерпретация');
   card('11','Как заметить дверь',1,'Обозначил вход вертикальными деревянными рейками по обе стороны двери. Полоса занимает высоту '+mm(h.pitch*h.levels)+'. Скорость поиска двери людьми не проверял.','Интерпретация');
 }
 if(s===2)card('15','Тень у террасы',3,'Над садовым настилом глубиной 2,45 м поставил открытую перголу. Это способ частично прикрыть площадку. Часы затенения не рассчитывал.','Интерпретация');
 if(s<3)card('17','Силуэт и свес',0,['Двускатная крыша с фронтоном над входом','Вальмовая крыша со скатами на четыре стороны','Низкая вальмовая крыша с глубоким свесом'][s]+'. От верха стены до проектной вершины '+mm(h.rise)+', свес '+mm(h.overhang)+'.');
 if(s<2)card('18','Проём и наружная рамка',1,'Оставил чистую ширину уличного проёма '+mm(front.width)+'. Светлую верхнюю планку сделал на 240 мм шире. Обрамление расширяет контур, не меняя проём.');
 if(s===3){
   card('19','Где сменить материал',0,'На светлом объёме выделил деревом только входную зону шириной '+mm(h.hall)+'. Тёмная окантовка идёт по плоской крыше. Влияние цвета на впечатление отдельно не проверял.');
   const max=Math.max(...windows.map(o=>o.width*height(o)));
   const largest=windows.filter(o=>Math.abs(o.width*height(o)-max)<1e-8);
   card('24','Куда обращены крупнейшие окна',3,'В модели '+largest.length+' максимальных по площади окон, каждое '+dims(largest[0])+'. Они выходят в сад. Назначение комнат по этой схеме не установлено.','Наблюдение');
 }
 if(s>=2)card('27','Выход в сад',3,'Оставил из средней зоны дверь шириной 1 940 мм прямо на деревянный настил шириной '+mm(h.w*.59)+'. Связь с конкретной кухней или гостиной в этой схеме не задана.','Частично');
 if(s===0||s===2)card('30','Как поделить стекло',1,s===0?
   'В уличном окне '+dims(front)+' оставил одну секцию по ширине. Поперечину поднял на 71% высоты, чтобы нижнее поле было крупнее.':
   'Широкое окно '+dims(front)+' разделил на три части по ширине. Поперечину поместил на 76% высоты. Так повторил горизонтальную линию внутри блока.');
 if(s===0)card('34','Окно под вершиной фронтона',1,h.levels===1?
   'На первом этаже в средней зоне дверь. Над ней на фронтоне показал решётку, а не жилое окно. Ось решётки проходит через вершину.':
   'Вершину оставил посередине стены. Окно второго этажа привязал к холлу, поэтому оно '+position+'. Решётка выше следует оси крыши.');
 if(s===1)card('35','Что задаёт ось входа',1,'Поставил дверь '+position+' по оси холла. Стойки навеса отмерил от двери. '+(Math.abs(delta)<.001?'Здесь обе оси совпали.':'Угол дома и конёк за входом не сдвигал.'));
 if(s===1||s===2)card('37','Какие линии повторять',0,s===1?
   'На кирпичной стене показал горизонтальные швы через 112 мм. Вертикали обозначил светлыми углами и стойками крыльца.':
   'На всех четырёх сторонах под верхом каждого этажа провёл по два горизонтальных пояса с шагом 160 мм. Их направление повторяет широкий свес.');
 if(s===2)card('47','Вид и выход на террасу',3,'По сторонам стеклянной двери оставил окна '+dims(yard)+' с низом '+mm(yard.low)+' от пола. Линию взгляда из комнаты не проверял.','Частично');
 return out;
}
