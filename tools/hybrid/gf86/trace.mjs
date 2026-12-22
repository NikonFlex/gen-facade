function renderChecks(rows,rec,run) {
 $('vision').textContent='';
 const steps=run?run.steps:rows.flatMap((x,i)=>i&&!x.code?[[target,i]]:[]);
 for(const [k,[g,i]] of steps.entries()){
  const x=houses[id].groups[g][i];
  const note=x.ok?'A '+fmt(x.a):x.issues.map(r=>r.label+'. '+r.why+' '+r.next).join(' ');
  const reset=run&&run.g!==g?'Проба отменена. S для цели «'+directions[g]+'». ':'';
  item('trail',(k+1)+'. '+x.label,x.ok?'S '+fmt(x.s):'Отказ',reset+note,x.ok?'ok':'fail');
 }
 $('explain').textContent=rec.scales.after!==rec.protectedPick?
  'Без защиты исчезает пояс. Контраст с ним перестаёт учитываться.':'Защита пояса не меняет выбор при полном переборе.';
 const tint=data.tints.find(x=>x.id===rec.id);
 if(tint)$('explain').append(el('p',tint.pick<0?'Два оттенка проверены без улучшения.':
  'После выбора проверены ещё два оттенка. Исполнение просьбы сохранено.'));
 if(mode==='repair')$('historyTitle').textContent='Четыре пробы и выбранная доработка';
 observations();
}

function prepareRepairs() {
 for(const t of data.tints.filter(x=>x.pick>=0)) {
  const rec=records.find(r=>r.id===t.id),x=t.trials[t.pick];
  const pick=houses[rec.house].groups[0].push(x)-1;
  const main=rec.runs.expanded;
  rec.runs.repair={...main,pick,steps:[...main.steps,[0,pick]],a:x.a,hash:x.hash};
 }
}

function describe(r,key) {
 const first=directions[r.runs.locked.g],review=directions[r.runs.expert.g];
 const hints={
  locked:'Цель первого хода зафиксирована на все четыре пробы. ',
  expert:'Эксперт перечитал просьбу после первой пробы. ',
  checked:'После первой пробы программа сверила действие со словами заказчика. ',
  expanded:'После проверки текста добавили варианты подъёма окон и направления скатов. ',
  deterministic:'Только программный выбор и расширенный список действий. ',
  repair:'После четырёх проб подобрали оттенок дерева у входа. '
 };
 if(!hints[key])return '';
 if(['locked','deterministic'].includes(key))return hints[key];
 const final=r.runs[key].g;
 const fix=final!==r.runs.expert.g?'Проверка текста сменила цель на «'+directions[final]+'». ':'';
 return hints[key]+'Первый выбор «'+first+'», ответ эксперта «'+review+'». '+fix;
}

function observations(){
 const card=$('observations');
 const items=data.checks.filter(t=>t.house===id);
 card.hidden=target!==1||!items.length;
 if(card.hidden)return;
 card.replaceChildren(el('h3','Увидела ли SmolVLM потерю пояса?'));
 card.append(el('p','Модель сравнивала каждую проекцию с исходной слева. Для контроля сравнили исходник с ним же. Фактическое сохранение проверяет движок.'));
 const box=el('div','','strip');
 box.style.gridTemplateColumns='repeat(3,minmax(0,1fr))';
 for(const item of items) {
  const col=el('div',''),img=el('img','');
  img.alt=item.option===0?'Исходник':item.missing?'Без пояса':'Пояс сохранён';
  img.src='views/'+id+'-'+item.option+'.png';
  col.append(img,el('b',img.alt),el('p',item.alarm?'Ответ «пояс исчез»':'Ответ «пояс остался»',
   item.missing===item.alarm?'ok':'fail'));
  col.append(el('b',item.missing===item.alarm?'Верно':'Ложная тревога',item.missing===item.alarm?'ok':'fail'));
  box.append(col);
 }
 card.append(box);
}
