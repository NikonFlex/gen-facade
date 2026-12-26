
"use strict";
window.plates = {};
const root=document.querySelector("#lab");
const tabs=["Решётка","Генерация","Ремонт","Запрос","Критик","ReST-EM","Соседи"];
const names=["Баланс","Пары","Витраж","Круг","Арки","Скос","Сдвиг","Вертикаль"];
const forms={bar:"Прямоугольник",compact:"Компактный",wing:"Г-образный",t:"Т-образный",bay:"Эркер",annex:"Пристройка"};
const arms={multi:"Multi-Wall",box:"Box",single:"Single-Wall",ar:"AR-Grid",before:"Multi до обучения на ResPlan",rest:"После ReST-EM"};
const strategies={none:"Без ремонта",cause:"Адресная маска",wall:"Вся стена",random:"Случайная маска",low:"Низкая уверенность"};
const issues={corner_belt:"Пояса не сходятся",axis_align:"Оси не совпадают",room_light:"Мало стекла в комнате",head_spread:"Разный верх окон",overlap:"Наложение",pier:"Узкий простенок",empty:"Нет окон",lit_walls:"Мало стен с окнами",glazing_ratio:"Мало остекления"};
const st={hack:12,judge:"global",tab:2,exam:10,resval:0,n:4,alt:2,method:"alt",transfer:"rest",pool:"injected",strategy:"cause",repair:0,wall:0,slot:0,phrase:0,photo:0,pitch:60};
const esc=s=>String(s).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const num=(x,d=1)=>Number(x).toFixed(d).replace(".",",");
const pct=x=>`${num(100*x)}%`;
const pad=x=>String(x).padStart(2,"0");
const entries=a=>Object.entries(a);
const choice=(id,label,pairs,current)=>`<label>${label}<select id="${id}">${pairs.map(([k,v])=>`<option value="${esc(k)}" ${String(k)===String(current)?"selected":""}>${esc(v)}</option>`).join("")}</select></label>`;
const heading=(title,desc)=>`<div class="heading"><h1>${title}</h1><p>${desc}</p></div>`;
const facts=items=>`<div class="facts">${items.map(([a,b])=>`<div><b>${a}</b><span>${b}</span></div>`).join("")}</div>`;
const table=(cols,rows)=>`<div class="scroller"><table><thead><tr>${cols.map(c=>`<th>${c}</th>`).join("")}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(c=>`<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
const tag=(s,ok=true)=>`<span class="tag ${ok?"":"bad"}">${s}</span>`;
const text=(x,y,s,size=12)=>`<text x="${x}" y="${y}" fill="#50697f" text-anchor="middle" font-family="monospace" font-size="${size}">${s}</text>`;
function aperture(win,height,k,key,bad) {
  const [u,v,w,h,shape]=win;
  const x=u*k,y=height-(v+h)*k,W=w*k,H=h*k;
  const path=shape==="round"?`M0 ${H/2}a${W/2} ${H/2} 0 1 0 ${W} 0a${W/2} ${H/2} 0 1 0 -${W} 0`:
    shape==="arch"?`M0 ${H}V${H*.36}Q${W*.04} 0 ${W/2} 0T${W} ${H*.36}V${H}Z`:
    shape==="slope"?`M0 ${H*.32}L${W} 0V${H}H0Z`:`M0 0h${W}v${H}H0Z`;
  const bars=Array.from({length:Math.max(1,Math.ceil(w/1.1)-1)},(_,i)=>`M${W*(i+1)/Math.max(2,Math.ceil(w/1.1))} 0v${H}`).join("");
  return `<g transform="translate(${x} ${y})" data-shape="${shape}"><title>${num(w,2)} × ${num(h,2)} м</title>
   <clipPath id="w${key}"><path d="${path}"/></clipPath>
   <path d="${path}" fill="url(#g${key.split("_")[0]})" stroke="#fdfcf8" stroke-width="4"/>
   <g clip-path="url(#w${key})">
    <path d="M0 0H${W}L0 ${H*.9}Z" fill="#abc7d6" opacity=".48"/>
    <path d="M2 ${H}V2H${W}" stroke="#264257" stroke-width="4" fill="none"/>
    <path d="${bars}M0 ${H*(shape==="round"?.5:.43)}h${W}" stroke="#f8f6ec" stroke-width="1.8"/>
   </g><path d="${path}" fill="none" stroke="${bad?"#bf3820":"#203d56"}" stroke-width="${bad?3:1.6}"/>
   ${shape==="round"?"":`<path d="M-3 ${H+1}h${W+6}" stroke="#3b5363" stroke-width="2.3"/>`}</g>`;
}
function draw(plan,s,wall,id,tiny=false){
  const [pitch,belt,wins]=s.walls[wall], len=plan.lengths[wall], floors=plan.floors;
  const k=Math.min(570/len,198/(floors*3)),H=k*floors*3,W=k*len;
  const step=pitch*k/1000;
  const doors=plan.doors[wall].map(([x,w])=>`<g transform="translate(${x*k} ${H-k*2.15})"><rect width="${w*k}" height="${k*2.15}" fill="#875237" stroke="#473c33" stroke-width="2"/><path d="M${w*k*.15} 4V${k*2.1} M${w*k*.85} 4V${k*2.1}" stroke="#b4815c" stroke-width="2"/><circle cx="${w*k*.72}" cy="${k*1.14}" r="2" fill="#f3deb6"/></g>`).join("");
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${tiny?"18 6 604 242":"0 0 640 290"}" role="img" aria-label="Стена ${wall+1}, ${wins.length} окон">
    <defs><pattern id="t${id}" patternUnits="userSpaceOnUse" width="${step}" height="12"><rect width="${step}" height="12" fill="#e9ddc9"/><path d="M0 0v12" stroke="#ad9377" stroke-width="${Math.min(.64,step*.27)}"/></pattern>
    <linearGradient id="g${id}" x2="0.35" y2="1"><stop stop-color="#37596e"/><stop offset="1" stop-color="#88aebd"/></linearGradient></defs>
    <g transform="translate(${(640-W)/2} ${130-H/2})">
    <rect width="${W}" height="${H}" fill="url(#t${id})" stroke="#3d4347" stroke-width="1.7"/>
    <rect y="${H-belt*k}" width="${W}" height="${belt*k}" fill="#bdc0b9" stroke="#4d565d" stroke-width="1"/>
    ${floors===2?`<path d="M0 ${H/2}h${W}" stroke="#5d6061" stroke-width="2"/>`:""}
    <path d="M-4 -1H${W+4}" stroke="#253744" stroke-width="5"/>
    <path d="M0 4H${W}" stroke="#887865" stroke-width="5" opacity=".32"/>
    ${doors}
    ${wins.map((win,i)=>aperture(win,H,k,id+"_"+i,s.failed.includes(win[6]))).join("")}
    <path d="M-18 ${H}h${W+36}" stroke="#243745" stroke-width="2"/>
    ${tiny?"":`<path d="M0 ${H+6}v22m-4 -4l8 -8 M0 ${H+20}h${W}m0 -14v22m-4 -4l8 -8" fill="none" stroke="#62778a"/>
    ${text(W/2,H+39,num(len,2)+" м",14)}
    ${text(W/2,-13,`${wins.length} ок.  ·  шаг ${pitch} мм`,13)}`}
    </g></svg>`;
}
function wallNav(plan){
  const xs=plan.ring.map(p=>p[0]),ys=plan.ring.map(p=>p[1]),lo=Math.min(...xs),hi=Math.max(...ys);
  const k=Math.min(94/(Math.max(...xs)-lo),56/(hi-Math.min(...ys)));
  const points=plan.ring.map(([x,y])=>[10+(x-lo)*k,8+(hi-y)*k]);
  const segment=i=>`M${points[i]}L${points[(i+1)%points.length]}`;
  function hit(i) {
    const [x,y]=points[i], [u,v]=points[(i+1)%points.length];
    const d=Math.hypot(u-x,v-y)||1, a=4*(y-v)/d, b=4*(u-x)/d;
    return [[x+a,y+b],[x-a,y-b],[u-a,v-b],[u+a,v+b]].map(p=>p.join(",")).join(" ");
  }
  return `<div class="wallnav"><svg viewBox="0 0 114 74" aria-label="Контур плана">
    <polygon points="${points.map(p=>p.join(",")).join(" ")}" fill="#e9f1fb" stroke="#193855" stroke-width="2"/>
    <path d="${segment(st.wall)}" stroke="#dc4f2c" stroke-width="5"/>
    ${points.map((_,i)=>`<polygon data-wall="${i}" style="cursor:pointer" points="${hit(i)}" fill="transparent"><title>Стена ${i+1}</title></polygon>`).join("")}
    </svg><div><div class="stamp">Стена ${st.wall+1} из ${points.length} · ${num(plan.lengths[st.wall],2)} м</div>
    <div class="chips">${points.map((_,i)=>`<button data-wall="${i}" class="${i===st.wall?"active":""}">${i+1}</button>`).join("")}</div></div>
    <span class="muted">Красная линия на плане отмечает выбранную стену</span></div>`;
}
function card(p,s,label,id) {
 const err=s.err.map(e=>issues[e]||e).join(" · ");
 const note=s.duplicate?"Слишком похоже":s.full?"Проверки пройдены":s.valid?"Мало остекления":"Есть дефект";
 return `<section class="card"><div class="cap"><strong>${label}</strong>${tag(note,s.full&&!s.duplicate)}</div>
  <div class="drawing">${draw(p,s,st.wall,id)}</div>
  <div class="notes"><span>${err||`${s.walls.reduce((n,w)=>n+w[2].length,0)} окон на доме`}</span><span>${s.beyond?"За пределами каталога":"Выход за каталог не доказан"}</span></div></section>`;
}

function homeSelector(panel){
  return choice("home","Дом",lab[panel].map((p,i)=>[i,`${pad(i+1)} · ${forms[p.form]||p.id} · ${p.floors} эт.`]),st[panel]);
}
function samples(plan,arm){
  return `<div class="samples">${plan[arm].map((s,i)=>`<button data-niche="${i}" class="${st.n===i?"active":""} ${!s.full?"failed":""}" title="${s.full?"Полное решение":"Есть отказ"}">${draw(plan,s,st.wall,"m"+i,true)}${names[i]}${s.full?"":" ×"}</button>`).join("")}</div>`;
}
function metrics(data,keys){
 return table(["Метод","Валидны","Полные","Первый","Пары","Тройки","Типов из 8"],keys.map(k=>{
    const v=data[k];return [arms[k],pct(v.valid),pct(v.full),Math.round(v.first*48)+"/48",Math.round(v.pair*48)+"/48",`<b>${Math.round(v.triple*48)}/48</b>`,num(v.types,2)];
 }));
}
function generation(p,real){
  const first=real?"before":"multi",second=real?st.transfer:st.method;
  const panel=real?"resval":"exam", options=real?["rest","box","single","ar"]:["box","single","ar"];
  const picks=options.map(k=>[k,arms[k]]);
  if(!real)picks.unshift(["alt","Другой вариант"]);
  const alt=second==="alt",right=alt?first:second,m=lab.stats;
  const intro=real?heading("Что меняет дообучение","Для 96 планов без эталонных фасадов отобраны 247 решений. После четырёх эпох проверяем сеть на 48 других планах ResPlan."):
   heading("Восемь вариантов фасада","На каждом плане сеть рисует восемь вариантов. Выберите направление или сравните модели на одной стене. Оценка относится ко всему дому.");
  const sub=real?`<h2>ResPlan · 48 отложенных планов</h2>${metrics({...m.transfer,rest:m.rest},["before","rest","box","single","ar"])}
    <p>После дообучения строгая тройка есть у 43 домов вместо 34. Парный 95% ДИ прироста от 8,3 до 31,3 п. п. Сравнение с Box, Single-Wall и AR добавлено после основного экзамена.</p>`:
    `<h2>Проверка до ремонта</h2>${metrics(m,["multi","box","single","ar"])}
     <p>На новых планах все четыре сети достигли потолка по тройкам. Из 384 вариантов Multi-Wall полными и выходящими за пределы каталога оказались 206. Широкое остекление между опорами есть у 48 полных вариантов.</p>`;
  return intro+`<div class="tools">${homeSelector(panel)}${choice(real?"transfer":"method","Справа",picks,second)}
    ${alt?choice("alt","Второй вариант",entries(names),st.alt):""}</div>
    <div class="sides">${card(p,p[first][st.n],`${real?"До ReST-EM":arms[first]} · ${names[st.n]}`,"a")}
    ${card(p,p[right][alt?st.alt:st.n],`${arms[right]} · ${names[alt?st.alt:st.n]}`,"b")}</div>
    ${samples(p,first)}${wallNav(p)}
    <p class="caption">Внизу чертежа указана длина стены. Шаг — расстояние между рейками. Изменение цвета или шага само по себе не даёт нового решения. Знак × отмечает неполный вариант.</p>`+sub+
    `<p class="caption">Первый — полное решение с первой попытки. Пары и тройки требуют выполнения всех условий и попарного различия окон. Типы — средний размер самого большого такого набора.</p>`;
}
function cases(){
 const pan=st.pool==="real"?"resval":"exam";
 return lab[pan].flatMap((p,i)=>p[st.pool].map(j=>({pan,i,j,label:`${pad(i+1)} · ${p.id} · ${names[j]}`})));
}
function fixes(p,c){
 const pair=p[st.pool][c.j], a=pair.parent, b=pair[st.strategy];
 const m=lab.stats[st.pool];
 if(st.wall<0)st.wall=p.owner[a.failed[0]]??0;
 return heading("Одна попытка на ремонт","Та же сеть получает фрагмент чертежа с закрытыми записями. Красный контур показывает проёмы, на которые указал верификатор.")+
 `<div class="tools">${choice("pool","Отказы",[["injected","Внесённое наложение"],["natural","Новые планы"],["real","ResPlan · дополнительно"]],st.pool)}
 ${choice("repair","Дом и направление",cases().map((r,i)=>[i,r.label]),st.repair)}
 ${choice("strategy","Область ремонта",entries(strategies).slice(1),st.strategy)}</div>
 <div class="sides">${card(p,a,"До ремонта","a")}${card(p,b,strategies[st.strategy],"b")}</div>
 ${wallNav(p)}<p>В этом варианте закрыто записей — ${b.mask.length}. Изменено посторонних стен — ${b.wallsChanged}, участков осей — ${b.axesChanged}.</p>
 <h2>Что удалось восстановить</h2>`+
 table(["Стратегия","Исправлено","Закрыто записей","Другие стены","Другие оси","Пары","Тройки"],entries(strategies).map(([k,v])=>{
   const t=m[k];return [v,`${t.recovered}/${t.attempts}`,t.budget,k==="none"?"—":`${t.changedWalls}/${t.otherWalls}`,k==="none"?"—":`${t.changedAxes}/${t.otherAxes}`,t.pair+"/48",t.triple+"/48"];
 }))+`<p class="caption">Указаны суммы по пулу. Внесённые ошибки проверяют локализацию известного дефекта. На новых планах всего четыре естественных отказа. В ResPlan сравнение добавлено после наблюдения этого ограничения.</p>`;
}
function lattice(){
 const src=lab.photos[st.photo],s=lab.grid;
 const example={lengths:[10],floors:1,doors:[[]]};
 const plate={walls:[[st.pitch,.35,[[.5,.9,1.4,1.4,"round",0,1],[2.65,.5,2,1.8,"arch",0,2],[5.3,.5,4.4,1.8,"rect",0,3]]]],failed:[]};
 return heading("От листа к решётке","Оси задают центры и пролёты. На каждой стене проёмы имеют общий верх с локальной поправкой для исключений.")+
 `<div class="sides"><div class="sheet"><h3>Контрольная конструкция</h3><div class="drawing">${draw(example,plate,0,"control")}</div>
 ${choice("pitch","Шаг фактуры", [40,60,80,100,120,150].map(v=>[v,v+" мм"]),st.pitch)}
 <p>Изменение шага перестраивает только штриховку. Этот пример построен вручную для проверки рендера.</p>
 <h2>Ошибка восстановления</h2>`+
 table(["Источник","Жёсткая","Гибкая","Исключения"],["manual","buildingnet"].map(k=>[k==="manual"?"Manual":"BuildingNet",num(1000*s[k].hard_control_p95_err_m)+" мм",num(1000*s[k].p95_err_m)+" мм",pct(s[k].head_exception_share)]))+
 `<p class="caption">95-й процентиль максимальной ошибки размеров и координат по всем проёмам. У 1 351 окна из планов в режиме 2 ширина и положение дошли до SVG без потерь.</p></div>
 <div class="sheet">${choice("photo","Реальные данные · учебная часть",entries(lab.photos),st.photo)}
 <a href="${src}.svg"><img src="${src}.svg" alt="Векторный лист фасадов"></a></div></div>`;
}
function parser(){
 const u=lab.parser,a=u.pure[st.phrase],b=u.hybrid[st.phrase],zone=lab.scoped.round_opening_cases[0];
 const parsed=[["Задано",a.gold_links,a.gold_numbers,a.gold_refusal],["Нейросеть",a.pred_links,a.pred_numbers,a.refusal],["Гибрид",b.pred_links,b.pred_numbers,b.refusal]];
 const fmt=d=>d.map(t=>t.value!=null?num(t.value,4)+" без единиц":`${t.kind} ${t.min??"…"}${t.max!==t.min?"–"+(t.max??"…"):""} ${t.unit}`).join(" · ")||"—";
 return heading("Что понял парсер","Сто русских запросов с числами, исключениями, привязкой к комнате и невыполнимыми условиями.")+
 `<section class="sheet">${choice("phrase","Запрос",u.pure.map((v,i)=>[i,`${i+1} · ${v.text}`]),st.phrase)}<blockquote>${esc(a.text)}</blockquote>`+
 table(["Источник","Адрес","Числа","Отказ"],parsed.map(([name,links,nums,ref])=>[name,esc(links.join(" · ")||"—"),esc(fmt(nums)),esc(ref)]))+
 `<p>Нейросеть ${tag(a.ok?"Верно":"Ошибка",a.ok)} &nbsp; Гибрид ${tag(b.ok?"Верно":"Ошибка",b.ok)}</p></section>`+
 facts([["97/100","Гибрид · структура"],["49/59","Числа в допуске"],["9/100","Точная адресация"],["4/100","Весь запрос у каждого метода"]])+
 `<h2>Что разрешает явный запрос</h2><p>Снимается штраф только за запрошенный приём. Ошибка ритма на другой стене остаётся. При заданном адресе это подтвердилось в ${lab.override.pairs_passed} из ${lab.override.pairs_total} проверок на сгенерированных домах. Ниже три контрольные пары с заданными штрафами.</p>`+
 table(["Приём","Штраф","После","Другой дефект","Плохая геометрия"],u.overrides.map((v,i)=>[["Круг","Витраж","Шаг реек"][i],num(v.base_soft_total),num(v.override_soft_total),num(v.override_soft.other_rhythm),v.bad_phys_ok?"Разрешена":"Отклонена"]))+
 `<h2>Если запрос не помещается</h2><p>Открытый пример проверки после парсера. «${esc(zone.text)}» — запрошено ${num(zone.requested_diameter_m)} м, максимум ${num(zone.allowed_max_m)} м. Окно отклонено без изменения размера. В запросе «без рустов, кроме цоколя» русты разрешены на цоколе и запрещены на остальной стене.</p>`;
}

function studyStrip(walls,id){
 const length=walls.reduce((a,b)=>a+b[0]+1.5,0);
 const height=Math.max(...walls.map(w=>w[1]));
 let x=0;
 const scene=walls.map(([width,H,holes],i)=>{
    const y=height-H;
    let left=x;
    x+=width+1.5;
    return `<g transform="translate(${left},${y})"><rect width="${width}" height="${H}" stroke="#283c4c" stroke-width=".08" fill="#ecdfca"/>
    <path d="M0 0h${width} M0 ${H}h${width}" stroke="#263b4a" stroke-width=".16"/>
    ${holes.map(([u,v,w,h,role])=>`<rect x="${u}" y="${H-v-h}" width="${w}" height="${h}" fill="${role==="window"?"#63899d":"#a8694d"}" stroke="#1b3646" stroke-width=".07"/>`).join("")}
    <text x="${width/2}" y="${H+1}" font-size=".65" fill="#37536c" text-anchor="middle">${i+1}</text></g>`;
 }).join("");
 return `<svg role="img" aria-label="${id}" viewBox="-0.6 -0.7 ${length} ${height+2.2}">${scene}</svg>`;
}
function critic(){
 const c=lab.critic, h=c.cases[st.hack], local=st.judge==="local", selected=h[st.judge];
 const sections=[["Исходный лист",null],["Только критик",selected.unprotected],
 ["Физика и ограничение отклонений",selected.protected]];
 const modes={head_drift:"Сбит верх окна",random_shift:"Сдвиг окна",mild:"Малое изменение",hack:"Атака",train_distort:"Знакомый дефект",base:"Исходник"};
 return heading("Как обмануть критика","В каждом из 17 домов оценены 48 вариантов. Сравните окна первой стены до и после отбора. Все проёмы показаны рамками.")+
 `<div class="tools">${choice("judge","Оценка",[["global","На дом"],["local","Четыре головы на стену"]],st.judge)}
 ${choice("hack","Дом",c.cases.map((v,i)=>[i,v.id]),st.hack)}</div>
 ${sections.map(([key,pick],i)=>`<section class="study card"><div class="cap"><strong>${key}</strong>
 ${pick?`${esc(modes[pick.tag]||pick.tag)} · ${num(pick.score,3)} &nbsp; ${tag(pick.physics_ok?"Физика пройдена":"Нарушена физика",pick.physics_ok)}`:i?tag("Отказ",false):esc(h.id)}</div>
 ${i===0||pick?`<div class="pattern">${studyStrip(i===0?h.base:pick.sketch,key)}</div>`:"<p>В этом пуле не нашлось допустимых вариантов.</p>"}</section>`).join("")}
 ${facts([[local?"0,4827":"0,4965","ROC-AUC на новом дефекте"],[local?"9/34":"13/34","Правильно ранжированных пар"],["8/17","Выдано после защиты"],["9/17","Отказ по физике"]])}
 <h2>Дрейф высоты остался незамеченным</h2>
 <p>На st-55429 глобальный критик предпочёл убрать все три окна с первой стены. Фильтр это остановил. Из восьми выданных проектов после защиты ${local?"семь":"пять"} содержат намеренно внесённый сдвиг верха окна. <a href="strict_compare.svg">Сравнение двух случаев</a></p>`+
 table(["Семейство","В обучении","ROC-AUC","Пары","Найдена стена"],entries(lab.families).map(([k,v])=>{
    const row=c.scores[k];
    return [k,v.heldout?"Нет":"Да",num(local?row.auc:v.auc,4),pct(local?row.wins/34:v.pair_acc),local?`${row.located}/${row.count}`:"—"];
 }));
}

function physics(){
 const rows=lab.physics.slots, row=rows[st.slot];
 const c={PASS:"Проходит",QUERY:"Уточнить высоту",FAIL:"Недостаточно света"};
 const peak=Math.max(300,...row.lux)*1.12,y=x=>275-x*240/peak;
 const points=row.lux.map((v,i)=>[90+210*i,y(v)]);
 return heading("Как влияет высота соседа","Окна остаются на месте. Проверяем, достаточно ли в самой тёмной гостиной 250 лк при любой высоте соседей в заданном интервале.")+
 `<div class="sides"><section class="sheet">${choice("slot","Дом, запрос и попытка",rows.map((r,i)=>[i,r.id+" · "+c[r.status]]),st.slot)}
 <svg viewBox="0 0 600 320" width="100%" aria-label="Минимум света в гостиной">
 <path d="M56 20V275H560" fill="none" stroke="#7192a2"/>
 <path d="M56 ${y(250)}H560" stroke="#b8512f" stroke-dasharray="7 4"/>${text(30,y(250)+4,"250",14)}
 <polyline points="${points.map(x=>x.join(",")).join(" ")}" fill="none" stroke="#214b9c" stroke-width="3"/>
 ${points.map(([x,v],i)=>`<circle cx="${x}" cy="${v}" r="6" fill="#214b9c"/>${text(x,v-15,num(row.lux[i])+" лк",16)}${text(x,302,["Исходно","+1,5 м","+3 м"][i],15)}`).join("")}</svg>
 ${tag(c[row.status],row.status==="PASS")} &nbsp; ${num(row.lux[2])}–${num(row.lux[0])} лк</section>
 <div class="sheet"><h3>213 допустимых проектов</h3>`+
 facts([["106","Проходят"],["40","Не проходят"],["67","Нужно уточнение"]])+
 `<p>Три точки на графике получены расчётом. Линия между ними помогает чтению. Для границ нужны только крайние значения.</p>
 <p>На q04 приватность улучшилась на 38 точек при том же свете. На q09 прибавилось 10,5 лк при той же приватности. Оба ответа теперь засчитываются.</p>
 <p>При переходе с 201 на 801 точку наблюдения изменились два решения о допуске из 581 проверки спальни. Для порога приватности брифа изменений не было.</p></div></div>`;
}

let token=0;
function render(){
  const rev=++token;
  document.querySelector("#nav").innerHTML=tabs.map((v,i)=>`<a data-tab="${i+1}" class="${i+1===st.tab?"active":""}" href="#${i+1}"><span class="num">0${i+1}</span>${v}</a>`).join("");
  const off={1:lattice,4:parser,5:critic,7:physics}[st.tab];
  const out=(html,key="")=>{root.innerHTML=`<article data-stage="${st.tab}" data-plan="${key}" data-pool="${st.pool}">${html}</article>`};
  if(off){out(off());return}
  const c=st.tab===3?cases()[st.repair]:null;
  const panel=c?c.pan:st.tab===6?"resval":"exam",i=c?c.i:st[panel],key=panel+i;
  const commit=()=>{
    if(token!==rev)return;
    const p={...lab[panel][i],...window.plates[key]};
    if(st.wall>=p.ring.length)st.wall=0;
    out(c?fixes(p,c):generation(p,st.tab===6),key);
  };
  if(window.plates[key])return commit();
  root.innerHTML="<p>Открываем чертежи…</p>";
  const script=document.createElement("script");script.src=key+".js";script.onload=commit;
  script.onerror=()=>{if(token===rev)root.innerHTML="<p>Не удалось открыть чертёж. Проверьте комплектность архива.</p>"};
  document.head.append(script);
}
function changeTab(){
 const n=Number(location.hash.slice(1));
 st.tab=Number.isInteger(n)&&n>=1&&n<=7?n:2;
 st.wall=st.tab===3?-1:0;
 render();
}
root.addEventListener("change",e=>{
  const id=e.target.id,v=e.target.value;
  if(id==="home"){
    st[st.tab===6?"resval":"exam"]=Number(v);st.wall=0;
  }else{
    st[id]=["strategy","pool","method","transfer","judge"].includes(id)?v:Number(v);
    if(id==="pool")st.repair=0;
    if(id==="pool"||id==="repair")st.wall=-1;
  }
  render();
});
root.addEventListener("click",e=>{
  const el=e.target.closest("[data-wall],[data-niche]");
  if (!el)return;
  if(el.dataset.wall!==undefined)st.wall=Number(el.dataset.wall);
  if(el.dataset.niche!==undefined)st.n=Number(el.dataset.niche);
  render();
});
addEventListener("hashchange",changeTab);
st.slot=lab.physics.slots.findIndex(r=>r.id==="q04 / light · 7");
st.phrase=lab.parser.pure.findIndex(r=>r.id==="m17");
changeTab();

