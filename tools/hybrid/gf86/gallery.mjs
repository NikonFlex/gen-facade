import {readFileSync,writeFileSync,mkdirSync,copyFileSync} from 'node:fs';
import assert from 'node:assert/strict';

const base='outputs/gf86/',web=base+'web/';
const read=f=>readFileSync(new URL('../gf85/gallery/'+f,import.meta.url),'utf8');
const json=f=>JSON.parse(readFileSync(base+f+'.json'));
const write=(name,body)=>writeFileSync(web+name,body);
const section=(s,a,b)=>{
 const i=s.indexOf(a),j=s.indexOf(b,i+1);
 assert.ok(i>=0&&j>i,a);
 return s.slice(i,j);
};
const data=json('web/data');
data.tints=json('repairs');
data.checks=json('verified');
assert.equal(data.checks.length,15);
assert.equal(data.records.length,90);
assert.ok(data.tints.every(x=>x.original===data.records.find(r=>r.id===x.id).runs.expanded.pick));
write('display.json',JSON.stringify({houses:data.houses,records:data.records,results:data.results,
 tints:data.tints,checks:data.checks}));
mkdirSync(web+'views',{recursive:true});
mkdirSync(web+'studio',{recursive:true});
for(const {house,option} of data.checks) {
 const file='views/'+house+'-'+option+'.png';
 copyFileSync(base+file,web+file);
}
for(const f of ['patch.mjs','schema.mjs','state.mjs','viewport.mjs','styles.css','studio/index.html'])
 copyFileSync('outputs/gf85/web/'+f,web+f);
const html=read('index.html').replaceAll('GF8.5','GF8.6')
 .replace('Как агент меняет дом','Как исправить решение агента')
 .replace('Сравнение шкал','Дополнительные проверки')
 .replace('Все варианты в правильной группе. Здесь исключены ошибки понимания текста и ограничение в четыре пробы.',
 'Сравнение шкал охватывает все варианты в правильной группе. Доработка входа проверяется отдельно после четырёх попыток.')
 .replace('<footer>', '<section class="panel" id="observations" hidden></section><footer>')
 .replace('Четыре роли используют одну Qwen3‑0.6B. Пятая роль сравнивает изображения с подписями через CLIP.',
 'Текст читает Qwen3‑0.6B. Программные правила проверяют смысл и выбирают следующие действия. SmolVLM отдельно смотрит на отделку.');
write('index.html',html);
const state=read('state85.mjs');
write('state85.mjs',section(state,'export const directions','export const methods')+
 "export const methods={locked:'Без пересмотра',expert:'Эксперт Qwen',checked:'Проверка текста',expanded:'Больше действий',deterministic:'Только правила'};\n"+
 state.slice(state.indexOf('export const scales')).replace("keep:'12 с защитой пояса'","keep:'С защитой пояса',repair:'Доработка входа'")
 .replace('if(Object.hasOwn(methods,mode))','if(record.runs[mode])'));
const app=read('app.mjs');
const init=section(app,'import {createSync',' $(\'vision\').textContent=')
 .replace('data.json','display.json')
 .replace("jump('h11',1,'twelve')","jump('h11',1,'keep')")
 .replace("const {houses,records,results}=data;", "const {houses,records,results}=data;\nprepareRepairs();")
 .replace("for(const [key,text] of Object.entries(scales)) {",
 "for(const [key,text] of Object.entries(scales)) {\n  if(key==='repair'&&!records.find(r=>r.house===id&&r.target===target)?.runs.repair)continue;");
const custom=readFileSync(new URL('./trace.mjs',import.meta.url),'utf8');
const show=app.slice(app.indexOf('function show(reset)'))
 .replace("key:'h11'","key:'h02'").replace('families.indexOf(job):1','families.indexOf(job):2')
 .replace("which:'twelve'","which:'expanded'")
 .replace(' navigation();','')
 .replace(' const home=houses[id];'," if(mode==='repair'&&!rec.runs.repair)mode='expanded';\n navigation();\n const home=houses[id];")
 .replace(/ const extra=mode===.*\n/," const extra=describe(rec,mode);\n")
 .replace('if(index&&g===0&&t.facts.roofChanged)','if(index&&g===0&&index<=6&&t.facts.roofChanged)');
write('app.mjs',init+' renderChecks(rows,rec,run);\n}\n'+custom+'\n'+show);
