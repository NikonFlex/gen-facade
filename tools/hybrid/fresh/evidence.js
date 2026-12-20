const $=id=>document.getElementById(id);
const sides={N:'Север',S:'Юг',E:'Восток',W:'Запад'};
const names={window:'Окно',door:'Дверь',glazed_door:'Остеклённая дверь'};
const mm=x=>Math.round(x*1000);
const limitations=$('limitations').innerHTML;
export function describe(model){
 const skr=model.id==='vitsippan';
 $('credit').textContent=skr?'SKR / Willers Arkitekter AB':'20Vision GmbH / AI Architectures';
 $('source').textContent=skr?'Листы SKR ↗':'Проект 20Vision ↗';
 $('limitations').innerHTML=skr?
 '<p class="fine">Учебный проект. Контур и ширина проёмов взяты с планов, высота рам с фасадов, скаты с разреза. На плане показаны только наружные стены.</p><p class="fine">Балкон, навес, цоколь, перекрытия и отделка не восстановлены. Типы проёмов определены вручную. Цвет условный.</p>':limitations;
 $('probe').hidden=!skr;
 if(model.origin==='schedule'){
  $('credit').textContent='Jiri Lev, architect · исследовательская реконструкция';
  $('source').textContent='Комплект чертежей ↗';
  const caveat=model.roof.rise_alternative?'Конёк по отметкам на 20 мм выше размерной цепи.':'Ширины дверных блоков ориентировочные.';
  $('limitations').innerHTML='<p class="fine">Рабочие чертежи Jiri Lev. Оси с плана, высоты из ведомостей. Показаны наружные стены и условная вальмовая крыша без свесов, цоколя и площадок.</p><p class="fine">'+caveat+' Это проверка разметки.</p>';
 }else if(model.origin==='framing'){
  $('credit').textContent='© 2009 TinyHouseDesign.com · CC BY-NC 3.0 US';
  $('source').textContent='Оригинал PDF ↗';
  $('limitations').innerHTML='<p class="fine">Объёмная интерпретация по чертежам каркаса. Проёмы измерены по рисункам стен. Повторные отметки по высоте принадлежат одной стене. Перегородки, колёсные ниши, чердак и стропила не показаны.</p><p class="fine">Модель для исследования. <a href="https://creativecommons.org/licenses/by-nc/3.0/us/">CC BY-NC 3.0 US</a>. Автор оригинала не проверял реконструкцию.</p>';
 }else if(model.meshes){
  $('credit').textContent='Institute for Automation and Applied Informatics (IAI) / Karlsruhe Institute of Technology (KIT)';
  $('source').textContent='Пример IFC4 от KIT ↗';
  $('limitations').innerHTML='<p class="fine">Демонстрационная BIM-модель. Стены, скаты и перекрытия взяты из IFC. Цветом показаны проёмы, заполнение условное. В плане видны помещения на выбранном этаже.</p><p class="fine">Привязку к комнате из IFC проверяем пересечением с контуром пола. Показаны и внутренние двери.</p>';
 }
}
function mark(id,box,w,h){
 const [x,y,a,b]=box;
 Object.assign($(id).style,{left:x/w*100+'%',top:y/h*100+'%',width:(a-x)/w*100+'%',height:(b-y)/h*100+'%'});
}
export function compare(model,b){
 const o=b.observation,side=o.wall,s=model.scale;
 const span='NS'.includes(side)?model.roof.width:model.roof.depth;
 const [x,a,z,top]=o.frame;
 const floor=252-.54-b.level*model.pitch*s;
 const left=205-span*s/2;
 $('front').src=side+'.png';
 $('caption').textContent=sides[side]+' · фасад '+('WN'.includes(side)?'А-06':'А-07');
 $('comparison').textContent=names[o.kind]+' '+o.id+' · '+sides[side].toLowerCase()+' · этаж '+(b.level+1);
 mark('frame',[left+x*s,floor-top*s,left+a*s,floor-z*s],410,266);
 $('cut').hidden=!o.section;
 if(o.section){
  const u=(side==='N'?383.55:641.25)-320;
  const f=482.10-227-b.level*model.pitch*s;
  mark('cut',[u,f-o.section[1]*s,u+8.8,f-o.section[0]*s],500,294);
 }
 $('alert').textContent=o.section?
  'Низ рамы на фасаде '+mm(z)+' мм, низ проёма на разрезе '+mm(o.section[0])+' мм. Разница по низу '+o.section_mm[0]+' мм, по верху '+o.section_mm[1]+' мм.':
  'Разрез А–А не проходит через этот проём. Второй отметки для сверки нет.';
 $('evidence').hidden=$('jump').hidden=false;
 return [names[o.kind]+' '+o.id+' · '+sides[side],
  'Разрыв в плане '+mm(o.width)+' мм · этаж '+(b.level+1),
  'Рама '+mm(a-x)+' × '+mm(top-z)+' мм · низ '+mm(z)+' мм',
  'Смещение оси '+o.center_mm+' мм · разница ширины '+o.width_mm+' мм',
  ...(o.flags.includes('floor')?['В 3D низ ограничен уровнем пола.']:[]),
  ...(o.section?[$('alert').textContent]:[])];
}

export function frameInfo(b){
 const o=b.frame_data;
 const size=pair=>pair.map(v=>Number(v.toFixed(1))+'″').join(' × ');
 const note=o.conflict||o.differs_from_note?'Есть расхождение. Однозначный размер не установлен.':'Невязка с надписью в пределах 0,75″.';
 return [(b.kind==='glass'?'Окно ':'Дверь ')+o.id+' · лист '+o.page,
 'По осям линий '+size(o.size_in)+' · низ '+mm(b.sill)+' мм',
 'Между кромками '+size(o.inner_in),
 o.plan?'Сдвиг оси к плану '+o.plan.delta_mm+' мм':'Выше плана каркаса',
 ...(b.kind==='door'?['Низ по обвязке каркаса, не по готовому порогу.']:[]),
 'Подпись '+size(o.label)+(o.id.endsWith('G')?' (лист 11)':''),
 'В ведомости '+size(o.bill)+' (лист 12)',note];
}

export function scheduleInfo(b){
 const o=b.schedule,unit=o.unit.join(' × ');
 return [(o.leaf?'Дверь ':'Окно ')+b.id+' · '+sides[o.side],
  'Ось с левого края снаружи '+o.centre+' мм',
  'Блок '+unit+' мм · лист 0'+o.page,
  ...(o.leaf?['Полотно '+o.leaf.join(' × ')+' мм','Низ блока принят по полу.']:['Подоконник '+o.sill+' мм']),
  o.gap===null?'Ширина по ведомости.':('Разрыв плана '+o.gap+' мм'+(o.gap_delta?' · шире блока на '+o.gap_delta+' мм':''))];
}
