const $=id=>document.getElementById(id);
const sides={N:'Север',S:'Юг',E:'Восток',W:'Запад'};
const names={window:'Окно',door:'Дверь',glazed_door:'Остеклённая дверь'};
const mm=x=>Math.round(x*1000);
const limitations=$('limitations').innerHTML;
export function describe(model){
 const skr=Boolean(model.roof);
 $('credit').textContent=skr?'SKR / Willers Arkitekter AB':'20Vision GmbH / AI Architectures';
 $('source').textContent=skr?'Листы SKR ↗':'Проект 20Vision ↗';
 $('limitations').innerHTML=skr?
 '<p class="fine">Учебный проект. Контур и ширина проёмов взяты с планов, высота рам с фасадов, скаты с разреза. На плане показаны только наружные стены.</p><p class="fine">Балкон, навес, цоколь, перекрытия и отделка не восстановлены. Типы проёмов определены вручную. Цвет условный.</p>':limitations;
 $('probe').hidden=!skr;
 if(model.meshes){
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
