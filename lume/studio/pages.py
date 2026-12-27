"""Общий каркас, справочники и рабочие панели студии."""

import json
from html import escape

from lume.contracts import OpeningShape
from lume.contracts.detailing import TrimKind
from lume.contracts.style_palettes import get_style_rule
from lume.contracts.style_registry import load_style_registry

from .showcase_ui import GROUPS, drawing, metrics, miniature, palette, select

CSS = """
:root{--ink:#172e32;--muted:#51696e;--bg:#eff2ef;--paper:#fff;--line:#d6dfdb;
--accent:#12634f;--wash:#e0eee8;color-scheme:light}
@media(prefers-color-scheme:dark){
:root{--ink:#eef3ed;--muted:#adbfba;--bg:#10191b;--paper:#1b282b;
--line:#33484b;--accent:#88dfba;--wash:#29403a;color-scheme:dark}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 system-ui,sans-serif}
header{background:#102e31;color:white}
nav,main{max-width:1536px;margin:auto;padding:18px 3vw}
nav,.row,.tools,form,.scores{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
nav strong{font:800 24px system-ui;letter-spacing:5px;margin-right:auto}
nav strong:before{content:'◩';color:#b4edaf;margin-right:10px}
nav a,.tools a{padding:9px 13px;border-radius:8px;font-weight:600}
nav a{color:#d2e5df}nav a:hover,nav a.active{background:#b4edaf;color:#143a32}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
h1,h2,h3,p{margin:0 0 10px}h1{font-size:clamp(24px,3vw,40px);letter-spacing:-1.3px}
h2{font-size:23px;letter-spacing:-.6px}h3{font-size:18px}p,label{color:var(--muted)}
small,.cert,.scores{font:600 12px/1.55 ui-monospace,monospace;color:var(--accent)}
.row,.scores{justify-content:space-between}
article,details,form,.scroll{background:var(--paper);border:1px solid var(--line);
border-radius:14px;padding:18px;overflow-wrap:anywhere;min-width:0}
form,section,details,.row,.tools,.scroll{margin:14px 0}
summary,button,select,[data-element-id]{cursor:pointer}
summary{font-weight:650;color:var(--accent)}
button,input,textarea,select{font:inherit;border:1px solid var(--line);border-radius:8px;
background:var(--paper);color:var(--ink);padding:9px;max-width:100%}
button{color:white;background:#176451;border:0;padding:10px 18px;font-weight:600}
button:hover{background:#248060}button:disabled{opacity:.55}
label select,label input:not([type=checkbox]){margin:5px 0 0;display:block}
form{align-items:flex-end}input{accent-color:#28755e}
textarea{width:100%;min-height:84px;font:13px monospace}
.grid,.scene,.pair,.lab{display:grid;gap:16px;align-items:start}
.grid{grid-template-columns:repeat(auto-fit,minmax(min(310px,100%),1fr))}
.pair{grid-template-columns:repeat(2,minmax(0,1fr))}
.lab{grid-template-columns:repeat(3,minmax(0,1fr))}
.scene{grid-template-columns:minmax(0,3fr) minmax(255px,1fr);align-items:stretch}
.measure-grid{display:grid;grid-template-columns:1.55fr 1fr;gap:16px}
.measure-grid .drawing{grid-row:span 2}
.measure-grid article{min-width:0}
.measure-grid .scene{grid-column:1/-1}
.measure-grid textarea{height:86px}
.drawing{background:white;border-radius:9px;overflow:hidden}
svg{display:block;width:100%;height:auto}.mini{height:140px;background:#edf2f1;border-radius:8px}
.palette{display:flex;height:12px;border-radius:4px;overflow:hidden;margin:12px 0}
.stage{padding:0;overflow:hidden;background:linear-gradient(#bfdce9,#faf7e9)}
.evening{background:linear-gradient(#706d99,#ffc699 66%,#feeacf)}
.night{background:linear-gradient(#10172d,#344562)}
canvas{display:block;width:100%;touch-action:none;cursor:grab}
canvas:active{cursor:grabbing}.tools{gap:6px}.stage .tools{background:var(--paper);
padding:12px;margin:0;justify-content:space-around;font-size:13px}
.passport{padding:26px}.passport h2{margin:16px 0}.passport p{margin-top:24px}
#info div{padding:9px 0;border-bottom:1px solid var(--line)}
.tools a,.scores span{background:var(--wash);padding:6px 10px;border-radius:6px}
.tools .active{background:#176451;color:white}
.scroll{overflow:auto;max-height:75vh}
table{width:100%;border-spacing:0;font:14px system-ui}
th,td{border-bottom:1px solid var(--line);padding:10px;text-align:left}
th{background:var(--paper);position:sticky;top:0}
th:first-child{left:0;min-width:120px}tr:first-child th{z-index:2}
tr:first-child th:first-child{z-index:3}
tr:hover td,td.hit{background:var(--wash)}
main:has(.gallery)>:is(h1,h1+p){display:none}
.heading{margin:0;gap:18px}.heading h2{margin:0 auto 0 0;font-size:clamp(23px,2vw,32px)}
.heading details{padding:9px 14px;margin:0;border-radius:8px}
.heading details[open]{width:100%}.heading .tools{margin:0}
#filters{padding:14px 18px;font-size:14px}
#filters label{flex:1 1 124px;font-weight:600;min-width:0}
#filters label:first-child{flex-grow:2}#filters select{width:100%;font-weight:400}
.hint{font-size:13px}
.gallery{align-items:stretch;grid-template-columns:repeat(auto-fill,minmax(min(320px,100%),1fr))}
.gallery article{overflow:hidden;padding:0;box-shadow:0 3px 8px #12382d08}
.mini-stage{position:relative;background:#e1eef4}
.mini3d{height:auto;outline-offset:-3px}
.mini-stage span,.mini-stage div{position:absolute;bottom:10px;border-radius:7px;
background:#102e31d9;color:white}
.mini-stage span{left:10px;font-size:12px;padding:5px 9px;pointer-events:none}
.mini-stage:has(canvas:focus) span{visibility:hidden}
.mini-stage div{display:flex;right:10px}
.mini-stage button{background:transparent;font:18px system-ui;padding:3px 7px;min-width:30px}
.mini-stage button:hover{background:#176451}
.caption{padding:13px 16px;font-size:14px}
.caption h3{margin-bottom:8px;font-size:16px;line-height:1.3}
.caption h3 a{color:var(--ink)}.caption small{font-size:13px}
.caption b{display:inline-block;background:var(--wash);color:var(--accent);
font-weight:600;border-radius:5px;padding:2px 6px;margin-right:4px}
.caption p{margin:5px 0}.caption .palette{height:6px;margin:10px 0}
.open{font-weight:600}
[hidden]{display:none!important}
.notice{color:var(--accent);font-weight:bold}
@media(max-width:900px){.pair,.scene,.lab,.measure-grid{grid-template-columns:1fr}
nav{gap:3px}nav a{padding:7px}nav strong{width:100%}.scores{gap:3px}}
"""

