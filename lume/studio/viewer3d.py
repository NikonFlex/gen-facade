"""Ортографическая камера. Буфер глубины одновременно хранит индекс видимого узла."""

import json

from lume.contracts.style_registry import load_style_registry

LAYERS = ("Стены", "Кровля и трубы", "Окна и двери", "Декор 24×183", "Участок и деревья")


def viewer(item, url, mode):
    boxes = "".join(f'<label><input type="checkbox" checked>{s}</label>' for s in LAYERS)
    records = {k: v.model_dump(mode="json") for k, v in item.passports.items()}
    items = load_style_registry().items
    for row in records.values():
        idx = row["catalog_item_id"]
        code = items[idx - 1].evidence_by_profile[str(item.style_profile_id)] if idx else None
        row["evidence"] = code if code in ("E", "V") else "fallback"
    encoded = json.dumps(records, ensure_ascii=False).replace("<", r"\u003c")
    return f"""
    <section class="scene">
    <article class="stage {mode}">
    <canvas id="orbit" width="1280" height="704" data-src="{url}" data-mode="{mode}"
    aria-label="Объёмная модель дома"></canvas>
    <div class="tools" id="layers">{boxes}<button id="reset">Сброс вида</button></div>
    </article>
    <article class="passport"><small>INSPECTOR / 03</small><h2>Паспорт элемента</h2>
    <div id="info">Нажмите на элемент дома или двора на модели или чертеже.</div>
    <p>Потяните мышью для поворота. Колесо меняет масштаб.</p></article></section>
    <script type="application/json" id="passports">{encoded}</script><script>{SCRIPT}</script>
    """


