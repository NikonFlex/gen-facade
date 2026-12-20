const $=id=>document.getElementById(id);
const db=await (await fetch('compare.json')).json();
const rule=$('rule'),home=$('home'),mode=$('mode'),frame=$('frame');
const titles={copy:'По образцу',lower:'Образец − 150 мм',higher:'Образец + 150 мм',grid:'Сетка 3 м',fixed:'Низ 0,9 м · высота 1,2 м',proportional:'По высоте этажа',width_center:'По ширине · общий центр',width_head:'По ширине · общий верх',empty:'Без окон'};
Object.assign(titles,{rooms_0:'По центрам комнат',rooms_1:'Сетка по комнатам',wall_0:'По центрам пролётов',wall_1:'Сетка по пролётам',move_2301_0:'Контроль · комнаты с противоположной стороны'});
for(const [id,title] of Object.entries({linear:'Число окон',saturated:'С насыщением',glazing:'Площадь остекления'})){
 for(const [suffix,where] of Object.entries({house:'весь дом','0.0_0.0':'ряды','0.2_0.0':'оси','0.2_0.2':'оси и стороны'})){
  titles[id+'_'+suffix]=title+' · '+where;
 }
}
for(const [id,title] of Object.entries({linear:'Число',glazing:'Площадь'})){
 for(const weight of ['0.0','0.2']){
  titles[id+'_'+weight+'_preserve']=title+' · '+weight+' · ставни с сохранением числа';
  titles[id+'_'+weight+'_naive']=title+' · '+weight+' · ставни без ограничений';
 }
}
const label=k=>titles[k]||'Пролёты · шаг '+k.split('_')[1]+' м · ширина '+k.split('_')[2]+' м';
const names={S:'Юг',E:'Восток',N:'Север',W:'Запад'};
const hint=$('hint');
let data,trial;
function choose(){
 const cases=db[home.value+($('glazed').checked?'-glazed':'')];
 hint.hidden=mode.value==='blind';
 const previous=hint.value;
 hint.replaceChildren(new Option('Без образца',''),...cases.hints.map(d=>new Option('Образец '+d.hint,d.hint)));
 if(previous&&cases.hints.some(r=>String(r.hint)===previous))hint.value=previous;
 trial=!hint.hidden&&hint.value!=='';
 data=trial?cases.hints[hint.selectedIndex-1]:cases[mode.value];
 const prev=rule.value;
 rule.replaceChildren(...data.scores.names.map(k=>new Option(label(k),k)));
 if(data.scores.names.includes(prev))rule.value=prev;
 if(trial&&!['lower','higher','copy'].includes(prev))rule.value='copy';
 if(home.value!=='skr'||trial)frame.checked=false;
 $('frameLabel').hidden=home.value!=='skr'||trial;
 if(trial)$('trim').checked=false;
 $('trim').disabled=trial;
 draw();
}
function polygon(points,fill,stroke,width,dash=''){
 return '<polygon points="'+points.map(p=>p.join(',')).join(' ')+'" fill="'+fill+'" stroke="'+stroke+'" stroke-width="'+width+'" stroke-dasharray="'+dash+'"/>';
}
function row(r){
 const l=r.length,v=r.variants[rule.selectedIndex];
 const wall=polygon([[0,0],[l,0],[l,r.edge],[l/2,r.peak],[0,r.edge]],'#f6f5f0','#7e938c',.035);
 const doors=r.doors.map(o=>'<rect x="'+(o.offset-o.width/2)+'" y="0" width="'+o.width+'" height="2" fill="#c89a5588"/>');
 const colors={wide:'#9263ba',flat:'#e69b18',bare:'#bf4232'};
 const trim=$('trim').checked?v.trim.map(o=>polygon(o.points,colors[o.profile]+'4d',colors[o.profile],.035)):[];
 const pred=v.accepted.map(p=>polygon(p,'#149fa24d','#149fa2',.066));
 const sample=r.hint?[polygon(r.hint,'#fdc74966','#bc750d',.045)]:[];
 const truth=(frame.checked?r.frames:r.truth).map(p=>polygon(p,'none','#1d3331',.047));
 const bad=$('reject').checked?v.rejected.map(p=>polygon(p,'#ce53351a','#bd4629',.04,'.12 .08')):[];
 return '<g transform="translate(0 '+r.pitch*r.level+')">'+[wall,...doors,...sample,...trim,...pred,...truth,...bad].join('')+'</g>';
}
function draw(){
 const name=rule.value,stats=data.scores,v=stats.results[name];
 const m=frame.checked?stats.visible_frame[name]:v;
 const bound=frame.checked?stats.frame_oracle:stats.oracle;
 const val=x=>x.f1.toFixed(3);
 const counts=[v.n+' прогнозов / '+stats.total+' целей','По ширине и оси · F1@0,50 '+val(v.x50),'Контур · F1@0,50 '+val(m.mask50),
 'Контур · F1@0,75 '+val(m.mask75),'Отсечено '+(v.raw_n-v.n)+' из '+v.raw_n];
 const rooms=/^(rooms|move|wall)_/.test(name);
 if(rooms)counts.pop();
 if(v.mae_mm!==undefined)counts.push('Ошибка до отбраковки '+v.mae_mm.toFixed(1)+' мм');
 const info=data.rows.flatMap(r=>r.variants[rule.selectedIndex].trim);
 const count=kind=>info.filter(o=>o.profile===kind).length;
 $('summary').textContent=$('trim').checked?'Фиолетовый — ставни ('+count('wide')+'), жёлтый — только наличник ('+count('flat')+'), красный — нет места ('+count('bare')+'). Габариты условные, оформление относится к прогнозам.':'';
 if(name.endsWith('naive')||name.endsWith('preserve')){
  const [base,w]=name.split('_');
  const before=stats.results[base+'_'+w+'_'+w].n;
  $('summary').textContent+=' До перевыбора было '+before+' окон, после — '+v.n+'.';
 }
 $('facts').innerHTML=counts.map(x=>'<span>'+x+'</span>').join('');
 const lev=home.value.startsWith('lev');
 const width=Math.max(12.8,...data.rows.map(r=>r.length));
 const height=lev?4:8.1;
 $('sides').innerHTML=Object.entries(names).map(([k,title])=>{
  const rows=data.rows.filter(r=>r.side===k);
  return '<figure><figcaption><b>'+(home.value!=='kit'?title:({S:'−Y',E:'+X',N:'+Y',W:'−X'})[k])+'</b><small>'+rows[0].length+' м</small></figcaption><svg viewBox="-0.4 -'+height+' '+(width+.8)+' '+(height+.4)+'"  role="img" aria-label="Сторона '+k+'"><g transform="scale(1 -1)">'+rows.map(row).join('')+'</g></svg></figure>';
 }).join('');
 $('notes').textContent=trial?'Золотым отмечен образец. Его высота и низ известны, само окно исключено из оценки. Ошибка отметок учитывает и отклонённые прогнозы.':rooms?'Отдельная проверка с планом помещений KIT. Для каждого участка используется центр или шаг около 3 м. Эти варианты не входят в базовый пул.':'Если выбирать для каждого ряда лучший вариант по известному ответу, потолок F1 составит '+val(bound.mask50)+' при пороге 0,50 и '+val(bound.mask75)+' при 0,75. Это два отдельных оптимума.';
 if(stats.upper){
  const upper=stats.upper,max=Math.max(...upper.limits.map(o=>o.best));
  $('notes').textContent+=' Даже при свободном переносе прямоугольников без изменения размера порог 0,50 достижим для '+upper.possible50+' из '+stats.total+' целей, 0,75 для '+upper.possible75+'. Наибольший возможный IoU '+max.toFixed(3)+'.';
 }
 $('details').textContent=(lev?'Рабочая версия Jiri Lev. Ширина по '+(home.value==='lev2'?'ведомости.':'разрыву плана.')+' Высота по ведомости.':home.value==='skr'?(frame.checked?'Контур целиком по видимой раме фасада.':'Ширина и ось из плана, высота и низ по видимой раме фасада.')+' У N2.1 разрез расходится с фасадом.':'Контуры проёмов взяты из IFC. Фронтонные окна круглые.')+' На схеме высота заданных дверей условная. Красный пунктир показывает отсеянные окна.';
}
for(const id of ['mode','home','glazed','hint'])$(id).onchange=choose;
for(const id of ['rule','reject','frame','trim'])$(id).onchange=draw;
const query=new URLSearchParams(location.search);
if(Object.hasOwn(db,query.get('house'))&&!query.get('house').endsWith('-glazed'))home.value=query.get('house');
if(query.get('mode')==='given')mode.value='given';
$('glazed').checked=query.get('glazed')==='1';
choose();
if([...hint.options].some(o=>o.value===query.get('hint'))){hint.value=query.get('hint');choose()}
if(data.scores.names.includes(query.get('rule'))){rule.value=query.get('rule');draw()}