JS = r"""
async function post(path,payload){
 const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify(payload)})
 const result=await r.json()
 if(!r.ok)throw Error(r.status===409?'Версия устарела. Обновите страницу.':
 JSON.stringify(result.detail))
 return result
}
document.addEventListener('submit',async e=>{
 const form=e.target
 if(!form.dataset.api)return
 e.preventDefault()
 const data=new FormData(form),body=Object.fromEntries(data)
 if(form.dataset.api==='/studio/pin')body.pinned_slot_ids=data.getAll('pinned_slot_ids')
 if(form.dataset.api==='/markup')body.queue=body.queue.split('\n').filter(Boolean)
 if(form.dataset.api==='/study')body.choice=e.submitter.value
 const button=e.submitter
 button.disabled=true
 try{
  const result=await post(form.dataset.api,body)
  if(result.house_id)location.href='/studio?house='+encodeURIComponent(result.house_id)
  else location.reload()
 }catch(err){alert(err.message)}finally{button.disabled=false}
})
"""

TITLES = (
    "Студия",
    "Лаборатория",
    "Разметка",
    "Данные",
    "Каталог",
    "Правила",
    "Сравнение",
    "Исследование",
)


def page(route, sections, content):
    entries = dict(zip(sections, TITLES, strict=True))
    nav = "".join(
        f'<a href="{path}" class="{"active" if path == route.path else ""}">{name}</a>'
        for path, name in entries.items()
    )
    title = entries[route.path]
    return f"""<!doctype html><html lang="ru"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <link rel="icon" href="data:,"><title>LUME · {title}</title><style>{CSS}</style><header><nav>
    <strong>LUME</strong>{nav}</nav></header><main><h1>{title}</h1>
    <p>{escape(route.summary)}</p>{content}</main>
    <script type="text/javascript">{JS}</script></html>"""


