"""Панель камеры и общий инспектор узлов GLB и SVG."""

import json

from lume.contracts.style_registry import load_style_registry

from .webgl_shaders import ENGINE

LAYERS = ("Стены", "Кровля и трубы", "Окна и двери", "Декор 24×183", "Участок и деревья")


PRESETS = (
    ("iso", "Изометрия"),
    ("front", "Спереди"),
    ("right", "Справа"),
    ("back", "Сзади"),
    ("left", "Слева"),
    ("top", "Сверху"),
)


def viewer(item, url, mode):
    boxes = "".join(f'<label><input type="checkbox" checked>{s}</label>' for s in LAYERS)
    buttons = "".join(f'<button data-preset="{k}">{v}</button>' for k, v in PRESETS)
    records = {k: v.model_dump(mode="json") for k, v in item.passports.items()}
    items = load_style_registry().items
    for row in records.values():
        idx = row["catalog_item_id"]
        code = items[idx - 1].evidence_by_profile[str(item.style_profile_id)] if idx else None
        row["evidence"] = code if code in ("E", "V") else "fallback"
    encoded = json.dumps(records, ensure_ascii=False).replace("<", r"\u003c")
    return f"""
    <style>
    #orbit{{aspect-ratio:20/11}}
    #layers{{justify-content:center;gap:8px 14px}}
    #layers label{{display:inline-flex;align-items:center;gap:4px;cursor:pointer}}
    #layers input{{accent-color:var(--accent)}}
    #layers .views{{width:100%;display:flex;justify-content:center;flex-wrap:wrap;gap:5px}}
    #layers button{{font-size:13px;padding:7px 11px;background:var(--wash);color:var(--accent)}}
    #layers :is(#proj-toggle,button:hover,button[aria-pressed=true]){{
    background:#176451;color:white}}
    #layers #reset{{border:1px solid var(--line);background:var(--paper);color:var(--ink)}}
    #layers span{{color:var(--muted);font-size:12px}}
    </style>
    <section class="scene">
    <article class="stage {mode}">
    <canvas tabindex="0" id="orbit" width="1280" height="704" data-src="{url}" data-mode="{mode}"
    aria-label="Объёмная модель дома"></canvas>
    <div class="tools" id="layers">
    <div class="views"><button id="proj-toggle">Перспектива</button>{buttons}
    <button id="reset">Сброс вида</button></div>{boxes}
    <span>ЛКМ — орбита · ПКМ/Shift — сдвиг · Колесо — зум · WASD/QE — полёт</span></div>
    </article>
    <article class="passport"><small>INSPECTOR / 03</small><h2>Паспорт элемента</h2>
    <div id="info">Нажмите на элемент дома или двора на модели или чертеже.</div>
    <p>Паспорт общий для 3D-модели и чертежей.</p></article></section>
    <script type="application/json" id="passports">{encoded}</script>
    <script>{INSPECTOR}{ENGINE}{START}</script>
    """


INSPECTOR = """
(()=>{
const icon=document.createElement('link')
icon.rel='icon'
icon.href="data:image/svg+xml,"+encodeURIComponent(
 "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'>"+
 "<path fill='#176451' d='M1 7L8 1l7 6v8H1Z'/></svg>")
document.head.append(icon)
const canvas=document.querySelector('#orbit')
const book=JSON.parse(document.querySelector('#passports').textContent)
const layers=[...document.querySelectorAll('#layers input')]
const names=['']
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
"""

START = """
const signal=window.AbortSignal?.timeout?.(60000)
fetch(canvas.dataset.src,{signal}).then(response=>{
 if(!response.ok)throw Error('GLB '+response.status)
 return response.arrayBuffer()
}).then(buffer=>{
 const scene=parse(buffer)
 const gl=canvas.getContext('webgl2',{antialias:true,alpha:false,preserveDrawingBuffer:true})
 navigate(scene,gl?renderer(gl,scene):fallback(scene))
}).catch(error=>{
 console.error(error)
 document.querySelector('#info').textContent='Не удалось отобразить модель GLB'
})
})()
"""
