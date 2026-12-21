import assert from 'node:assert/strict'
import {readFileSync,writeFileSync,existsSync} from 'node:fs'
import {resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {createHash} from 'node:crypto'
export {select} from '../../../../docs/hybrid/gf30/registry/filter.mjs'

const docs='docs/hybrid/', old=docs+'gf21/', out=docs+'gf30/registry/'
const tools='tools/hybrid/fresh/', bench=tools+'bench22/parts/'
const read=path=>readFileSync(path,'utf8').trimEnd()
function table(path) {
  const [header,...lines]=read(path).split('\n')
  const keys=header.split('\t')
  return lines.map(line=>{
    const values=line.split('\t')
    assert.equal(values.length,keys.length,path+' '+values[0])
    return Object.fromEntries(keys.map((k,i)=>[k,values[i]]))
  })
}
const stages=['Не исследовано','Исследовано','Частично','Реализовано отдельно','Интегрировано и проверено','Исключено с причиной']
const [unknown,studied,partial,separate,,excluded]=stages
const ids=(text,prefix)=>text==='-'?[]:text.split(',').map(x=>prefix+Number(x))
const byRange=(id,ranges)=>ranges.find(([end])=>+id<=end)[1]
const scopes=table(tools+'synth/registry30.tsv')
const research={
  1:'gf#846 · У 12 из 25 упорядоченных пар пяти планов есть и уступ, и нависание. В серии 2.4 у всех 240 двухэтажных домов этажи совпадают. Это опыт с контурами, без оценки частоты в застройке.',
  2:'gf#847 · В раннем опыте обычная вальма core прошла на bar и cut, получила отказ на wing, court и bay. Straight skeleton даёт на этих трёх планах 1, 2 и 2 ендовы. В отдельном опыте четыре ендовы выходят во внутренний двор.',
  5:'gf#847 · Сдвиг крайней стойки на 0,5 м нарушает контакт. В проверке стока крыла отклонены обратный ход, цикл и путь без выхода. Прочность не рассчитывалась.'}
const trust='По коду и отчётам о проверках. Визуальная приёмка 3.0 не подтверждена.'
const demos={
  support:'Стойки и сток',shift:'Сдвиг этажа',compound:'Составная вальма',secondLight:'Второй свет',loggia:'Лоджия',
  garage:'Гараж',night:'Ночь',equipment:'Кондиционер',seams:'Швы панелей',
  neighbour:'Соседний дом',gallery:'Галерея'
}
function example(key){
  assert.ok(demos[key],key)
  return {label:demos[key],href:key==='gallery'?'../gallery/':'../?demo='+key}
}
function reports(versions){
  return versions.map(v=>{
    const file=docs+'gf'+v.replace('.','')+'.md'
    assert.ok(existsSync(file),file)
    return file
  }).join(' · ')
}
function directions(){
  return scopes.map(d=>{
    assert.ok(existsSync(docs+d.file))
    const status={partial,separate}[d.stage]
    assert.ok(status&&d.basis)
    const report=research[d.dir]
    const path=d.dir==='1'?'846/README.md':'847/README.md'
    const versions=d.versions.split(' ')
    const previous=docs+d.file+(report?' · '+docs+'gf30/'+path:'')
    return {...d,id:'D'+d.dir,status,...(report?{research:report}:{}),versions:[d.previous,...versions],
      links:d.links.split(' '),examples:d.examples.split(' ').map(example),
      geometry:d.params,where:'Частные дома в 1–2 этажа',compatible:'См. связанные позиции',
      source:reports(versions)+' · '+previous,trust}
  })
}
function updateEvidence(index){
  const seen=new Set()
  for(const entry of table(tools+'synth/registry30-evidence.tsv')){
    const versions=entry.versions.split(' ')
    for(const id of entry.ids.split(' ')){
      const row=index.get(id)
      assert.ok(row&&/^([IS])\d+$/.test(id)&&row.status!==excluded&&!seen.has(id),id)
      seen.add(id)
      const scope=row.scope||row.versions.join(', ')+' · '+row.limit
      const check=id.startsWith('I')?inventoryCheck(id.slice(1),row.name):row.check
      if(id.startsWith('I')) row.geometry='Опись 2.0 · '+row.geometry
      Object.assign(row,{basis:entry.basis,limit:entry.limit,status:partial,scope,check,trust,
        versions:[...row.versions,...versions],source:reports(versions)+' · '+row.source})
    }
  }
}
export function summarize(path){
  const raw=readFileSync(path)
  const {cards}=JSON.parse(raw)
  assert.equal(cards.length,480)
  assert.equal(new Set(cards.map(c=>c.id)).size,cards.length)
  const usage={}
  for(const card of cards){
    const requested=new Set(card.input.decor.items)
    const applied=new Set(card.applied)
    for(const id of applied) assert.ok(requested.has(id))
    for(const id of requested){
      assert.ok(Number.isInteger(id)&&id>=1&&id<=183)
      const row=usage[id]??={asked:0,used:0,request:card.id}
      row.asked++
      if(applied.has(id)){
        row.used++
        row.example??=card.id
      }
    }
  }
  return {sha256:createHash('sha256').update(raw).digest('hex'),usage}
}

const inventoryDirs=[[4,6],[7,7],[16,6],[46,3],[49,4],[53,3],[63,4],[87,2],[95,4],[96,5],
  [106,4],[126,1],[129,4],[145,8],[163,9],[178,7],[180,11],[186,10],[187,2],[190,10],
  [191,12],[193,11],[194,12],[195,6],[196,5],[197,11]]
const legacy={A:'Реализация 2.0',L:'Фрагмент или описание',P:'Ранний генератор',V:'Отдельная визуализация',N:'Реализация не найдена в исходной описи'}
const later={
  47:['2.4','gf24.md','Проверен стык пути с лестницей на синтетических входах',separate],
  116:['2.4','gf30/846/README.md',research[1],studied],
  117:['2.4','gf30/846/README.md',research[1],studied],
  107:['2.3','gf23/final.md','В 3.0 проверять только один и два этажа',separate],
  148:['2.4','gf24.md','Калитка напротив лестницы, произвольная посадка не проверена'],
  180:['2.4','gf24.md','240 домов с закреплёнными проёмами, частичные ограничения отдельно'],
  194:['2.1','gf21/controls.md','SVG и GLB проверялись отдельно от участка',separate],
  81:['2.2','gf22/roofForms.md','Два пересекающихся конька на прямоугольнике'],
  160:['2.4','gf24.md','Подпорная стенка и ступени на условном склоне'],
  195:['2.1','gf21/README.md','24 экспериментальных профиля'],
  196:['2.2','gf22/forms.md','Проверка комплекта без расчёта прочности'],
  197:['2.0','evidence.md','Для предпочтений нужны наблюдения'],
}
const checks=[
  [16,'проверить стык на углу и отсутствие захода на стекло'],
  [46,'сверить контур и свободный просвет на листе и в 3D'],
  [63,'сверить ось двери и свободный проход по площадке'],
  [87,'проверить привязку к скату и стыки в сечении'],
  [106,'сверить границу настила и отсутствие ограждения поперёк выхода'],
  [126,'сопоставить контуры по этажам с заданием и проверить замыкание стен'],
  [129,'проверить свободный габарит въезда и стык с подъездом'],
  [139,'сравнить два режима света при одной камере и неизменной геометрии'],
  [145,'проверить крепление и пересечения с окнами и соседними приборами'],
  [163,'сверить границы на плане и свободный проход до входа'],
  [178,'изменить отделку и сверить границы и масштаб при закреплённых проёмах'],
  [191,'поменять один входной признак и вручную сверить расчёт на двух планах'],
  [194,'повторить один вход и сравнить геометрию и параметры результата'],
  [195,'сравнить 24 профиля на одном контуре с явным списком запретов'],
  [196,'показать контакт опор и отказ на разрыве без вывода о прочности'],
  [197,'сверить ранжирование с независимыми оценками людей']]
function inventoryCheck(id,name){
  return 'Для «'+name+'» '+byRange(id,checks)+'.'
}
function inventory(){
  const lines=read(old+'inventory.list').split('\n').filter(l=>!l.startsWith('#'))
  return table(old+'inventory-coverage.tsv').map((r,i)=>{
    const [label,module,note,example]=lines[i].split('|')
    assert.equal(label,r.status+' '+r.name)
    const dir=byRange(r.id,inventoryDirs), scope=scopes[dir-1]
    const direct=ids(r.variants,'E'), related=ids(r.related,'E')
    const extra=later[r.id]
    const status=extra?(extra[3]||partial):direct.length||'APV'.includes(r.status)?separate:
      r.status==='L'||related.length?partial:unknown
    const versions=new Set(['2.0'])
    if(direct.length||related.length) versions.add('2.1')
    if(extra) versions.add(extra[0])
    const checked=r.id==='47'?'2.4 · Проверен подход к лестнице на пяти синтетических планах 12 × 9 м. Приёмки 3.0 нет.':undefined
    return {...(checked?{scope:checked}:{}),id:'I'+r.id,name:r.name,dir,status,versions:[...versions],links:[...direct,...related],
      purpose:scope.purpose,geometry:note,params:example&&example!=='all'?example:scope.params,where:scope.name+' · '+legacy[r.status],
      compatible:'2.1 · варианты '+(direct.join(' ')||'—')+' · связь '+(related.join(' ')||'—'),
      limit:[r.gap==='—'?'Вариант не гарантирует полный охват позиции':r.gap,extra?.[2]].filter(Boolean).join('. '),
      source:old+'inventory.list · '+module+' · inventory-coverage.tsv #'+r.id+(extra?' · '+docs+extra[1]:''),
      trust:'Снимок описи 2.0. Сводная оценка без повторной приёмки.',
      check:inventoryCheck(r.id,r.name)+' '+(extra?.[2]||note)}
  })
}

const elementDirs=[[21,6],[68,3],[88,4],[93,5],[108,4],[119,2],[120,7],[132,2],[148,8],[174,9],[176,4],[183,8]]
const reasons={
  49:'Нет окна с нужным числом ячеек panes в trim21.',
  53:'Нет окна с нужным числом ячеек panes в trim21.',
  62:'Вход 1,22 м. Порог листа в door21.leaf — 1,42 м внутри рамы. С двумя отступами по 0,07 м входу нужно 1,56 м. В 2.8 найдена правка для 17 из 40 запросов, у 23 вход закреплён · docs/hybrid/gf28.md',
  70:'20 конфликтов с E75. На остальных 40 одиночный портал проходит после отключения canopy.',
  94:'Один конфликт с E91, четыре с E95.',
  97:'Конфликт с E93.',
  98:'40 конфликтов с E90 и 20 с E103.',
  127:'Требуется плоская крыша. В выборке 8 вальмовых и 12 двускатных.',
  140:'Конфликт с E90.'}
function applications(s,prev,u){
  const versions=[]
  if(Number(s.gallery)>0) versions.push('2.1')
  if(prev?.houses>0) versions.push('2.2')
  if(u?.used>0) versions.push('2.3','2.4')
  return versions
}
function elements(usage){
  const questions=new Map(table(old+'evidence-questions.tsv').map(q=>[q.id,q]))
  const status=table(old+'status.tsv')
  const probe=JSON.parse(read(bench+'probe.json')).usage
  return table(bench+'parts.tsv').map(p=>{
    const s=status[p.id-1],q=questions.get(p.question),prev=probe[p.id],u=usage[p.id]
    assert.equal(s.name,p.name)
    assert.equal(s.question,p.question)
    assert.equal(s.status,'example_verified')
    assert.ok(existsSync(tools+'synth/'+s.module)&&existsSync('tests/'+s.test),p.id)
    return {id:'E'+p.id,name:p.name,dir:byRange(p.id,elementDirs),status:separate,links:[],
      versions:applications(s,prev,u),
      ...(u&&!u.used?{reason:reasons[p.id]+' · docs/hybrid/gf30/coverage24.md'}:{}),
      usage:u?.used?'Применён':u?'Только запрос':'Нет запроса',
      purpose:p.role+' · '+p.purpose,geometry:p.placement,params:q.size+' · '+q.count,
      where:'2.2 · профили '+(p.profiles==='-'?'без назначения':p.profiles)+' · '+p.priority,compatible:'Связанные E · '+p.related+' · '+p.review,
      limit:q.limit+'. Отказ · '+p.reject+' · '+s.limitation,
      source:old+'status.tsv #'+p.id+' · '+s.module+' · '+s.test+' · evidence-questions.tsv '+p.question+' · '+p.source+' · '+bench+'parts.tsv',
      trust:'2.1 · проверен пример · '+(p.basis==='direct_source'?'прототип':'аналогия')+'. Правило размещения — гипотеза.',
      check:'Воспроизвести example21 №'+p.id+' и сверить «'+p.name+'» в журнале и геометрии. Проверить отказ или коррекцию при условии «'+p.reject+'».',
      history:'2.1 · '+s.gallery+' в галерее из 1 000 домов. 2.2 · '+(prev?.houses||0)+' из '+(prev?.requested||0)+' запросов на 120 домах. 2.3 → 2.4 · '+
        (u?.used||0)+' из '+(u?.asked||0)+' на 480 домах'+(u?' · '+(u.example?'применение '+u.example:'запрос '+u.request):'')}
  })
}

// Тематические пары Q → I редакционные. Они не переносят статус проверки.
const questionLinks=[
  183,184,179,191,184,179,189,190,146,149,148,47,91,182,94,91,73,21,166,197,
  146,17,185,17,188,146,51,17,179,19,19,127,165,31,48,187,191,191,197,197,
  197,191,197,197,90,91,51,94,94,182,184,191,21,146,17,68,69,185,164,116,
  111,95,31,109,117,113,197,183,184,21,24,166,24,183,192,195,195,181,181,186,
  146,147,189,190,25]
function questions(items){
  const criteria=table('docs/ijs/criteria.tsv'),routes=table('docs/ijs/routes.tsv')
  const states={'измерение':studied,'частично':partial,'нужны данные':unknown}
  return table(docs+'evidence-status.tsv').map((r,i)=>{
    const c=criteria[i],route=routes[i],item=items[questionLinks[i]-1]
    assert.equal(r.id,c.id)
    assert.equal(route.id,c.id)
    return {id:'Q'+Number(r.id),dir:item.dir,name:c.question,status:states[r.state],versions:['2.0'],
      links:[item.id],purpose:c.group,geometry:c.condition,params:r.param==='-'?route.next_measure:r.param,
      where:route.route,compatible:'Сравнить вопросы · '+c.compare,limit:r.limit,
      source:docs+'evidence.md § '+r.id+' · '+r.module+' · '+r.related+' · docs/ijs/'+c.source,
      trust:r.state+' · синтетический опыт не устанавливает предпочтения',check:route.next_measure}
  })
}
function additions(){
  const rules=[
    [11,'Редактор и история','2.1','gf21/edit.md',separate,'Правка группы','Изменить цвет одной группы, отменить и повторить, сверить SVG'],
    [11,'Сравнение на одном плане','2.2','gf22/forms.md',separate,'Исходная серия','Сопоставить контуры и seed пары до и после'],
    [12,'Сохранение всего проекта','2.4','gf24.md',partial,'Ссылка хранит часть состояния','Загрузить проект в чистой сессии и сравнить дом, сад и правки'],
    [9,'Автовыбор сада','2.4','garden24.md',separate,'24 профиля, 7 садов. Сочетания гипотетические','Повторить garden24.test.mjs и смену сада в общей сцене'],
    [12,'Импорт SVG GenPlan и текст','3.0','AGENTS.md',partial,'Основной модуль вне общей студии','Сверить стены и заданные проёмы после импорта'],
    [12,'PDF, IFC и DXF','3.0','AGENTS.md',partial,'Выходы основного модуля','Сверить оси и размеры экспорта с общей сценой'],
  ]
  const exclusions=[
    [1,'Три этажа и выше','Предел задачи — два этажа'],
    [5,'Полный инженерный расчёт','Проверяем геометрию, без расчёта нагрузок'],
    [8,'Фотореализм','Цель — векторное представление'],
    [10,'Генерация интерьеров','Комнаты нужны как вход для расчёта проёмов'],
    [6,'Дворцы и соборы','Исследуются частные дома'],
    [11,'Обучение нейросетей','Отнесено к следующему этапу']]
  for(const [dir,name,reason] of exclusions) rules.push([dir,name,'3.0',null,excluded,reason])
  return rules.map(([dir,name,version,file,status,limit,check],i)=>{
    const d=scopes[dir-1]
    const scope=file==='garden24.md'?'2.4 · Проверена повторяемость выбора сада для 24 профилей. Качество сочетаний не оценивалось.':undefined
    return {...(scope?{scope}:{}),id:'S'+(i+1),name,dir,status,versions:[version],links:[],
      purpose:d.purpose,geometry:d.params,params:d.params,where:d.name,compatible:'Частные дома в 1–2 этажа',
      source:file?(file==='AGENTS.md'?file:docs+file):'gf#844 · границы стратегии 3.0',
      trust:status===excluded?'Решение о границах этапа':'По описанию версии',limit,
      check:check||'Исключить из обязательной приёмки 3.0'}
  })
}
export function build({usage}){
  const items=inventory()
  const rows=[...directions(),...items,...elements(usage),...questions(items),...additions()]
  const index=new Map(rows.map(r=>[r.id,r]))
  updateEvidence(index)
  for(const row of rows){
    if(!row.id.startsWith('D')) row.links.push('D'+row.dir)
    for(const id of row.links){
      const other=index.get(id)
      if(!other.links.includes(row.id)) other.links.push(row.id)
    }
    row.links=[...new Set(row.links)]
  }
  return {stages,rows}
}
if(resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  const save=(file,data)=>writeFileSync(out+file,JSON.stringify(data,null,2)+'\n')
  if(process.argv[2]) save('usage.json',summarize(process.argv[2]))
  save('registry.json',build(JSON.parse(read(out+'usage.json'))))
}