FAMILIES = {
    21: "Стены",
    36: "Окна",
    58: "Обрамления",
    73: "Двери",
    88: "Крыльцо",
    108: "Опоры и ограждения",
    132: "Кровля",
    148: "Освещение",
    174: "Участок",
    183: "Оборудование",
}


def _style(i):
    rule = get_style_rule(i)
    p = rule.palette
    return f"""<article><small>ПРОФИЛЬ {i:02} · OKLCH 60-30-10</small>
    <h3>{rule.label}</h3>{miniature(rule)}{palette(rule)}
    <p>{p.primary_material} / {p.secondary_material} / {p.accent_material}</p>
    Окна · {", ".join(rule.preferred_window_shapes)}<br>
    Кровля · {", ".join(rule.preferred_roofs)}</article>"""


def predicates():
    return """<details><summary>Предикаты вместимости G</summary>
    <p>SHUTTER_SIDE_PIER · меньший боковой простенок ≥ ширины ставни</p>
    <p>HEAD_CLEARANCE · зазор над проёмом ≥ высоты детали</p>
    <p>SILL_HEIGHT · отметка подоконника ≥ требуемой высоты</p>
    <p>PORTAL_SPAN · ширина пролёта ≥ требуемой ширины</p></details>"""


def catalog(matrix):
    profiles = load_style_registry().profiles
    cards = "".join(_style(p.profile_id) for p in profiles)
    family = select("family", {"": "Все семейства"} | FAMILIES, "Семейство")
    evidence = select("code", {"": "Все коды"} | {x: x for x in "EVH?"}, "Свидетельство")
    profile = select(
        "profile", {0: "Все стили"} | {p.profile_id: p.label for p in profiles}, "Профиль"
    )
    return f"""<h2>Матрица 24 × 183</h2>{predicates()}
    <form id="catalog">{family}{evidence}{profile}
    <a href="#matrix">К матрице ↓</a></form>
    <div id="styles" class="grid">{cards}</div>
    <div id="matrix" class="scroll">{matrix}</div>
    {_filter_script()}"""


def _filter_script():
    return f"""<script type="text/javascript">
    const control=document.querySelector('#catalog')
    control.onchange=()=>{{
      const {{family,profile,code}}=Object.fromEntries(new FormData(control))
      const p=Number(profile),limit=Number(family),ends=[0,{",".join(map(str, FAMILIES))}]
      const rows=[...document.querySelectorAll('#matrix tr')]
      rows.forEach((row,i)=>{{
       const cells=[...row.cells]
       cells.forEach((c,j)=>{{
        c.hidden=!!p&&j>0&&p!==j
        c.classList.toggle('hit',c.textContent===code)
       }})
       const match=cells.some(c=>!c.hidden&&c.textContent===code)
       row.hidden=i>0&&((limit&&(i>limit||i<=ends[ends.indexOf(limit)-1]))||(code&&!match))
      }})
      document.querySelectorAll('#styles article').forEach((el,i)=>{{
       el.hidden=!!p&&p!==i+1
      }})
    }}
    </script>"""


def laboratory(rows):
    headers = "".join(f"<th>{g}</th>" for g in GROUPS)
    grid = table = ""
    for name, svg, report in rows:
        grid += f"<article><h3>{name}</h3>{drawing(svg)}</article>"
        values = "".join(f"<td>{v:.3f}</td>" for v in metrics(report))
        table += f"<tr><th>{name}</th>{values}</tr>"
    return f"""<small>Один план и участок · сети compact без обученных весов</small>
    <p>Показатели групп · доля допустимых, согласованность, соответствие,
    гармония OKLCH и суммарный поток в лк.</p>
    <div class="scroll"><table><tr><th>Метод</th>{headers}</tr>{table}</table></div>
    <section class="lab">{grid}</section>"""


def vote_form(disabled):
    buttons = "".join(
        f'<button name="choice" value="{choice}" {disabled}>{title}</button>'
        for choice, title in (("left", "Вариант A"), ("tie", "Ничья"), ("right", "Вариант B"))
    )
    return f'<form data-api="/study">{buttons}</form>'


