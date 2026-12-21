import {select,restoreSelection} from './filter.mjs'
async function load(){
  const response=await fetch('registry.json',{signal:AbortSignal.timeout(15000)})
  if(!response.ok) throw Error(response.status)
  return response.json()
}
const {rows,stages}=await load().catch(error=>{
  document.querySelector('#count').textContent='Не удалось загрузить registry.json. Обновите страницу. '+error.message
  throw error
})
const kinds={D:'Направления',I:'Опись',E:'Элементы',Q:'Вопросы',S:'Дополнения'}
const labels={basis:'Что проверено',research:'Ранний опыт',scope:'История',reason:'Пропуск в 2.4',purpose:'Назначение',geometry:'Геометрия',params:'Параметры',where:'Применимость',
  compatible:'Совместимость',history:'Дома',limit:'Ограничения',source:'Источники',trust:'Достоверность'}
const form=document.querySelector('form'),list=document.querySelector('aside'),card=document.querySelector('article')
const index=new Map(rows.map(r=>[r.id,r]))
const directions=select(rows,{kind:'D'})
function add(parent,tag,text){
  const node=document.createElement(tag)
  node.textContent=text
  parent.append(node)
  return node
}
function link(parent,id,label){
  const a=add(parent,'a',label)
  a.title=index.get(id).name
  a.href='#'+id
  return a
}
function render(r){
  card.replaceChildren()
  if(!r) return add(card,'p','Совпадений нет. Измените фильтры.')
  const top=add(card,'div','')
  top.className='top'
  add(top,'small',r.id+' / '+index.get('D'+r.dir).name+' · '+(r.versions.join(', ')||'Нет применений в сериях'))
  add(top,'strong',r.status).className='s'+stages.indexOf(r.status)
  add(card,'h2',r.name)
  if(r.examples){
    const links=add(card,'p','Проверить на примере · ')
    for(const {href,label} of r.examples) add(links,'a',label).href=href
  }
  add(card,'p','Критерий приёмки · '+r.check).className='check'
  const dl=add(card,'dl','')
  for(const [key,title] of Object.entries(labels)){
    if(!r[key]) continue
    add(dl,'dt',title)
    add(dl,'dd',r[key])
  }
  add(card,'h3','Связанные записи')
  for(const id of r.links) link(card,id,r.links.length>8?id:id+' · '+index.get(id).name)
}
function update({selection:filters,record,outside}){
  const result=select(rows,filters)
  const current=record||result[0]
  document.querySelectorAll('nav button').forEach(b=>b.setAttribute('aria-pressed',b.value===filters.kind))
  const counts=stages.map(s=>[s,result.filter(r=>r.status===s).length]).filter(([,n])=>n)
  document.querySelector('#count').textContent=['Найдено '+result.length,...counts.map(([s,n])=>s+' '+n)].join('  ·  ')
  list.replaceChildren()
  for(const row of result){
    const a=link(list,row.id,'')
    a.setAttribute('aria-current',row===current)
    add(a,'small',row.id+'  /  '+row.status)
    add(a,'div',row.name)
  }
  render(current)
  if(outside){
    const notice=document.createElement('p')
    notice.textContent='Карточка вне текущего отбора. Фильтры сохранены.'
    card.prepend(notice)
  }
  const active=list.querySelector('[aria-current=true]')
  if(active) list.scrollTop+=active.getBoundingClientRect().top-list.getBoundingClientRect().top-1
}
function restore(){
  const url=new URL(location.href)
  for(const el of form.elements){
    if(!el.name) continue
    const value=url.searchParams.get(el.name)||''
    if(el.value!==value) el.value=value
  }
  update(restoreSelection(index,url,Object.fromEntries(new FormData(form))))
}
function change(filters,id=''){
  const url=new URL(location.href)
  url.search=new URLSearchParams(Object.entries(filters).filter(([k,v])=>v||k==='kind'))
  url.hash=id
  history.replaceState(null,'',url)
  restore()
}
for(const [key,name] of Object.entries({'':'Все',...kinds})){
  const b=add(document.querySelector('nav'),'button',name+' · '+select(rows,{kind:key}).length)
  b.value=key
  b.onclick=()=>change({...Object.fromEntries(new FormData(form)),kind:key})
}
for(const d of directions) form.elements.dir.add(new Option(d.name,d.dir))
for(const key of ['status','version','usage']){
  const values=key==='status'?stages:[...new Set(rows.flatMap(r=>key==='version'?r.versions:r.usage||[]))]
  if(key==='version') values.sort((a,b)=>a.localeCompare(b,'ru',{numeric:true}))
  for(const value of values) form.elements[key].add(new Option(value,value))
}
form.oninput=()=>{
  const filters=Object.fromEntries(new FormData(form))
  const kind=document.querySelector('nav [aria-pressed=true]')?.value
  change({...filters,kind:filters.usage?'E':kind})
}
form.onsubmit=e=>e.preventDefault()
form.onreset=e=>{e.preventDefault();change({kind:''})}
window.onhashchange=restore
restore()
