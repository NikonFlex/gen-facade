"""Одна сцена WebGL на вкладку. В карточках остаются кадры и независимые камеры."""

from .webgl_shaders import SHARED

_SETUP = """
(()=>{
const canvas=document.createElement('canvas'),shadowSize=1280
canvas.width=640
canvas.height=480
const gl=canvas.getContext('webgl2',{alpha:false,antialias:true})
const grid=document.querySelector('.gallery'),mode=grid.dataset.mode
const book={},names=[''],layers=Array.from({length:5},()=>({checked:true}))
"""

_ORBIT = """
const prepare=gl&&engine(gl)
// Крылья синтетических планов выходят во двор, вход — на противоположную сторону.
function orientation({contour,roof}){
 const views={u:[2.64,.53],l:[2.36,.5],t:[-2.48,.5],bay:[2.62,.34],extension:[-2.31,.45]}
 const [yaw,pitch]=views[contour]??[.56,roof==='shed'?.24:.39]
 return {yaw,pitch,zoom:1,panX:0,panY:0}
}
function orbit(card,scene){
 const view=prepare(scene)
 const initial=orientation(card.article.dataset)
 const {center:home,half}=frameHouse(scene.parts,basis(initial.yaw,initial.pitch))
 scene.parts=[]
 names.length=1
 let camera={...initial},pending=false,settle,preview=false
 function paint(){
  pending=false
  const {yaw,pitch,zoom,panX,panY}=camera
  const axes=basis(yaw,pitch)
  const center=add(add(home,axes.right,panX),axes.vertical,panY)
  const eye=add(center,axes.back,Math.hypot(...scene.all.size())+1)
  const vp=matrix(axes,eye,half/zoom,canvas.width/canvas.height)
  view.draw({vp,eye,axes,projection:'ortho'},preview)
  card.ctx.drawImage(canvas,0,0,card.el.width,card.el.height)
 }
 function update(moving=false){
  clearTimeout(settle)
  preview=moving
  if(moving)settle=setTimeout(()=>update(),110)
  if(!pending)requestAnimationFrame(paint)
  pending=true
 }
 function spin(dx=0,dy=0,factor=1,moving=false){
  camera.yaw+=dx
  camera.pitch=clamp(camera.pitch+dy,.035,1.52)
  camera.zoom=clamp(camera.zoom*factor,.48,4)
  update(moving)
 }
 function drag(x,y,pan){
  if(!pan)return spin(-x*.009,y*.008,1,true)
  const k=2*half/(card.el.clientHeight*camera.zoom)
  camera.panX-=x*k
  camera.panY+=y*k
  update(true)
 }
 const zoom=delta=>spin(0,0,Math.exp(-delta*.001),true)
 pointers(card.el,{drag,zoom},()=>{},e=>e.ctrlKey||e.altKey||document.activeElement===card.el)
 card.el.onpointerleave=()=>card.el.blur()
 paint()
 return {spin,reset(){camera={...initial};update()}}
}
"""

_QUEUE = """
function message({ctx,el},text){
 const sky=ctx.createLinearGradient(0,0,0,el.height)
 sky.addColorStop(0,'#e1eef4')
 sky.addColorStop(1,'#faf9ef')
 ctx.fillStyle=sky
 ctx.fillRect(0,0,el.width,el.height)
 ctx.fillStyle='#426264'
 ctx.font='500 18px system-ui'
 ctx.textAlign='center'
 ctx.fillText(text,el.width/2,el.height/2)
}
const cards=Object.create(null)
for(const el of grid.querySelectorAll('.mini3d')){
 const card={el,ctx:el.getContext('2d'),article:el.closest('article')}
 cards[el.dataset.slot]=card
 message(card,gl?'Загрузка 3D-модели…':'WebGL 2 недоступен')
}
const all=Object.values(cards),waiting=new Set()
let active=0,loaded=0
function distance(card){
 const {top,bottom}=card.el.getBoundingClientRect()
 return Math.max(0,top-innerHeight,-bottom)
}
async function load(card){
 active++
 card.busy=true
 try{
  const response=await fetch(card.el.dataset.src,{signal:AbortSignal.timeout(180000)})
  if(!response.ok)throw Error('GLB '+response.status)
  card.view=orbit(card,parse(await response.arrayBuffer()))
  card.el.dataset.ready='true'
  loaded++
 }catch(error){
  console.error(error)
  message(card,'Ошибка загрузки · ↺ повторить')
 }finally{
  active--
  card.busy=false
  pump()
 }
}
function pump(){
 if(!gl||active>=3)return
 const queue=[...waiting].filter(c=>!c.article.hidden&&distance(c)<=360)
 queue.sort((a,b)=>distance(a)-distance(b))
 for(const card of queue.slice(0,3-active)){
  waiting.delete(card)
  load(card)
 }
}
function enqueue(card){
 if(!card.busy&&!card.view)waiting.add(card)
}
const observer=new IntersectionObserver(entries=>{
 for(const entry of entries){
  const card=cards[entry.target.dataset.slot]
  if(entry.isIntersecting)enqueue(card)
  else waiting.delete(card)
 }
 pump()
},{rootMargin:'360px'})
all.forEach(c=>observer.observe(c.el))
function loadVisibleNow(){
 for(const card of all){
  if(!card.article.hidden&&distance(card)<=360)enqueue(card)
 }
 pump()
}
"""

_TOOLS = """
function spinCard(id,dYaw,dPitch,zoomFactor){
 cards[id]?.view?.spin(dYaw,dPitch,zoomFactor)
}
function resetCard(id){
 const card=cards[id]
 if(card.view)card.view.reset()
 else {enqueue(card);pump()}
}
grid.onclick=e=>{
 const button=e.target.closest('button')
 if(!button)return
 const {reset,zoom}=button.dataset
 if(reset)resetCard(reset)
 else spinCard(button.closest('.mini-stage').querySelector('canvas').dataset.slot,0,0,+zoom)
}
const filters=document.querySelector('#filters')
function filter(){
 const choices=[...new FormData(filters)].filter(([,v])=>v)
 let count=0
 for(const {article} of all){
  article.hidden=choices.some(([key,v])=>article.dataset[key]!==v)
  if(!article.hidden)count++
 }
 document.querySelector('#shown-count').textContent=count
 loadVisibleNow()
}
filters.onchange=filter
filters.onreset=()=>setTimeout(filter,0)
window.__lumeGallery={count:all.length,loadedCount:()=>loaded,spinCard,resetCard,loadVisibleNow}
})()
"""

GALLERY = _SETUP + SHARED + _ORBIT + _QUEUE + _TOOLS