def dashboard(entries):
    cards = "".join(
        f"<article><small>№ {i:02}</small><h3>{escape(value)}</h3></article>"
        for i, value in enumerate(entries, 1)
    )
    return f"""<input aria-label="Поиск" placeholder="Поиск" oninput="
    document.querySelectorAll('.grid article').forEach(a=>
    a.hidden=!a.textContent.toLowerCase().includes(this.value.toLowerCase()))">
    <section class="grid">{cards}</section>"""


def rules():
    return f"""<details><summary>ГОСТ Р 21.101-2026 · СПДС</summary>
    <a href="https://protect.gost.ru/gost/details/17bc12e8-6579-4145-b141-56855e772e7f">
    Оформление проектной и рабочей документации</a></details>
    <details><summary>СП 7.13130.2013 · п. 5.10</summary>
    <p>Вывод дымовых труб над кровлей. Проверка зависит от положения относительно конька.</p>
    </details>{predicates()}<h3>Группы метрик</h3>{" · ".join(GROUPS)}"""


def markup(queue, version, scene):
    lines = escape("\n".join(queue))
    facade, model_view = scene
    return f"""<section class="measure-grid">{facade}<article>
    <h2>Параметры листа</h2><form id="measure">
    <label>Карниз, м<input type="number" step="any" name="eave_height_m"></label>
    <label>Конёк, м<input type="number" step="any" name="ridge_height_m"></label>
    <label>Крыша<input name="roof_kind"></label>
    <label>Трубы<textarea name="stacks"></textarea></label>
    <label>Вид проёма<select id="opening"></select></label>
    <label>Форма<select id="shape"></select></label>
    <label>Наличник<select id="trim"></select></label>
    <details><summary>Проёмы · Наличники</summary><textarea name="openings"></textarea></details>
    <button>Синтезировать бриф</button></form>
    <p id="brief"></p></article><article><h2>Очередь · Версия {version}</h2>
    <form data-api="/markup"><input type="hidden" name="version" value="{version}">
    <textarea name="queue" rows="8">{lines}</textarea><button>Сохранить</button></form>
    <button id="append">Добавить размеченный лист</button></article></section>
    {model_view}{MARKUP_JS if model_view else ""}"""


CHOICES = json.dumps(dict(shape=list(OpeningShape), trim_kind=list(TrimKind)))
MARKUP_JS = r"""<script type="text/javascript">
(async()=>{
 const choices=CHOICES
 const form=document.querySelector('#measure'),info=document.querySelector('#brief')
 const sheet=await (await fetch('/markup/sheet')).json()
 for(const key of ['eave_height_m','ridge_height_m','roof_kind','stacks','openings']){
  const v=sheet[key]
  form.elements[key].value=Array.isArray(v)?JSON.stringify(v):v
 }
 const list=form.querySelector('#opening')
 const fields=[['shape','shape'],['trim','trim_kind']]
 sheet.openings.forEach((op,i)=>list.add(new Option(op.opening_id,i)))
 for (const [id,key] of fields){
  const menu=form.querySelector('#'+id)
  for(const name of choices[key])menu.add(new Option(name,name))
  menu.onchange=()=>{
   const ops=JSON.parse(form.elements.openings.value)
   ops[list.value][key]=menu.value
   form.elements.openings.value=JSON.stringify(ops)
  }
 }
 list.onchange=()=>{
  const op=JSON.parse(form.elements.openings.value)[list.value]
  for (const [id,key] of fields)form.querySelector('#'+id).value=op[key]
 }
 list.onchange()
 async function collect(){
  const data=Object.fromEntries(new FormData(form))
  const e=+data.eave_height_m,r=+data.ridge_height_m
  const doc={...sheet,...data,eave_height_m:e,ridge_height_m:r,
    stacks:JSON.parse(data.stacks),openings:JSON.parse(data.openings),
    roof_contour:[{x:0,y:e},{x:4,y:r},{x:8,y:e}]}
  info.textContent=(await post('/markup/brief',doc)).brief
  return doc
 }
 form.onsubmit=e=>{e.preventDefault();collect().catch(err=>info.textContent=err.message)}
 document.querySelector('#append').onclick=async()=>{
  try{
   const q=document.querySelector('[name=queue]')
   q.value+=(q.value?'\n':'')+JSON.stringify(await collect())
  }catch(err){info.textContent=err.message}
 }
})()
</script>""".replace("CHOICES", CHOICES)
