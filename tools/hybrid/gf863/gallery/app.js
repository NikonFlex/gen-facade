"use strict";
const $=s=>document.querySelector(s), tabNames=['Сходство','Перенос стиля','Ансамбль','Ремонт'];
const num=(x,d=3)=>x.toFixed(d).replace('.',','), pct=x=>num(100*x,1)+'%', ci=(m,d=3)=>`${num(m.mean,d)} [${num(m.lo,d)} … ${num(m.hi,d)}]`;
const ids=n=>Array.from({length:n},(_,i)=>i);
const startCase=lab.repair.cases.findIndex(c=>c.arms.logit_bias.full&&!c.arms.logit_bias.duplicate&&!c.arms.blind.full);
const states=[{home:28,wall:0,level:2},{home:0,slot:0,wall:0,ref:0},{home:0,slot:0,wall:0,n:4},{home:startCase,method:'logit_bias',wall:0}];
let tab=0,s=states[0],uid=0;
function select(key,label,values,keys=ids(values.length)){
 return `<label>${label}<select id="${key}" data-key="${key}">${values.map((v,i)=>`<option value="${keys[i]}" ${s[key]===keys[i]?'selected':''}>${v}</option>`).join('')}</select></label>`;
}
function buttons(key,label,options,offset=0){
 return `<div class="pager"><b>${label}</b>${options.map(v=>`<button data-key="${key}" value="${v}" aria-pressed="${v===s[key]}">${v+offset}</button>`).join('')}</div>`;
}
function title(head,p,count,desc){
 return `<div class="title"><div><h1>${head}</h1><p>${p}</p></div><div class="kpi"><strong>${count}</strong><small>${desc}</small></div></div>`;
}
const grid=cards=>`<div class="grid" style="--n:${cards.length}">${cards.join('')}</div>`;
const box=(header,content,note='')=>`<section class="diagram"><h2>${header}</h2>${content}<p class="note">${note}</p></section>`;
function table(cols,rows){
 return `<div class="table"><table><thead><tr>${cols.map(c=>`<th>${c}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(c=>`<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}
function bar(name,val,text,accent=false){
 return `<div class="bar"><span>${name}</span><div class="track"><i style="width:${100*val}%;background:${accent?'var(--red)':'var(--green)'}"></i></div><b>${text}</b></div>`;
}
function mini(points,w){
 const xs=points.map(a=>a[0]),ys=points.map(a=>a[1]),a=points[w],b=points[(w+1)%points.length];
 const range=x=>Math.max(...x)-Math.min(...x);
 return `<svg class="mini" viewBox="${Math.min(...xs)-1} ${Math.min(...ys)-1} ${range(xs)+2} ${range(ys)+2}"><polygon points="${points.join(' ')}" fill="#dfeae0" stroke="#39615b" stroke-width=".34"/><path d="M${a}L${b}" stroke="var(--red)" stroke-width=".85"/></svg>`;
}
function aperture(a,ghost){
 const [x,y,w,h,shape]=a, id='p'+(++uid);
 const outline=shape==='round'?`<ellipse cx="${w/2}" cy="${h/2}" rx="${w/2}" ry="${h/2}"/>`:
 shape==='arch'?`<path d="M0 0V${h*.67}Q${w/2} ${h*1.33} ${w} ${h*.67}V0Z"/>`:
 shape==='slope'?`<path d="M0 0V${h*.7}L${w} ${h}V0Z"/>`:`<rect width="${w}" height="${h}"/>`;
 const mullions=ids(Math.ceil(w/.95)-1).map(j=>`M${w*(j+1)/Math.ceil(w/.95)} 0V${h}`).join('');
 return `<g transform="translate(${x} ${y})" data-kind="${shape}">${ghost?
 `<g stroke="var(--red)" stroke-width=".032" stroke-dasharray=".1 .06" fill="#ffc9ae55">${outline}</g>`:
 `<clipPath id="${id}">${outline}</clipPath><g fill="#89b6b7" stroke="#214b4a" stroke-width=".075">${outline}</g>
 <g clip-path="url(#${id})"><path fill="#ffffff38" d="M0 0V${h}H${w}Z"/><path d="M0 ${h*.72}H${w}${mullions}" stroke="#225557" stroke-width=".038"/></g>
 <path d="M-.06 -.04H${w+.06}" stroke="#886849" stroke-width=".06"/>`}</g>`;
}
function facade(w,h,windows,options={}){
 const {ghost=[],doors=[],spacing,belt}=options,tex='s'+(++uid), pitch=(spacing||100)/1000;
 h=Math.max(h,...windows.map(a=>a[1]+a[3]+.16));
 const pad=Math.max(w*.04,.22);
 return `<svg role="img" aria-label="Стена длиной ${num(w,2)} м" viewBox="${-pad} ${-.38} ${w+2*pad} ${h+1}">
 <defs><pattern id="${tex}" width="${pitch}" height="1" patternUnits="userSpaceOnUse"><path d="M0 0V1" stroke="#87673f" stroke-opacity=".28" stroke-width=".016"/></pattern></defs>
 <g transform="translate(0 ${h}) scale(1 -1)">
 <rect width="${w}" height="${h}" fill="#f3e4cb" stroke="#594d37" stroke-width=".038"/>
 ${spacing?`<rect width="${w}" height="${h}" fill="url(#${tex})"/><rect width="${w}" height="${belt}" fill="#be9171"/>`:''}
 <path d="M-.15 0H${w+.15}M-.06 ${h}H${w+.06}" stroke="#23423b" stroke-width=".085"/>
 ${doors.map(([x,d])=>`<rect x="${x}" width="${d}" height="2.1" fill="#856750" stroke="#513c2c" stroke-width=".05"/>`).join('')}
 ${windows.map(a=>aperture(a,false)).join('')}${ghost.map(a=>aperture(a,true)).join('')}</g>
 <path d="M0 ${h+.3}H${w}M0 ${h+.2}v.2M${w} ${h+.2}v.2" stroke="#637975" stroke-width=".022"/></svg>`;
}
const card=(label,info,picture,details)=>`<div class="card"><div class="cap"><b>${label}</b>${info}</div><div class="drawing">${picture}</div><p>${details}</p></div>`;
const arr=a=>[a.x,a.y,a.w,a.h,a.shape];
const errors={corner_belt:'пояса на углу',axis_align:'смещение осей',overlap:'пересечение окон',pier:'узкий простенок',head_spread:'разный верх окон',glazing_ratio:'мало остекления',lit_walls:'мало стен с окнами',empty:'нет окон'};
function drawn(label,p,t,detail=''){
 const [spacing,belt,win]=t.walls[s.wall],w=p.lengths[s.wall],ok=t.full&&!t.duplicate;
 const result=t.duplicate?'Дубль':t.full?'Полный':t.valid?'Вне брифа':'Отказ';
 return card(label,`<span class="${ok?'yes':'no'}">${result}</span>`,facade(w,p.floors*3,win,{spacing,belt,doors:p.doors[s.wall]}),
  `${num(w,2)} м · окон ${win.length} ${detail}${t.err.length?'<br>'+t.err.map(k=>errors[k]||k).join(' · '):''}`);
}
function wallSelect(p){
 return select('wall','Стена',p.lengths.map((w,i)=>`${i+1} / ${p.lengths.length} · ${num(w,1)} м`))+mini(p.ring,s.wall);
}
function chart(h){
 const svgWidth=innerWidth<700?340:1040, x=i=>18+(svgWidth-36)*i/10;
 const path=(k,color)=>{
  const peak=Math.max(1e-10,...h.curve.map(v=>v[k])),y=v=>126-110*v[k]/peak;
  return `<polyline fill="none" stroke="${color}" stroke-width="2.5" points="${h.curve.map((v,i)=>[x(i),y(v)]).join(' ')}"/>`+h.curve.map((v,i)=>`<circle cx="${x(i)}" cy="${y(v)}" r="${i===s.level?5:3}" fill="${color}"/>`).join('');
 };
 const [n,f,v]=h.curve[s.level];
 return `<div class="leg"><span>Удалено ${n} из ${h.order.length} окон дома</span><span class="yes">● FGW ${num(f,5)}</span><span class="no">● SVD ${num(v,5)}</span></div>
 <svg id="chart" viewBox="0 0 ${svgWidth} 158">
 <path d="M18 16H${svgWidth-18} M18 71H${svgWidth-18} M18 126H${svgWidth-18}" stroke="#dae2dc"/>
 <path d="M${x(s.level)} 8V133" stroke="#38514a" stroke-dasharray="4 3"/>
 ${path(1,'#00695b')}${path(2,'#b34120')}
 ${ids(11).map(i=>`<text x="${x(i)}" y="148" text-anchor="middle" fill="#435653" font-size="11">${10*i}%</text>`).join('')}</svg>`;
}
function real(h,w,level,after=false){
 const wall=h.walls[w],gone=new Set(h.order.slice(0,h.curve[level][0]).filter(v=>v[0]===w).map(v=>v[1]));
 const win=wall.windows.map(arr),ghost=win.filter((a,i)=>gone.has(i));
 return card(after?'После удаления':'Исходный фасад',`<small>Стена ${w+1} · ${num(wall.length,2)} м</small>`,
 facade(wall.length,Math.max(wall.floors*3,...win.map(a=>a[1]+a[3]+.16)),win.filter((a,i)=>!gone.has(i)),{ghost}),
 `Окон на стене · ${win.length-ghost.length} ${ghost.length?' · пунктиром удалено '+ghost.length:''}`);
}
function first(){
 const m=lab.metric,h=m.houses[s.home];
 const data=[['Сдвиг осей','axis_jitter_aligned'],['Верх окон','horizon_break_noclip'],['Сбой ритма','rhythm_break_3plus'],['Обмен · синтетика',null]].map(([label,key])=>{
  const r=key?m.groups[key].metrics:m.swap;
  return [label,r.fgw.n,...['fgw','svd_abs_diff','glazing_ratio_diff','window_count_diff','raster_l1'].map(k=>num(r[k].mean)),num(m.classes[key||"swap"].classes.mean)];
 });
 return title('Когда дом теряет окна','Удаляйте окна по шагам и следите за расстоянием до исходного дома. Иногда следующее удаление уменьшает FGW. На графике это видно по спаду зелёной линии.','85 / 163','домов с таким спадом')+
 `<div class="controls">${select('home','Дом',m.houses.map(h=>h.source+' · '+h.id))}
 ${select('wall','Стена',h.walls.map((w,i)=>`${i+1} / ${h.walls.length}`))}
 <label>Шаг <input id="level" type="range" min="0" max="10" value="${s.level}"><output>${10*s.level}%</output></label>
 <button id="drop">Следующий спад →</button></div>
 <div id="curves">${metricView(h)}</div>`+
 box('Чувствительность к поломкам',table(['Воздействие','Домов','FGW','|Δ SVD|','|Δ стекла|','|Δ числа|','Маска L1','По классам'],data),
 'Средняя корреляция Спирмена по домам. Первые три строки рассчитаны после исправления генератора поломок. Для обмена окон комнат и санузлов использованы только синтетические планы с известными функциями.');
}
function metricView(h){
 const f=h.curve[s.level][1],prev=h.curve[Math.max(0,s.level-1)][1];
 return grid([real(h,s.wall,0),real(h,s.wall,s.level,true)])+box(f<prev-1e-8?`Расстояние FGW снизилось на ${num(prev-f,4)}`:'Расстояние FGW и регулярность SVD',chart(h),'Каждая кривая нормирована на собственный максимум. Числа над графиком даны в исходной шкале. Шаг задаёт долю для всего дома, количество округляется до целого окна. При полном удалении SVD равно нулю.');
}
const styles={none:'Без референса',glass:'Только доля стекла',z:'Вектор стиля',changed:'Другой референс'};
function second(){
 const c=lab.style.cases[s.home],p=c.plan,r=c.walls[s.ref],stats=lab.style.stats;
 const names=['none','glass','z'];
 const reference=card('Референс · '+c.ref,mini(c.ring,s.ref),facade(r.length,r.floors*3,r.windows.map(arr)),`${c.walls.length} стен · выбрана ${s.ref+1} · ${num(r.length,2)} м`);
 const results=names.map(k=>{
  const t=c.arms[k][s.slot];
  return drawn(styles[k],p,t,`<br>FGW ${num(t.distance,4)} · стекло ${pct(t.glass)}`);
 });
 const ranks={length:'Только размеры',all:'Все признаки',blind:'Без размеров',counts:'Ещё без функций',shift:'Функции сдвинуты'};
 const retrieval=Object.keys(ranks).map(k=>bar(ranks[k],stats.retrieval[k].r1.mean,pct(stats.retrieval[k].r1.mean),k==='blind')).join('');
 return title('Почерк другого дома','Для каждого нового плана взят реальный образец с другим числом стен. Вектор стиля сближает фасады с образцом по сравнению с долей стекла, при меньшей наблюдаемой доле валидных решений.','88,5% / 93,8%','валидны · вектор / доля стекла')+
 `<div class="controls">${select('home','План',lab.style.cases.map(v=>v.plan.id))}${wallSelect(p)}
 ${select('ref','Стена образца',c.walls.map((w,i)=>`${i+1} / ${c.walls.length}`))}${buttons('slot','Попытка',ids(4),1)}</div>`+
 grid([reference,...results])+box('Средние показатели по 192 попыткам на метод',table(['Условие','FGW ↓','Геометрия','Валидны','Полные','Ошибка доли стекла'],Object.keys(styles).map(k=>{
  const t=stats.transfer[k];return [styles[k],num(t.fgw.mean,4),pct(t.geo.mean),pct(t.valid.mean),pct(t.full.mean),pct(t.gap.mean)];
 })),'Четвёртая строка показывает замену образца для вектора стиля. FGW по всему дому по-прежнему измерено до исходного образца. В таблице учтены все отказы.')+
 box('Поиск фасада среди 48 кандидатов',retrieval,'Recall@1. Случайный уровень 2,1%. После удаления размеров остаются число стен и количества окон. Дополнительный вклад функций комнат не доказан.')+
 box('Сколько сведений о плане осталось в векторе',table(['Проба','GRL','Форма · F1','Углы','Ошибка периметра','Ошибка длин','Почерк'],['linear','mlp'].flatMap(a=>['plain','grl'].map(k=>{
  const r=stats.probes[a][k];return [a==='linear'?'Линейная':'MLP',k==='plain'?'Нет':'Да',num(r.f1),pct(r.corners.mean),num(r.perimeter.mean,2)+' м',num(r.length.mean,2)+' м',pct(r.label.mean)];
 }))),'Задача GRL — скрыть размеры плана и сохранить направление генерации. Для MLP ошибка длин выросла, но распознавание почерка снизилось на 5,21 п.п. при допустимой потере 5 п.п.');
}
const modes={independent:'Независимо',high_temp:'Температура 1,15',dpp:'DPP'};
function third(){
 const p=lab.plans[s.home],d=lab.dpp,c=d.cases[s.home+'-'+s.n],stats=d.stats[s.n],dist=d.fgw[s.n],keys=Object.keys(modes);
 const cards=keys.map(k=>drawn(modes[k],p,c[k].samples[s.slot],`<br>Портфель · ${c[k].portfolio.map(i=>i+1).join(', ')||'пуст'}`));
 const triples=k=>Math.round(stats[k].triple*48);
 return title('Достаточно ли разнообразия?','У всех методов одни веса и одинаковое число попыток. Для тройки нужны три попарно разных полных решения. Проверьте, как меняется итог при росте бюджета.',`${triples('dpp')} / ${triples('independent')}`,'домов с тройкой · DPP / независимо')+
 `<div class="controls">${buttons('n','Бюджет',[3,4,8])}${select('home','Дом',lab.plans.map(v=>v.id))}${wallSelect(p)}${buttons('slot','Вариант',ids(s.n),1)}</div>`+
 grid(cards)+box('Дома с тройкой при N = '+s.n,keys.map(k=>bar(modes[k],stats[k].triple,triples(k)+' / 48',k==='dpp')).join('')+
 table(['Метод','Валидны','Полные','FGW всех','FGW полных','Охват пар','мс / дом'],keys.map(k=>[modes[k],pct(stats[k].valid),pct(stats[k].full),num(dist.all[k].mean,4),num(dist.full[k].mean,4),dist.full[k].n+' / 48',num(stats[k].seconds*1000,0)])),
 'Средняя разность FGW всех пар по домам, DPP минус независимая выдача с 95% ДИ — '+ci(dist.all['dpp-independent'],4)+'. Для полных пар охват ограничен домами с двумя и более полными решениями. Номера вариантов в портфеле указаны для выбранного дома.');
}
const repairs={blind:'Слепая маска',logit_bias:'Сдвиг логитов',trained_cegar:'Обученный CEGAR',trained_zero_ablation:'Вектор выключен',pure_zero:'Без вектора с начала'};
function fourth(){
 const c=lab.repair.cases[s.home],p=lab.plans[c.i],stats=lab.repair.stats,k=s.method;
 const cases=lab.repair.cases.map(t=>lab.plans[t.i].id+' · №'+(t.k+1));
 const other=Object.keys(repairs).slice(1);
 const diff=t=>[t.mean,t.lo,t.hi].map(x=>num(x*100,2));
 const rows=Object.keys(repairs).map(key=>{
  const r=stats[key], [m,a,b]=diff(r.diff);
  return [repairs[key],r.accepted_recovered,r.duplicates,r.triple_rate+' / 48',key==='blind'?'—':m+' ['+a+' … '+b+']'];
 });
 return title('Одна попытка на исправление','Выберите исходный отказ и сравните ремонт по одному адресу с направленной правкой. Все методы получили одинаковую маску и сохранили чужие стены и оси.',stats[k].accepted_recovered+' / 219','принято · '+repairs[k].toLowerCase())+
 `<div class="controls">${select('home','Отказ',cases)}${select('method','Метод',other.map(i=>repairs[i]),other)}${wallSelect(p)}<button id="change">К месту правки</button></div>`+
 grid([drawn('Исходник',p,c.parent),drawn(repairs.blind,p,c.arms.blind),drawn(repairs[k],p,c.arms[k])])+
 box('Сколько исправлений принято',Object.keys(repairs).map(i=>bar(repairs[i],stats[i].accepted_recovered/219,String(stats[i].accepted_recovered),k===i)).join('')+
 table(['Метод','Принято','Дубли','Тройки','Δ к слепой, п.п. [95% ДИ]'],rows),
 'Статус и коды отказов относятся ко всему дому. «Вектор выключен» использует веса обученного CEGAR с нулевым входом при выдаче. В последней строке вектор выключен также на всём обучении. Проверка последней строки добавлена после основного опыта.');
}
function changedWall(){
 const c=lab.repair.cases[s.home],p=lab.plans[c.i],walls=c.arms[s.method].walls;
 const changed=walls.findIndex((a,i)=>JSON.stringify(a)!==JSON.stringify(c.parent.walls[i]));
 return changed<0?p.owners[c.mask[0]]??0:changed;
}
function widest(walls){
 const scores=walls.map(w=>w.windows.length);
 return scores.indexOf(Math.max(...scores));
}
function resetWall(){
 if(tab===3){s.wall=changedWall();return}
 if(tab===0){s.wall=widest(lab.metric.houses[s.home].walls);return}
 const c=lab.style.cases[s.home],p=tab===1?c.plan:lab.plans[s.home];
 if(tab===1)s.ref=widest(c.walls);
 s.wall=p.lengths.indexOf(Math.max(...p.lengths));
}
function render(){
 $('nav').innerHTML=tabNames.map((name,i)=>`<button data-tab="${i}" aria-pressed="${i===tab}"><span>0${i+1}</span>${name}</button>`).join('');
 $('#panel').innerHTML=[first,second,third,fourth][tab]();
}
function update(el){
 const k=el.dataset.key;
 s[k]=k==='method'?el.value:+el.value;
 if(k==='home'||k==='method')resetWall();
 if(k==='n')s.slot=Math.min(s.slot,s.n-1);
 render();
 const match=[...document.querySelectorAll('[data-key]')].find(v=>v.dataset.key===k&&v.value===el.value);
 if(match)match.focus({preventScroll:true});
}
function nextDrop(){
 const houses=lab.metric.houses;
 for(let j=1;j<=houses.length;j++){
  const i=(s.home+j)%houses.length,h=houses[i];
  const k=h.curve.findIndex((a,z)=>z&&a[1]<h.curve[z-1][1]-1e-8);
  if(k>0){s.home=i;s.level=k;s.wall=h.order[h.curve[k][0]-1][0];return}
 }
}
document.addEventListener('click',e=>{
 const b=e.target.closest('button');
 if(!b)return;
 if(b.dataset.tab!==undefined){
  tab=+b.dataset.tab;s=states[tab];location.hash='block'+(tab+1);
 }else if(b.dataset.key)return update(b);
 else if(b.id==='drop')nextDrop();
 else if(b.id==='change')s.wall=changedWall();
 render();
});
document.addEventListener('change',e=>{if(e.target.tagName==='SELECT')update(e.target)});
document.addEventListener('input',e=>{
 if(e.target.id!=='level')return;
 s.level=+e.target.value;
 $('output').textContent=s.level*10+'%';
 $('#curves').innerHTML=metricView(lab.metric.houses[s.home]);
});
function hashPage(){
 tab=/^#block[1-4]$/.test(location.hash)?Number(location.hash.at(-1))-1:0;
 s=states[tab]; render();
}
for(tab=1;tab<4;tab++){s=states[tab];resetWall()}
window.addEventListener('hashchange',hashPage);
window.addEventListener('resize',()=>{if(tab===0)$('#curves').innerHTML=metricView(lab.metric.houses[s.home])});
hashPage();