SCRIPT = """
(()=>{
const canvas=document.querySelector('#orbit'),ctx=canvas.getContext('2d')
const W=canvas.width,H=canvas.height, pixels=ctx.createImageData(W,H)
const ids=new Uint32Array(W*H), depth=new Float32Array(W*H)
const book=JSON.parse(document.querySelector('#passports').textContent)
const layers=[...document.querySelectorAll('#layers input')]
const names=[''], parts=[], center=[0,0,0]
let angle,tilt,zoom,drag,span=1
const mode=canvas.dataset.mode
function inspect(key){
 const p=book[key]
 if(!p)return
 const box=document.querySelector('#info')
 box.replaceChildren()
 const flux=p.flux_ulx==null?'—':(p.flux_ulx/1e6).toFixed(2)+' лк'
 const pairs=[['ID',key],['Категория',p.category],['Каталог',p.catalog_item_id??'—'],
 ['Материал',p.material],['OKLCH',p.oklch_text],['Поток',flux],
 ['Стиль',p.evidence+' · '+p.style_evidence]]
 for(const [label,value] of pairs){
  const row=document.createElement('div')
  row.textContent=label+' · '+value
  box.append(row)
 }
 box.style.borderTop='18px solid '+p.hex_color
}
document.addEventListener('click',e=>{
 const node=e.target.closest('[data-element-id]')
 if(node){
  inspect(node.dataset.elementId)
  document.querySelector('.passport').scrollIntoView({block:'nearest'})
 }
})
function group(id){
 const patterns=[/^(wall|finish|gable|plinth)/,/^(roof|stack|fascia|gutter|drain|funnel)/,
 /^opening/,/^(decor|attached|guard|shadow)/,/^(yard|tree|site|terrain|fence|path)/]
 const i=patterns.findIndex(r=>r.test(id))
 return i<0?3:i
}
function parse(buf){
 const head=new DataView(buf), n=head.getUint32(12,true)
 if(head.getUint32(0,true)!==0x46546c67||head.getUint32(4,true)!==2)throw Error('glTF')
 const doc=JSON.parse(new TextDecoder().decode(new Uint8Array(buf,20,n)))
 function read(i,Type){
  const a=doc.accessors[i], v=doc.bufferViews[a.bufferView]
  return new Type(buf,28+n+v.byteOffset+(a.byteOffset||0),v.byteLength/Type.BYTES_PER_ELEMENT)
 }
 const lo=[Infinity,Infinity,Infinity], hi=lo.map(x=>-x)
 for(const node of doc.nodes){
  const a=doc.meshes[node.mesh].primitives[0].attributes
  const p=read(a.POSITION,Float32Array),color=read(a.COLOR_0,Uint8Array)
  for(let i=0;i<p.length;i++){
   lo[i%3]=Math.min(lo[i%3],p[i]);hi[i%3]=Math.max(hi[i%3],p[i])
  }
  parts.push({p,color,id:names.push(node.name)-1,layer:group(node.name)})
 }
 center.forEach((_,i)=>center[i]=(lo[i]+hi[i])/2)
 span=Math.max(hi[0]-lo[0],hi[2]-lo[2])
 reset()
}
function project(p,i){
 const x=p[i]-center[0],y=p[i+1]-center[1],z=p[i+2]-center[2]
 const u=x*Math.cos(angle)+z*Math.sin(angle),v=z*Math.cos(angle)-x*Math.sin(angle)
 const k=zoom*H/span
 return [W/2+k*u,H/2-k*(y*Math.cos(tilt)-v*Math.sin(tilt)),
         v*Math.cos(tilt)+y*Math.sin(tilt)]
}
function light(p,i){
 const x=p[i+3]-p[i], y=p[i+4]-p[i+1], z=p[i+5]-p[i+2]
 const u=p[i+6]-p[i], v=p[i+7]-p[i+1], w=p[i+8]-p[i+2]
 const a=y*w-z*v,b=z*u-x*w,c=x*v-y*u
 const sun=mode==='day'?[.45,.82,.35]:[.86,.34,.36]
 const cosine=Math.abs(a*sun[0]+b*sun[1]+c*sun[2])/Math.hypot(a,b,c)
 return .68+.46*cosine
}
function triangle(pts,rgb,id){
 const [[x,y,z],[a,b,c],[u,v,w]]=pts
 const det=(b-v)*(x-u)+(u-a)*(y-v)
 if(Math.abs(det)<.001)return
 const left=Math.max(0,Math.floor(Math.min(x,a,u)))
 const right=Math.min(W-1,Math.ceil(Math.max(x,a,u)))
 const top=Math.max(0,Math.floor(Math.min(y,b,v)))
 const end=Math.min(H-1,Math.ceil(Math.max(y,b,v)))
 for(let j=top;j<=end;j++) for(let i=left;i<=right;i++){
  const m=((b-v)*(i-u)+(u-a)*(j-v))/det
  const n=((v-y)*(i-u)+(x-u)*(j-v))/det
  if(m<0||n<0||m+n>1.00001)continue
  const h=m*z+n*c+(1-m-n)*w,k=j*W+i
  if(h<depth[k]-.00001)continue
  depth[k]=h;ids[k]=id
  pixels.data.set(rgb,k*4)
 }
}
function draw(){
 depth.fill(-Infinity);ids.fill(0);pixels.data.fill(0)
 for(const {p,color,id,layer} of parts){
  if(!layers[layer].checked)continue
  for(let i=0;i<p.length;i+=9){
   const f=light(p,i)
   const rgb=[color[0]*f,color[1]*f,color[2]*f,255]
   triangle([project(p,i),project(p,i+3),project(p,i+6)],rgb,id)
  }
 }
 ctx.putImageData(pixels,0,0)
}
function reset(){
 angle=-.58;tilt=.52;zoom=1
 let extent=0
 for(const {p} of parts){
  for(let i=0;i<p.length;i+=3){
   const [x,y]=project(p,i)
   extent=Math.max(extent,Math.abs(2*x/W-1),Math.abs(2*y/H-1))
  }
 }
 zoom=.94/extent
 draw()
}
canvas.onpointerdown=e=>{
 canvas.setPointerCapture(e.pointerId)
 drag=[e.clientX,e.clientY,angle,tilt]
}
canvas.onpointermove=e=>{
 if(!drag)return
 angle=drag[2]+(e.clientX-drag[0])*.009
 tilt=Math.min(1.55,Math.max(-.1,drag[3]+(e.clientY-drag[1])*.007))
 draw()
}
canvas.onpointerup=e=>{
 if(drag&&Math.hypot(e.clientX-drag[0],e.clientY-drag[1])<4){
  const x=Math.floor(e.offsetX*W/canvas.clientWidth)
  const y=Math.floor(e.offsetY*H/canvas.clientHeight)
  inspect(names[ids[y*W+x]])
 }
 drag=null
}
canvas.onpointercancel=()=>drag=null
canvas.onwheel=e=>{
 e.preventDefault()
 zoom=Math.max(.4,Math.min(14,zoom*Math.exp(-e.deltaY*.001)))
 draw()
}
document.querySelector('#reset').onclick=reset
layers.forEach(el=>el.onchange=draw)
fetch(canvas.dataset.src).then(r=>r.arrayBuffer()).then(parse).catch(()=>{
 document.querySelector('#info').textContent='Не удалось загрузить модель GLB'
})
})()
"""
